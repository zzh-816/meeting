from typing import Any, Dict, List

from badge_agent.schemas.meeting_schema import MeetingSummaryResult
from badge_agent.tools.base_tool import BaseTool


class MeetingSummaryTool(BaseTool):
    name = "meeting_summary"
    prompt_name = "meeting_summary_prompt"

    def build_system_prompt(self) -> str:
        return self.llm.load_prompt(self.prompt_name)

    def validate_result(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get("type") != "meeting_summary":
            raise ValueError(f"MeetingSummaryTool 返回格式错误: {data}")

        meeting_minutes = self._normalize_items(data.get("meeting_minutes", []))
        action_items = self._normalize_items(data.get("action_items", []))

        result = MeetingSummaryResult(
            meeting_minutes=meeting_minutes,
            action_items=action_items,
        )
        return result.model_dump()

    @staticmethod
    def _normalize_items(items: List) -> List[Dict[str, Any]]:
        """拆分用分号合并的多条记录，重新编号。"""
        fixed: List[Dict[str, Any]] = []
        new_id = 1

        for item in items:
            if not isinstance(item, dict):
                continue
            content = str(item.get("content", "")).strip()
            if not content:
                continue

            parts = [
                p.strip()
                for p in content.replace("；", ";").split(";")
                if p.strip()
            ]
            for part in parts:
                fixed.append({"id": new_id, "content": part})
                new_id += 1

        return fixed
