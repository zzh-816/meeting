import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_PATTERN = re.compile(r"^\d{2}:\d{2}$")
TIME_PERIODS = frozenset({"morning", "afternoon", "evening"})

TimeValue = Optional[Literal["morning", "afternoon", "evening"] | str]


class TodoAddResult(BaseModel):
    type: str = "todo_update"
    action: str = "add"
    content: str
    date: Optional[str] = None
    time: TimeValue = None

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not DATE_PATTERN.match(value):
            raise ValueError(f"date 格式必须为 YYYY-MM-DD: {value}")
        return value

    @field_validator("time")
    @classmethod
    def validate_time(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if value in TIME_PERIODS:
            return value
        if TIME_PATTERN.match(value):
            return value
        raise ValueError(
            f"time 必须为 null、morning、afternoon、evening 或 HH:mm: {value}"
        )


class TodoCompleteResult(BaseModel):
    type: str = "todo_update"
    action: str = "complete"
    id: int = Field(ge=1)


class TodoDeleteResult(BaseModel):
    type: str = "todo_update"
    action: str = "delete"
    id: int = Field(ge=1)
