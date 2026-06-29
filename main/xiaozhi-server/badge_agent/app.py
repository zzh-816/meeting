"""
Badge Agent 入口模块。

用法示例（在 xiaozhi-server 中复用已有 LLM Provider）：

    from badge_agent.app import BadgeAgentApp

    app = BadgeAgentApp(llm_provider=conn.llm, session_id=conn.session_id)
    result = app.run(user_input)  # 返回 JSON 字符串
"""

from badge_agent.agent.badge_agent import BadgeAgent
from config.logger import setup_logging

TAG = __name__
logger = setup_logging()


class BadgeAgentApp:
    """Badge Agent 应用入口，封装 BadgeAgent 供 xiaozhi-server 调用。"""

    def __init__(self, llm_provider, session_id: str = "badge_agent"):
        self.agent = BadgeAgent(llm_provider, session_id)

    def run(self, user_input: str) -> str:
        logger.bind(tag=TAG).info(f"收到请求: {user_input[:100]}")
        return self.agent.process(user_input)
