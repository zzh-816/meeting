from typing import Any, Dict

from badge_agent.schemas.todo_schema import TodoDeleteResult
from badge_agent.tools.base_tool import BaseTool


class DeleteTodoTool(BaseTool):
    name = "delete_todo"
    prompt_name = "delete_todo_prompt"

    def build_system_prompt(self) -> str:
        return self.llm.load_prompt(self.prompt_name)

    def validate_result(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get("type") != "todo_update" or data.get("action") != "delete":
            raise ValueError(f"DeleteTodoTool 返回格式错误: {data}")

        todo_id = data.get("id")
        if todo_id is None:
            raise ValueError(f"DeleteTodoTool 缺少 id: {data}")

        result = TodoDeleteResult(id=int(todo_id))
        return result.model_dump()
