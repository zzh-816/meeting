from typing import Any, Dict

from badge_agent.schemas.todo_schema import TodoCompleteResult
from badge_agent.tools.base_tool import BaseTool


class CompleteTodoTool(BaseTool):
    name = "complete_todo"
    prompt_name = "complete_todo_prompt"

    def build_system_prompt(self) -> str:
        return self.llm.load_prompt(self.prompt_name)

    def validate_result(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get("type") != "todo_update" or data.get("action") != "complete":
            raise ValueError(f"CompleteTodoTool 返回格式错误: {data}")

        todo_id = data.get("id")
        if todo_id is None:
            raise ValueError(f"CompleteTodoTool 缺少 id: {data}")

        result = TodoCompleteResult(id=int(todo_id))
        return result.model_dump()
