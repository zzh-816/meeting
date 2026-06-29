from typing import List

from pydantic import BaseModel, Field


class MeetingMinuteItem(BaseModel):
    id: int = Field(ge=1)
    content: str


class ActionItem(BaseModel):
    id: int = Field(ge=1)
    content: str


class MeetingSummaryResult(BaseModel):
    type: str = "meeting_summary"
    meeting_minutes: List[MeetingMinuteItem]
    action_items: List[ActionItem]
