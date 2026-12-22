from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import DepartmentRef, InitiativeRef, PersonRef


class BlockerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolver_department_id: int = Field(ge=1)
    description: str = Field(max_length=2000)


class BlockerPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["resolve"]
    resolution_note: str | None = Field(default=None, max_length=2000)


class BlockerTaskRef(BaseModel):
    id: int
    title: str
    status: str


class BlockerOut(BaseModel):
    id: int
    task: BlockerTaskRef
    initiative: InitiativeRef
    raised_by: PersonRef
    resolver_department: DepartmentRef
    description: str
    created_at: datetime
    resolved_at: datetime | None
    resolution_note: str | None
