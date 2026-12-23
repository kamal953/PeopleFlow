"""Phase 1, slice 1b: portfolio findings (GET /portfolio), computed from records
on every request and never stored.

Two response models (claude.md B4, "Who sees what"):
- HrPortfolio: every finding in the organization.
- ManagerPortfolio: only items the manager's department takes part in. It has
  no field for the other department's task titles, for people other than
  direct reports, or for free text, so those are absent from the JSON, not null.

No finding carries free text (criteria, return reasons, blocker descriptions)
or person names, except committed hours (D5).
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.common import DepartmentRef, InitiativeRef, PersonRef
from app.schemas.interventions import HrIntervention, ManagerIntervention

SAMPLE_DATA = "Sample data"


class TaskTitleRef(BaseModel):
    id: int
    title: str


# ---------------------------------------------------------------- both views

class CommittedInitiative(BaseModel):
    initiative: InitiativeRef
    hours_per_week: float


class CommittedHours(BaseModel):
    """Sum of hours_per_week over the person's accepted participations in active
    initiatives. A recorded figure: no thresholds and no "overloaded" label."""

    person: PersonRef
    department: DepartmentRef | None
    hours_per_week: float
    initiatives: list[CommittedInitiative]


# ---------------------------------------------------------------- HR view

class WaitingBlocker(BaseModel):
    blocker_id: int  # Phase 2: the target for an intervention
    initiative: InitiativeRef
    task: TaskTitleRef
    task_department: DepartmentRef
    task_status: str
    days_open: int


class DepartmentWaiting(BaseModel):
    """Open blockers whose resolver is this department."""

    department: DepartmentRef
    open_blockers: int
    initiatives: int
    shared: bool  # the blockers come from two or more initiatives (D7)
    blockers: list[WaitingBlocker]


class ReturnPair(BaseModel):
    """Return events between two departments (giver task's -> receiver task's),
    listed at two or more events (D7)."""

    giver_department: DepartmentRef
    receiver_department: DepartmentRef
    return_events: int
    handoffs_returned: int
    handoffs_unaccepted: int  # of the returned handoffs, those not accepted yet
    initiatives: list[InitiativeRef]


class OverdueHandoff(BaseModel):
    handoff_id: int  # Phase 2: the target for an intervention
    initiative: InitiativeRef
    giver_department: DepartmentRef
    giver_task: TaskTitleRef
    receiver_department: DepartmentRef
    receiver_task: TaskTitleRef
    days_overdue: int
    successor_overdue: bool  # V1's stalled condition


class TemplateStepRef(BaseModel):
    position: int
    title: str
    department_role: str


class TemplateLinkCounts(BaseModel):
    from_step: TemplateStepRef
    to_step: TemplateStepRef
    initiatives_created: int
    handoffs_returned: int  # returned at least once
    return_events: int
    overdue_now: int


class TemplateStepCounts(BaseModel):
    step: TemplateStepRef
    tasks_overdue_now: int
    tasks_completed_late: int


class TemplateStepsFinding(BaseModel):
    """One template version used by two or more active initiatives (D6, HR only)."""

    template: str
    version: int
    initiatives: list[InitiativeRef]
    links: list[TemplateLinkCounts]
    steps: list[TemplateStepCounts]


class HrPortfolio(BaseModel):
    label: Literal["Sample data"] = SAMPLE_DATA
    view: Literal["hr"] = "hr"
    waiting_on_departments: list[DepartmentWaiting]
    repeated_returns: list[ReturnPair]
    overdue_handoffs: list[OverdueHandoff]
    template_steps: list[TemplateStepsFinding]
    committed_hours: list[CommittedHours]
    interventions: list[HrIntervention]  # Phase 2 (claude.md B5)


# ---------------------------------------------------------------- manager view

class ResolverSummary(BaseModel):
    """Open blockers the manager's department resolves, on any department's task."""

    open_blockers: int
    initiatives: int
    shared: bool  # from two or more initiatives (D7)


class WaitingOnYou(BaseModel):
    """A blocker your department resolves on another department's task. The
    task title is not part of this model."""

    blocker_id: int  # Phase 2: the target for an intervention
    initiative: InitiativeRef
    task_department: DepartmentRef
    task_status: str
    days_open: int


class YourTaskWaiting(BaseModel):
    """An open blocker on one of your department's tasks."""

    blocker_id: int  # Phase 2: the target for an intervention
    initiative: InitiativeRef
    task: TaskTitleRef
    task_status: str
    resolver_department: DepartmentRef
    days_open: int


class ManagerReturnPair(BaseModel):
    """A pair your department is part of: both names and the counts only."""

    giver_department: DepartmentRef
    receiver_department: DepartmentRef
    return_events: int
    handoffs_returned: int
    handoffs_unaccepted: int


class ManagerOverdueHandoff(BaseModel):
    """Your side in full; the other side is its department's name only."""

    handoff_id: int  # Phase 2: the target for an intervention
    initiative: InitiativeRef
    side: Literal["giver", "receiver"]
    your_task: TaskTitleRef
    other_department: DepartmentRef
    days_overdue: int
    successor_overdue: bool


class ManagerPortfolio(BaseModel):
    label: Literal["Sample data"] = SAMPLE_DATA
    view: Literal["manager"] = "manager"
    department: DepartmentRef | None
    waiting_on_you_summary: ResolverSummary
    waiting_on_you: list[WaitingOnYou]
    your_tasks_waiting: list[YourTaskWaiting]
    return_pairs: list[ManagerReturnPair]
    overdue_handoffs: list[ManagerOverdueHandoff]
    committed_hours: list[CommittedHours]  # direct reports only
    interventions: list[ManagerIntervention]  # Phase 2: own, plus others in scope


Portfolio = Annotated[HrPortfolio | ManagerPortfolio, Field(discriminator="view")]
