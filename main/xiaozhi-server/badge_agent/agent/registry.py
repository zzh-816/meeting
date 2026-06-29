from typing import Dict, Optional

from badge_agent.agent.router import IntentType
from badge_agent.llm.llm_client import LLMClient
from badge_agent.tools.add_todo_tool import AddTodoTool
from badge_agent.tools.base_tool import BaseTool
from badge_agent.tools.complete_todo_tool import CompleteTodoTool
from badge_agent.tools.delete_todo_tool import DeleteTodoTool
from badge_agent.tools.meeting_summary_tool import MeetingSummaryTool


class ToolRegistry:
    """意图 → 工具 映射注册表。"""

    def __init__(self, llm_client: LLMClient):
        self._tools: Dict[str, BaseTool] = {
            "todo_add": AddTodoTool(llm_client),
            "todo_complete": CompleteTodoTool(llm_client),
            "todo_delete": DeleteTodoTool(llm_client),
            "meeting_summary": MeetingSummaryTool(llm_client),
        }

    def get_tool(self, intent: IntentType) -> Optional[BaseTool]:
        return self._tools.get(intent)

    def list_intents(self) -> list:
        return list(self._tools.keys())
