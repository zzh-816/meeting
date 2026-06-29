from typing import Literal

from badge_agent.llm.llm_client import LLMClient
from config.logger import setup_logging

TAG = __name__
logger = setup_logging()

IntentType = Literal[
    "todo_add",
    "todo_complete",
    "todo_delete",
    "meeting_summary",
    "chat",
]

VALID_INTENTS = frozenset({
    "todo_add",
    "todo_complete",
    "todo_delete",
    "meeting_summary",
    "chat",
})


class IntentRouter:
    """意图识别路由器：判断用户输入属于哪种业务。"""

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client
        self._prompt = llm_client.load_prompt("router_prompt")

    def route(self, user_input: str) -> IntentType:
        logger.bind(tag=TAG).info(f"开始意图识别: {user_input[:100]}")

        data = self.llm.chat_json(
            self._prompt,
            user_input,
            temperature=0.0,
            max_tokens=128,
        )

        intent = data.get("intent", "chat")
        if intent not in VALID_INTENTS:
            logger.bind(tag=TAG).warning(f"未知意图 {intent}，降级为 chat")
            intent = "chat"

        logger.bind(tag=TAG).info(f"意图识别结果: {intent}")
        return intent
