from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.blockers import BlockerOut
from app.schemas.common import BodyId, DepartmentRef, PersonRef
from app.schemas.dependencies import DependencyLink
from app.schemas.handoffs import HandoffOut
from app.schemas.interventions import InitiativeIntervention
from app.schemas.participations import ParticipationOut
from app.schemas.tasks import TaskOut
from app.schemas.templates import InitiativeTemplateRef, PlannedLink


class InitiativeCreate(BaseModel):
    """Without template_version_id the V1 rules apply and department_ids is
    required. With it (Phase 1), department_map (template role -> department id)
    is required, department_ids is left out and start_date defaults to today.
    services/initiatives.py and services/templates.py enforce these (422)."""

    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=300)
    objective: str = Field(min_length=1, max_length=5000)
    success_measure: str = Field(min_length=1, max_length=5000)
    owner_id: BodyId
    sponsor_id: BodyId | None = None
    due_date: date
    department_ids: Annotated[list[BodyId], Field(min_length=1, max_length=50)] | None = None
    template_version_id: BodyId | None = None
    department_map: Annotated[dict[str, BodyId], Field(max_length=50)] | None = None
    start_date: date | None = None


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
    # Phase 1: null and empty for initiatives created without a template.
    template: InitiativeTemplateRef | None
    planned_links: list[PlannedLink]
    # Phase 2: filtered per viewer (claude.md B5, P2-D10); computed outcomes.
    interventions: list[InitiativeIntervention]
