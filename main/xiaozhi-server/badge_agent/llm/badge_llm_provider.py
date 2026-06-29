"""
BadgeLLM Provider：将小智 LLM 包装为 Badge Agent，供 connection.py 调用。

配置示例（data/.config.yaml）：

  selected_module:
    LLM: BadgeLLM

  LLM:
    BadgeLLM:
      # 底层推理 LLM（router + tools 实际调用的模型）
      agent_llm_type: openai
      base_url: https://dashscope.aliyuncs.com/compatible-mode/v1
      model_name: qwen-flash
      api_key: your-api-key
      temperature: 0.1
      max_tokens: 1024
"""

from badge_agent.app import BadgeAgentApp
from config.logger import setup_logging
from core.providers.llm.base import LLMProviderBase
from core.utils import llm as llm_factory

TAG = __name__
logger = setup_logging()


class BadgeLLMProvider(LLMProviderBase):
    """Badge Agent LLM 适配器，实现小智 LLMProviderBase 接口。"""

    IS_BADGE_AGENT_LLM = True

    def __init__(self, config):
        agent_llm_type = config.get("agent_llm_type", "openai")
        agent_config = {k: v for k, v in config.items() if k != "agent_llm_type"}
        self._agent_llm = llm_factory.create_instance(agent_llm_type, agent_config)
        self._apps: dict = {}

    def _get_app(self, session_id: str) -> BadgeAgentApp:
        sid = session_id or "badge_agent"
        if sid not in self._apps:
            self._apps[sid] = BadgeAgentApp(self._agent_llm, session_id=sid)
        return self._apps[sid]

    def response(self, session_id, dialogue):
        user_input = self._extract_last_user_message(dialogue)
        if not user_input:
            logger.bind(tag=TAG).warning("对话中无用户消息，跳过")
            return

        logger.bind(tag=TAG).info(f"[BadgeLLM] >>> session={session_id} | text={user_input[:100]}")

        app = self._get_app(session_id)
        result = app.run(user_input)

        logger.bind(tag=TAG).info(f"[BadgeLLM] <<< session={session_id} | text={result[:200]}")
        yield result

    @staticmethod
    def _extract_last_user_message(dialogue) -> str:
        if not dialogue:
            return ""
        for msg in reversed(dialogue):
            if not isinstance(msg, dict):
                continue
            if msg.get("role") == "user" and msg.get("content"):
                return str(msg["content"]).strip()
        return ""
