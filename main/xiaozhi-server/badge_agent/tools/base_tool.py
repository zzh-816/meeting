import json
from abc import ABC, abstractmethod
from typing import Any, Dict

from badge_agent.llm.llm_client import LLMClient
from config.logger import setup_logging

TAG = __name__
logger = setup_logging()


class BaseTool(ABC):
    """工具基类：加载 prompt → 调用 LLM → 校验并返回 JSON 字符串。"""

    name: str = ""
    prompt_name: str = ""

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client

    @abstractmethod
    def build_system_prompt(self) -> str:
        pass

    @abstractmethod
    def validate_result(self, data: Dict[str, Any]) -> Dict[str, Any]:
        pass

    def run(self, user_input: str) -> str:
        system_prompt = self.build_system_prompt()
        logger.bind(tag=TAG).info(f"[{self.name}] 开始执行")

        data = self.llm.chat_json(system_prompt, user_input)
        validated = self.validate_result(data)
        result = json.dumps(validated, ensure_ascii=False)

        logger.bind(tag=TAG).info(f"[{self.name}] 执行完成: {result[:200]}")
        return result
