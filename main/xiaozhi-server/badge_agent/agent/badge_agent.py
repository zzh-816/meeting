import json

from badge_agent.agent.registry import ToolRegistry
from badge_agent.agent.router import IntentRouter
from badge_agent.llm.llm_client import LLMClient
from config.logger import setup_logging

TAG = __name__
logger = setup_logging()

CHAT_SYSTEM_PROMPT = (
    "请用简短友好的语气回复用户，1-2句话即可。"
    "不要输出 JSON，不要输出 Markdown。"
)


class BadgeAgent:
    """
    轻量 Agent 编排器：
    用户输入 → 意图识别 → 分发工具 → 返回结构化 JSON 或闲聊文本。
    """

    def __init__(self, llm_provider, session_id: str = "badge_agent"):
        self.llm_client = LLMClient(llm_provider, session_id)
        self.router = IntentRouter(self.llm_client)
        self.registry = ToolRegistry(self.llm_client)

    def process(self, user_input: str) -> str:
        user_input = (user_input or "").strip()
        if not user_input:
            return json.dumps(
                {"type": "error", "message": "输入为空"},
                ensure_ascii=False,
            )

        try:
            intent = self.router.route(user_input)
            logger.bind(tag=TAG).info(f"路由到意图: {intent}")

            if intent == "chat":
                return self._handle_chat(user_input)

            tool = self.registry.get_tool(intent)
            if tool is None:
                return self._handle_chat(user_input)

            return tool.run(user_input)

        except Exception as e:
            logger.bind(tag=TAG).error(f"BadgeAgent 处理失败: {e}")
            return json.dumps(
                {"type": "error", "message": str(e)},
                ensure_ascii=False,
            )

    def _handle_chat(self, user_input: str) -> str:
        reply = self.llm_client.chat(
            CHAT_SYSTEM_PROMPT,
            user_input,
            temperature=0.7,
            max_tokens=256,
        )
        return json.dumps(
            {"type": "llm", "text": reply},
            ensure_ascii=False,
        )
