"""Read models for the HR dashboard and the initiative report. Every number is
computed from records on each request."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.blockers import BlockerOut
from app.schemas.common import PersonRef
from app.schemas.development import DevelopmentRecord, SkillRef
from app.schemas.handoffs import HandoffOut
from app.schemas.initiatives import HealthOut
from app.schemas.tasks import TaskOut

SAMPLE_DATA = "Sample data"


class Ratio(BaseModel):
    numerator: int
    denominator: int
    rate: float | None  # None when the denominator is zero: show "n/a"


class TaskMetrics(BaseModel):
    total: int
    completed: int
    on_time_completion: Ratio  # completed on or before due date / completed
    delayed: list[TaskOut]


class StalledHandoff(BaseModel):
    handoff: HandoffOut
    reason: str


class HandoffMetrics(BaseModel):
    total: int
    accepted: int
    pending: list[HandoffOut]  # unaccepted and past due
    stalled: list[StalledHandoff]
    return_events: int
    unaccepted_with_return: int


class BlockerMetrics(BaseModel):
    total: int
    resolved: int
    open: list[BlockerOut]
    average_resolution_hours: float | None  # resolved_at - created_at; None if none resolved


class ParticipationMetrics(BaseModel):
    participating: int  # accepted or completed
    completed: int
    feedback_completion: Ratio  # reviewed / completed


class SkillsDocumented(BaseModel):
    count: int  # distinct skills with manager-confirmed evidence
    skills: list[SkillRef]


class InitiativeHealthRow(BaseModel):
    id: int
    title: str
    status: str
    due_date: date
    owner: PersonRef
    health: HealthOut
    tasks_total: int
    tasks_completed: int


class HrDashboard(BaseModel):
    label: Literal["Sample data"] = SAMPLE_DATA
    initiative_completion: Ratio  # completed / all initiatives
    initiatives: list[InitiativeHealthRow]
    tasks: TaskMetrics
    handoffs: HandoffMetrics
    blockers: BlockerMetrics
    participation: ParticipationMetrics
    skills_documented: SkillsDocumented


class ReportInitiative(BaseModel):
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


class InitiativeReport(BaseModel):
    label: Literal["Sample data"] = SAMPLE_DATA
    initiative: ReportInitiative
    health: HealthOut
    tasks: TaskMetrics
    handoffs: HandoffMetrics
    blockers: BlockerMetrics
    participation: ParticipationMetrics
    skills_documented: SkillsDocumented
    development: list[DevelopmentRecord]  # accepted and completed participations only
