from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import BodyId, DepartmentRef, InitiativeRef, PersonRef


class ParticipationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: BodyId
    role_title: str = Field(min_length=1, max_length=200)
    hours_per_week: float = Field(gt=0, le=168)


class ParticipationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["accept", "decline", "reopen", "complete"]
    decline_reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _reason_only_for_decline(self) -> "ParticipationPatch":
        if self.action != "decline" and self.decline_reason is not None:
            raise ValueError("decline_reason is only allowed with action 'decline'")
        return self


class ParticipationOut(BaseModel):
    id: int
    initiative: InitiativeRef
    user: PersonRef
    department: DepartmentRef | None
    role_title: str
    hours_per_week: float
    status: str
    decline_reason: str | None
