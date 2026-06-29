import json
import re
import uuid

import httpx

from config.logger import setup_logging
from core.providers.llm.base import LLMProviderBase

TAG = __name__
logger = setup_logging()

_STRUCTURED_JSON_TYPES = frozenset({"todo_update", "meeting_summary"})
_STRUCTURED_JSON_MARKER = re.compile(
    r'\{"type"\s*:\s*"(?:todo_update|meeting_summary)"'
)


class LLMProvider(LLMProviderBase):
    def __init__(self, config):
        base = config.get("openclaw_base_url", "http://127.0.0.1:18789").rstrip("/")
        self.chat_url = f"{base}/v1/chat/completions"
        self.token = (config.get("openclaw_token") or "").strip()
        self.model = config.get("openclaw_model", "openclaw/default")
        self.device_id = config.get("device_id", "xiaozhi-esp32")
        self.timeout = int(config.get("timeout", 300))

    def response(self, session_id, dialogue):
        if not self.token:
            logger.bind(tag=TAG).error("OpenClaw: 未配置 openclaw_token")
            yield "OpenClaw 未配置 gateway token"
            return

        messages = []
        for msg in dialogue:
            if not isinstance(msg, dict):
                continue
            role = msg.get("role")
            content = msg.get("content")
            # OpenClaw 仅依赖 workspace/AGENTS.md，不注入小智 system prompt
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})

        if not messages:
            logger.bind(tag=TAG).warning("OpenClaw: 对话为空，跳过请求")
            return

        sid = session_id or str(uuid.uuid4())
        user_key = f"{self.device_id}:{sid}"
        last_user = next(
            (m["content"] for m in reversed(messages) if m["role"] == "user"),
            "",
        )
        logger.bind(tag=TAG).info(
            f"[OpenClaw] >>> HTTP | session={sid} | url={self.chat_url} | text={last_user[:100]}"
        )

        try:
            result = self._query_openclaw_http(user_key, messages)
            if result:
                result = self._postprocess(result)
                logger.bind(tag=TAG).info(
                    f"[OpenClaw] <<< HTTP | session={sid} | text={result[:200]}"
                )
                yield result
            else:
                logger.bind(tag=TAG).warning(f"[OpenClaw] <<< 空响应 | session={sid}")
        except Exception as e:
            logger.bind(tag=TAG).error(f"[OpenClaw] !!! HTTP 错误 | session={sid} | error={e}")
            yield f"OpenClaw 连接失败: {e}"

    def _strip_markdown_fence(self, text: str) -> str:
        if not text.startswith("```"):
            return text
        lines = text.split("\n")
        if lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
        return text

    def _parse_json_from(self, text: str, start: int):
        depth = 0
        in_string = False
        escape = False
        for i in range(start, len(text)):
            char = text[i]
            if in_string:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except (json.JSONDecodeError, ValueError):
                        return None
        return None

    def _extract_structured_json(self, text: str):
        for match in _STRUCTURED_JSON_MARKER.finditer(text):
            data = self._parse_json_from(text, match.start())
            if isinstance(data, dict) and data.get("type") in _STRUCTURED_JSON_TYPES:
                return data
        return None

    def _normalize_meeting_summary(self, data: dict) -> dict:
        fixed = []
        new_id = 1
        for item in data.get("meeting_minutes", []):
            content = item.get("content", "")
            parts = [
                p.strip()
                for p in content.replace("；", ";").split(";")
                if p.strip()
            ]
            for part in parts:
                fixed.append({"id": new_id, "content": part})
                new_id += 1
        data["meeting_minutes"] = fixed
        return data

    def _format_structured_json(self, data: dict) -> str:
        if data.get("type") == "meeting_summary":
            data = self._normalize_meeting_summary(data)
        return json.dumps(data, ensure_ascii=False)

    def _postprocess(self, result: str) -> str:
        text = self._strip_markdown_fence(result.strip())

        try:
            data = json.loads(text)
            if isinstance(data, dict) and data.get("type") in _STRUCTURED_JSON_TYPES:
                return self._format_structured_json(data)
        except (json.JSONDecodeError, ValueError):
            pass

        extracted = self._extract_structured_json(text)
        if extracted is not None:
            logger.bind(tag=TAG).info(
                "[OpenClaw] 从混合响应中提取结构化 JSON: "
                f"type={extracted.get('type')}"
            )
            return self._format_structured_json(extracted)

        return text

    def _query_openclaw_http(self, user_key: str, messages: list) -> str:
        payload = {
            "model": self.model,
            "user": user_key,
            "messages": messages,
            "stream": False,
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "x-openclaw-message-channel": "xiaozhi",
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(self.chat_url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError(f"OpenClaw 无 choices: {data}")
        message = choices[0].get("message") or {}
        content = message.get("content")
        if content is None:
            raise RuntimeError(f"OpenClaw 无 content: {data}")
        return str(content)
