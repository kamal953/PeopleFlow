from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import InitiativeRef, PersonRef

__all__ = ["HandoffEventIn", "HandoffEventOut", "HandoffOut", "InitiativeRef", "PersonRef", "TaskRef"]


class HandoffEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["submit", "accept", "return"]
    reason: str | None = Field(default=None, max_length=2000)


class TaskRef(BaseModel):
    id: int
    title: str
    status: str
    due_date: date


class HandoffEventOut(BaseModel):
    id: int
    action: str
    reason: str | None
    actor: PersonRef
    created_at: datetime


class HandoffOut(BaseModel):
    id: int
    status: str
    criteria: str
    due_date: date
    initiative: InitiativeRef
    giver: PersonRef
    receiver: PersonRef
    giver_task: TaskRef
    receiver_task: TaskRef
    events: list[HandoffEventOut]
