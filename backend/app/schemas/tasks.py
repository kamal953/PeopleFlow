from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import DepartmentRef, PersonRef


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=300)
    department_id: int = Field(ge=1)
    due_date: date
    assignee_id: int | None = Field(default=None, ge=1)


class TaskPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["assign", "start", "complete"]
    assignee_id: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _assignee_only_for_assign(self) -> "TaskPatch":
        if self.action == "assign" and self.assignee_id is None:
            raise ValueError("assignee_id is required to assign a task")
        if self.action != "assign" and self.assignee_id is not None:
            raise ValueError("assignee_id is only allowed with action 'assign'")
        return self


class TaskOut(BaseModel):
    id: int
    initiative_id: int
    title: str
    status: str
    due_date: date
    completed_at: datetime | None
    department: DepartmentRef
    assignee: PersonRef | None
