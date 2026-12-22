from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import BodyId, PersonRef
from app.schemas.participations import ParticipationOut


class SkillClaim(BaseModel):
    """Evidence that the participant used a skill on one of their completed tasks."""

    model_config = ConfigDict(extra="forbid")
    skill_id: BodyId
    task_id: BodyId


class ReflectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    learned: str = Field(min_length=1, max_length=5000)
    wants_to_develop: str = Field(min_length=1, max_length=5000)
    skills: list[SkillClaim] = Field(default_factory=list, max_length=20)  # self_reported


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    comment: str = Field(min_length=1, max_length=5000)
    confirm_evidence_ids: list[BodyId] = Field(default_factory=list, max_length=50)
    skills: list[SkillClaim] = Field(default_factory=list, max_length=20)  # manager_confirmed


class SkillRef(BaseModel):
    id: int
    name: str


class TaskBrief(BaseModel):
    id: int
    title: str


class SkillEvidenceOut(BaseModel):
    id: int
    skill: SkillRef
    task: TaskBrief
    source: Literal["self_reported", "manager_confirmed"]
    confirmed_by: PersonRef | None


class ReflectionOut(BaseModel):
    learned: str
    wants_to_develop: str
    created_at: datetime


class ReviewOut(BaseModel):
    reviewer: PersonRef
    comment: str
    created_at: datetime


class DevelopmentRecord(BaseModel):
    """One participation's development evidence. Reflection and review text is
    present only for the employee, their manager and HR (text_visible)."""

    participation: ParticipationOut
    text_visible: bool
    reflection_submitted: bool
    review_status: Literal["reviewed", "not reviewed"]
    reflection: ReflectionOut | None
    review: ReviewOut | None
    skills: list[SkillEvidenceOut]
    completed_tasks: list[TaskBrief]  # tasks skill evidence may point to
