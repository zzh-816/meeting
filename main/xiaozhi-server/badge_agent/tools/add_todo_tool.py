import json
import re
from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Tuple

from badge_agent.schemas.todo_schema import TodoAddResult
from badge_agent.tools.base_tool import BaseTool, TAG, logger

_DATE_OFFSETS = (
    ("后天", 2),
    ("明天", 1),
    ("明早", 1),
)
_TODAY_HINTS = ("今天", "今晚", "今天晚上", "上午", "下午", "晚上", "早上", "早晨")
_TIME_PERIODS = {
    "morning": ("上午", "早上", "早晨", "明早"),
    "afternoon": ("下午",),
    "evening": ("晚上", "今晚", "今天晚上"),
}
_CN_ONE = r"[零一二两俩三四五六七八九]"
_CN_NUM = (
    rf"(?:\d{{1,2}}|{_CN_ONE}|十(?:{_CN_ONE})?|(?:{_CN_ONE})?十(?:{_CN_ONE})?)"
)
_SPECIFIC_TIME = re.compile(
    r"(?:(上午|下午|晚上|今晚|明早)|(?:(?:今天|今晚|明天|后天|明早)\s*)?(上午|下午|晚上))?"
    rf"({_CN_NUM})[点时]"
    rf"(?:(半)|(?:({_CN_NUM})分?))?"
)
_CLOCK_TIME = re.compile(r"(\d{1,2}):(\d{2})")


class AddTodoTool(BaseTool):
    name = "add_todo"
    prompt_name = "add_todo_prompt"

    def build_system_prompt(self) -> str:
        template = self.llm.load_prompt(self.prompt_name)
        current_dt = datetime.now().strftime("%Y-%m-%d %H:%M")
        return template.replace("{current_datetime}", current_dt)

    def run(self, user_input: str) -> str:
        system_prompt = self.build_system_prompt()
        logger.bind(tag=TAG).info(f"[{self.name}] 开始执行")

        data = self.llm.chat_json(system_prompt, user_input)
        data = self._normalize_date_time(user_input, data)
        validated = self.validate_result(data)
        result = json.dumps(validated, ensure_ascii=False)

        logger.bind(tag=TAG).info(f"[{self.name}] 执行完成: {result[:200]}")
        return result

    def validate_result(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if data.get("type") != "todo_update" or data.get("action") != "add":
            raise ValueError(f"AddTodoTool 返回格式错误: {data}")

        content = data.get("content")
        if not content or not str(content).strip():
            raise ValueError(f"AddTodoTool 缺少 content: {data}")

        date = data.get("date")
        time = data.get("time")
        if date in ("", "null"):
            date = None
        if time in ("", "null"):
            time = None

        result = TodoAddResult(
            content=str(content).strip(),
            date=date,
            time=time,
        )
        return result.model_dump()

    def _normalize_date_time(
        self, user_input: str, data: Dict[str, Any]
    ) -> Dict[str, Any]:
        date = data.get("date")
        time = data.get("time")
        if date in ("", "null"):
            date = None
        if time in ("", "null"):
            time = None

        relative_date = self._resolve_relative_date(user_input)
        inferred_date, inferred_time = self._infer_from_user_input(user_input)

        if relative_date:
            date = relative_date
        elif not date and inferred_date:
            date = inferred_date
        elif time and not date:
            date = datetime.now().strftime("%Y-%m-%d")

        if inferred_time:
            time = inferred_time

        data = dict(data)
        data["date"] = date
        data["time"] = time
        return data

    @staticmethod
    def _resolve_relative_date(user_input: str) -> Optional[str]:
        text = (user_input or "").strip()
        if not text:
            return None

        today = datetime.now()
        if "后天" in text:
            return (today + timedelta(days=2)).strftime("%Y-%m-%d")
        if "明天" in text or "明早" in text:
            return (today + timedelta(days=1)).strftime("%Y-%m-%d")
        if "今天" in text:
            return today.strftime("%Y-%m-%d")
        return None

    @staticmethod
    def _infer_from_user_input(user_input: str) -> Tuple[Optional[str], Optional[str]]:
        text = (user_input or "").strip()
        if not text:
            return None, None

        date = AddTodoTool._infer_date(text)
        time = AddTodoTool._infer_time(text)
        if time and not date:
            date = datetime.now().strftime("%Y-%m-%d")
        return date, time

    @staticmethod
    def _infer_date(text: str) -> Optional[str]:
        today = datetime.now()
        for keyword, offset in _DATE_OFFSETS:
            if keyword in text:
                return (today + timedelta(days=offset)).strftime("%Y-%m-%d")

        if any(keyword in text for keyword in _TODAY_HINTS):
            return today.strftime("%Y-%m-%d")

        if _SPECIFIC_TIME.search(text) or _CLOCK_TIME.search(text):
            return today.strftime("%Y-%m-%d")

        return None

    @staticmethod
    def _parse_time_number(text: str) -> Optional[int]:
        value = (text or "").strip()
        if not value:
            return None
        if value.isdigit():
            return int(value)

        digits = {
            "零": 0,
            "一": 1,
            "二": 2,
            "两": 2,
            "俩": 2,
            "三": 3,
            "四": 4,
            "五": 5,
            "六": 6,
            "七": 7,
            "八": 8,
            "九": 9,
        }
        if value == "十":
            return 10
        if value.startswith("十") and len(value) == 2:
            return 10 + digits.get(value[1], 0)
        if value.endswith("十") and len(value) == 2:
            return digits.get(value[0], 0) * 10
        if "十" in value:
            left, _, right = value.partition("十")
            tens = digits.get(left, 1) if left else 1
            ones = digits.get(right, 0) if right else 0
            return tens * 10 + ones
        if len(value) == 1 and value in digits:
            return digits[value]
        return None

    @staticmethod
    def _infer_time(text: str) -> Optional[str]:
        clock = _CLOCK_TIME.search(text)
        if clock:
            return f"{int(clock.group(1)):02d}:{clock.group(2)}"

        match = _SPECIFIC_TIME.search(text)
        if match:
            period = match.group(1) or match.group(2) or ""
            hour = AddTodoTool._parse_time_number(match.group(3))
            if hour is None:
                return None
            if match.group(4) == "半":
                minute = 30
            elif match.group(5):
                minute = AddTodoTool._parse_time_number(match.group(5)) or 0
            else:
                minute = 0

            if period in ("下午", "晚上", "今晚") and 1 <= hour <= 11:
                hour += 12

            return f"{hour:02d}:{minute:02d}"

        for period, keywords in _TIME_PERIODS.items():
            if any(keyword in text for keyword in keywords):
                return period

        return None
