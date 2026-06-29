import os
import time
import uuid
import wave
import asyncio
from datetime import datetime
from typing import Dict, Any, TYPE_CHECKING

if TYPE_CHECKING:
    from core.connection import ConnectionHandler

from core.handle.receiveAudioHandle import startToChat
from core.handle.reportHandle import enqueue_asr_report
from core.handle.sendAudioHandle import send_stt_message, send_tts_message
from core.handle.textMessageHandler import TextMessageHandler
from core.handle.textMessageType import TextMessageType
from core.utils.util import remove_punctuation_and_length
from core.providers.asr.dto.dto import InterfaceType

TAG = __name__

# 整段录音音频落盘目录（相对xiaozhi-server运行目录）
MEETING_AUDIO_DIR = os.path.join("data", "meetings")


def _save_meeting_audio(conn: "ConnectionHandler") -> str:
    """把conn.meeting_audio_buffer里的opus包解码后存成WAV，返回文件路径或空串"""
    audio_packets = conn.meeting_audio_buffer
    if not audio_packets:
        return ""
    try:
        os.makedirs(MEETING_AUDIO_DIR, exist_ok=True)
        if conn.audio_format == "pcm":
            pcm_frames = audio_packets
        else:
            pcm_frames = conn.asr.decode_opus(audio_packets)
        if not pcm_frames:
            return ""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        device_id = (conn.headers.get("device-id") or "unknown").replace(":", "").replace("%3A", "")
        file_name = f"meeting_{timestamp}_{device_id}_{conn.session_id}.wav"
        file_path = os.path.join(MEETING_AUDIO_DIR, file_name)
        with wave.open(file_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(16000)
            wf.writeframes(b"".join(pcm_frames))
        conn.logger.bind(tag=TAG).info(f"会议音频已保存：{file_path}")
        return file_path
    except Exception as e:
        conn.logger.bind(tag=TAG).error(f"会议音频保存失败：{e}")
        return ""

class ListenTextMessageHandler(TextMessageHandler):
    """Listen消息处理器"""

    @property
    def message_type(self) -> TextMessageType:
        return TextMessageType.LISTEN

    async def handle(self, conn: "ConnectionHandler", msg_json: Dict[str, Any]) -> None:
        if "mode" in msg_json:
            conn.client_listen_mode = msg_json["mode"]
            conn.logger.bind(tag=TAG).debug(
                f"客户端拾音模式：{conn.client_listen_mode}"
            )
        if msg_json["state"] == "start":
            # 设备从播放模式切回录音模式,清除所有音频状态和缓冲区
            conn.reset_audio_states()
            # 进入整段录音：重置累积区
            conn.meeting_recording = True
            conn.meeting_transcript = []
            conn.meeting_audio_buffer = []
            # 切断历史上下文：换一个新session_id让OpenClaw开新会话，
            # 同时清空本端dialogue以防其他逻辑读到旧消息
            old_sid = conn.session_id
            conn.session_id = str(uuid.uuid4())
            conn.dialogue.dialogue = []
            conn.logger.bind(tag=TAG).info(
                f"开始整段录音，已重置上下文 session: {old_sid} -> {conn.session_id}"
            )
        elif msg_json["state"] == "stop":
            conn.client_voice_stop = True
            if conn.asr.interface_type == InterfaceType.STREAM:
                # 流式模式下，发送结束请求
                asyncio.create_task(conn.asr._send_stop_request())
            else:
                # 非流式模式：先等所有pending ASR跑完，再处理残留音频
                # 否则VAD触发的迟到ASR会绕过累积机制单独发LLM
                wait_deadline = time.time() + 60  # 安全上限
                while time.time() < wait_deadline:
                    queue_empty = conn.asr_audio_queue.empty()
                    asr_idle = getattr(conn, "asr_busy_count", 0) == 0
                    if queue_empty and asr_idle:
                        break
                    await asyncio.sleep(0.1)
                if time.time() >= wait_deadline:
                    conn.logger.bind(tag=TAG).warning(
                        f"等待pending ASR超时: queue_empty={conn.asr_audio_queue.empty()}, "
                        f"asr_busy_count={getattr(conn, 'asr_busy_count', 0)}"
                    )

                # 处理stop时残留的最后一段音频（可能VAD还没来得及触发）
                if len(conn.asr_audio) > 0:
                    asr_audio_task = conn.asr_audio.copy()
                    conn.reset_audio_states()

                    if len(asr_audio_task) > 0:
                        # 此时meeting_recording仍为True，识别结果会被startToChat拦截累积
                        await conn.asr.handle_voice_stop(conn, asr_audio_task)

            # 整段录音收尾：关闭累积开关 → 保存音频 → 拼接全部文字 → 一次性发LLM
            if getattr(conn, "meeting_recording", False):
                conn.meeting_recording = False
                _save_meeting_audio(conn)
                conn.meeting_audio_buffer = []  # 释放内存
                full_text = "".join(conn.meeting_transcript).strip()
                segment_count = len(conn.meeting_transcript)
                conn.meeting_transcript = []
                conn.logger.bind(tag=TAG).info(
                    f"整段录音结束，共{segment_count}段，合并文字长度={len(full_text)}"
                )
                if full_text:
                    enqueue_asr_report(conn, full_text, [])
                    await startToChat(conn, full_text)
        elif msg_json["state"] == "detect":
            conn.client_have_voice = False
            conn.reset_audio_states()
            if "text" in msg_json:
                conn.last_activity_time = time.time() * 1000
                original_text = msg_json["text"]  # 保留原始文本
                filtered_len, filtered_text = remove_punctuation_and_length(
                    original_text
                )

                # 识别是否是唤醒词
                is_wakeup_words = filtered_text in conn.config.get("wakeup_words")
                # 是否开启唤醒词回复
                enable_greeting = conn.config.get("enable_greeting", True)

                if is_wakeup_words and not enable_greeting:
                    # 如果是唤醒词，且关闭了唤醒词回复，就不用回答
                    await send_stt_message(conn, original_text)
                    await send_tts_message(conn, "stop", None)
                    conn.client_is_speaking = False
                elif is_wakeup_words:
                    conn.just_woken_up = True
                    # 上报纯文字数据（复用ASR上报功能，但不提供音频数据）
                    enqueue_asr_report(conn, "嘿，你好呀", [])
                    await startToChat(conn, "嘿，你好呀")
                else:
                    conn.just_woken_up = True
                    # 上报纯文字数据（复用ASR上报功能，但不提供音频数据）
                    enqueue_asr_report(conn, original_text, [])
                    # 否则需要LLM对文字内容进行答复
                    await startToChat(conn, original_text)