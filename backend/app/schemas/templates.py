"""Phase 1: initiative templates (seed-only, read-only) and planned links."""

from datetime import date
from typing import Literal

from pydantic import BaseModel


class TemplateStepOut(BaseModel):
    id: int
    position: int
    department_role: str
    title: str
    due_offset_days: int


class TemplateLinkOut(BaseModel):
    id: int
    predecessor_template_task_id: int
    successor_template_task_id: int
    criteria: str


class TemplateVersionOut(BaseModel):
    id: int
    version: int
    roles: list[str]  # distinct department roles, in step order
    steps: list[TemplateStepOut]
    links: list[TemplateLinkOut]


class TemplateOut(BaseModel):
    id: int
    name: str
    description: str
    versions: list[TemplateVersionOut]


class InitiativeTemplateRef(BaseModel):
    """The template version an initiative was created from."""

    name: str
    version: int


PlannedLinkStatus = Literal["created", "not_possible", "needs_assignees", "ready"]
NotPossibleReason = Literal[
    "initiative_completed", "predecessor_completed", "successor_started", "would_cycle"
]


class PlannedLink(BaseModel):
    """A template link between two of the initiative's tasks. Computed from
    records, never stored; the owner creates it with POST /dependencies."""

    predecessor_task_id: int
    successor_task_id: int
    criteria: str
    due_date: date  # the predecessor task's due date
    status: PlannedLinkStatus
    reason: NotPossibleReason | None  # set only when status is not_possible
