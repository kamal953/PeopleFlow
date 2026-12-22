from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.handoffs import HandoffOut


class DependencyCreate(BaseModel):
    """criteria and due_date are required when the two tasks belong to
    different departments (they define the draft handoff), ignored otherwise."""

    model_config = ConfigDict(extra="forbid")
    predecessor_task_id: int = Field(ge=1)
    successor_task_id: int = Field(ge=1)
    criteria: str | None = Field(default=None, max_length=2000)
    due_date: date | None = None


class DependencyOut(BaseModel):
    id: int
    predecessor_task_id: int
    successor_task_id: int
    handoff: HandoffOut | None


class DependencyLink(BaseModel):
    id: int
    predecessor_task_id: int
    successor_task_id: int
    handoff_id: int | None
