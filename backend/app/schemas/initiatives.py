from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.blockers import BlockerOut
from app.schemas.common import BodyId, DepartmentRef, PersonRef
from app.schemas.dependencies import DependencyLink
from app.schemas.handoffs import HandoffOut
from app.schemas.participations import ParticipationOut
from app.schemas.tasks import TaskOut


class InitiativeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=300)
    objective: str = Field(min_length=1, max_length=5000)
    success_measure: str = Field(min_length=1, max_length=5000)
    owner_id: BodyId
    sponsor_id: BodyId | None = None
    due_date: date
    department_ids: list[BodyId] = Field(min_length=1, max_length=50)


class InitiativePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["complete"]
    outcome_note: str = Field(max_length=5000)


class HealthOut(BaseModel):
    status: Literal["on_track", "at_risk", "stalled"]
    reasons: list[str]


class InitiativeSummary(BaseModel):
    id: int
    title: str
    status: str
    due_date: date
    owner: PersonRef


class InitiativeDetail(BaseModel):
    id: int
    title: str
    objective: str
    success_measure: str
    status: str
    due_date: date
    completed_at: datetime | None
    outcome_note: str | None
    owner: PersonRef
    sponsor: PersonRef | None
    departments: list[DepartmentRef]
    # HR and the owner see every participation; others see accepted and completed.
    participants: list[ParticipationOut]
    tasks: list[TaskOut]
    dependencies: list[DependencyLink]
    handoffs: list[HandoffOut]
    blockers: list[BlockerOut]
    health: HealthOut
