"""Phase 2: interventions (claude.md B5).

Visibility (P2-D10) is expressed as separate models, so a hidden field is absent
from the JSON, not null:
- On the initiative page, HR, the owner and the author get InterventionFull;
  other readers get InterventionLimited (no note, author or previous values).
- In the Portfolio, HR gets HrIntervention; a manager gets ManagerOwnIntervention
  for their own and ManagerOtherIntervention for others on items that involve
  their department. Neither manager model has a field for another department's
  task title.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import BodyId, DepartmentRef, InitiativeRef, PersonRef

Action = Literal["note", "escalate", "edit_handoff"]


class InterventionCreate(BaseModel):
    """note and escalate need a note. edit_handoff takes criteria and/or
    due_date (at least one must change), and an optional note."""

    model_config = ConfigDict(extra="forbid")
    action: Action
    handoff_id: BodyId | None = None
    blocker_id: BodyId | None = None
    note: str | None = Field(default=None, max_length=5000)
    criteria: str | None = Field(default=None, max_length=2000)  # edit_handoff only
    due_date: date | None = None  # edit_handoff only


class InterventionOutcome(BaseModel):
    """Computed from recorded transition timestamps on every request (P2-D9).
    days: whole days, rounded down, from the intervention to the transition
    (resolved, accepted) or, if none yet, to the request."""

    status: Literal["open", "resolved", "unaccepted", "accepted"]
    days: int
    overdue: bool | None  # handoffs still unaccepted: past their current due date


class TaskTitle(BaseModel):
    id: int
    title: str


# ---------------------------------------------------------------- initiative page

class _InitiativeInterventionBase(BaseModel):
    id: int
    action: Action
    handoff_id: int | None
    blocker_id: int | None
    created_at: datetime
    outcome: InterventionOutcome


class InterventionLimited(_InitiativeInterventionBase):
    detail: Literal["limited"] = "limited"


class InterventionFull(_InitiativeInterventionBase):
    detail: Literal["full"] = "full"
    actor: PersonRef
    actor_label: str  # from the stored role and department snapshot
    note: str | None
    previous_criteria: str | None
    previous_due_date: date | None


InitiativeIntervention = Annotated[InterventionFull | InterventionLimited, Field(discriminator="detail")]


# ---------------------------------------------------------------- portfolio

class HrTarget(BaseModel):
    kind: Literal["blocker", "handoff"]
    id: int
    # blocker
    task: TaskTitle | None
    task_department: DepartmentRef | None
    resolver_department: DepartmentRef | None
    # handoff
    giver_department: DepartmentRef | None
    giver_task: TaskTitle | None
    receiver_department: DepartmentRef | None
    receiver_task: TaskTitle | None


class HrIntervention(BaseModel):
    id: int
    action: Action
    created_at: datetime
    initiative: InitiativeRef
    target: HrTarget
    actor: PersonRef
    actor_label: str
    note: str | None
    previous_criteria: str | None
    previous_due_date: date | None
    outcome: InterventionOutcome


class ManagerTarget(BaseModel):
    """Department names, plus the title of the manager's own department's task
    when the target has one. No field for the other department's task title."""

    kind: Literal["blocker", "handoff"]
    id: int
    task_department: DepartmentRef | None  # blocker
    resolver_department: DepartmentRef | None  # blocker
    giver_department: DepartmentRef | None  # handoff
    receiver_department: DepartmentRef | None  # handoff
    your_task: TaskTitle | None


class _ManagerInterventionBase(BaseModel):
    id: int
    action: Action
    created_at: datetime
    initiative: InitiativeRef
    target: ManagerTarget
    actor_label: str
    outcome: InterventionOutcome


class ManagerOwnIntervention(_ManagerInterventionBase):
    detail: Literal["own"] = "own"
    note: str | None
    previous_criteria: str | None
    previous_due_date: date | None


class ManagerOtherIntervention(_ManagerInterventionBase):
    detail: Literal["other"] = "other"


ManagerIntervention = Annotated[
    ManagerOwnIntervention | ManagerOtherIntervention, Field(discriminator="detail")
]
