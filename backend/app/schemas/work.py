from datetime import date

from pydantic import BaseModel

from app.schemas.auth import UserOut
from app.schemas.blockers import BlockerOut
from app.schemas.development import DevelopmentRecord
from app.schemas.handoffs import HandoffOut, InitiativeRef
from app.schemas.participations import ParticipationOut


class WorkTaskOut(BaseModel):
    id: int
    title: str
    status: str
    due_date: date
    initiative: InitiativeRef


class WorkOut(BaseModel):
    user: UserOut
    tasks: list[WorkTaskOut]
    handoffs: list[HandoffOut]
    blockers_to_resolve: list[BlockerOut]
    nominations: list[ParticipationOut]  # my participations awaiting accept or decline
    development: list[DevelopmentRecord]  # my completed participations
    team_development: list[DevelopmentRecord]  # completed participations of my direct reports
