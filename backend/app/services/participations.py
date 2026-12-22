"""Participations: nominate, accept, decline, reopen, complete.

nominated -> accepted -> completed, or nominated -> declined -> nominated
(reopen reuses the same row).

- Nominate and reopen: HR, the initiative owner, or a manager for their own
  direct reports (users.manager_id).
- Accept and decline: the nominee. Decline needs a non-empty reason (422).
- Complete: the initiative owner. The participant needs at least one completed
  task assigned to them in the initiative (409 otherwise).
- Nominate, accept, decline and reopen need an active initiative (409).
  Complete is still allowed once the initiative is completed, so that
  development records can be finished.

The initiative row is read FOR SHARE, so these writes serialize with
completing the initiative. Every state change is a conditional UPDATE; no row
means 409.
"""

from typing import Any

from sqlalchemy import and_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app import idempotency
from app.auth import CurrentUser
from app.idempotency import IdempotencyRequest
from app.models import Department, Initiative, Participation, Task, User
from app.schemas.common import DepartmentRef, InitiativeRef, PersonRef
from app.schemas.participations import ParticipationCreate, ParticipationOut
from app.services import common
from app.services.errors import Conflict, Forbidden, NotFound, Unprocessable

# action -> (expected current status, new status)
TRANSITIONS: dict[str, tuple[str, str]] = {
    "accept": ("nominated", "accepted"),
    "decline": ("nominated", "declined"),
    "reopen": ("declined", "nominated"),
    "complete": ("accepted", "completed"),
}

_PAST = {"accept": "accepted", "decline": "declined", "reopen": "reopened", "complete": "completed"}


# ---------------------------------------------------------------- read models

def get_participations(session: Session, org_id: int, *criteria: Any) -> list[ParticipationOut]:
    rows = session.execute(
        select(Participation, User, Department, Initiative)
        .join(User, and_(User.id == Participation.user_id, User.org_id == Participation.org_id))
        .outerjoin(Department, and_(Department.id == User.department_id, Department.org_id == User.org_id))
        .join(
            Initiative,
            and_(Initiative.id == Participation.initiative_id, Initiative.org_id == Participation.org_id),
        )
        .where(Participation.org_id == org_id, *criteria)
        .order_by(User.name, Participation.id)
        .execution_options(populate_existing=True)
    ).all()
    return [
        ParticipationOut(
            id=p.id,
            initiative=InitiativeRef(id=i.id, title=i.title),
            user=PersonRef(id=u.id, name=u.name),
            department=DepartmentRef(id=d.id, name=d.name) if d is not None else None,
            role_title=p.role_title,
            hours_per_week=float(p.hours_per_week),
            status=p.status,
            decline_reason=p.decline_reason,
        )
        for p, u, d, i in rows
    ]


def _body(session: Session, org_id: int, participation_id: int) -> dict:
    return get_participations(session, org_id, Participation.id == participation_id)[0].model_dump(
        mode="json"
    )


def nominations_for_user(session: Session, user: CurrentUser) -> list[ParticipationOut]:
    return get_participations(
        session,
        user.org_id,
        Participation.user_id == user.id,
        Participation.status == "nominated",
    )


# ---------------------------------------------------------------- authorization

def may_nominate(session: Session, user: CurrentUser, initiative: Initiative, nominee_id: int) -> bool:
    """HR, the initiative owner, or a manager for their own direct reports."""
    if user.role == "hr" or initiative.owner_id == user.id:
        return True
    if user.role != "manager":
        return False
    manager_id = session.execute(
        select(User.manager_id).where(User.id == nominee_id, User.org_id == user.org_id)
    ).scalar_one_or_none()
    return manager_id == user.id


# ---------------------------------------------------------------- nominate

def nominate(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    initiative_id: int,
    payload: ParticipationCreate,
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        org_id = user.org_id
        initiative = common.get_initiative(session, org_id, initiative_id, lock="share")
        if not common.user_exists(session, org_id, payload.user_id):
            raise Unprocessable("The nominee is not a user in this organization")
        if not may_nominate(session, user, initiative, payload.user_id):
            raise Forbidden("Only HR, the initiative owner or the nominee's manager can nominate")
        role_title = payload.role_title.strip()
        if not role_title:
            raise Unprocessable("Role title must not be empty")
        common.ensure_active(initiative)

        participation_id = session.execute(
            pg_insert(Participation)
            .values(
                org_id=org_id,
                initiative_id=initiative.id,
                user_id=payload.user_id,
                role_title=role_title,
                hours_per_week=payload.hours_per_week,
                status="nominated",
            )
            .on_conflict_do_nothing(index_elements=["org_id", "initiative_id", "user_id"])
            .returning(Participation.id)
        ).scalar_one_or_none()
        if participation_id is None:
            raise Conflict("This person already has a participation in this initiative")
        return 201, _body(session, org_id, participation_id)

    return idempotency.execute(session, user, idem, work)


# ---------------------------------------------------------------- patch

def patch_participation(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    participation_id: int,
    action: str,
    decline_reason: str | None,
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        _apply(session, user, participation_id, action, decline_reason)
        return 200, _body(session, user.org_id, participation_id)

    return idempotency.execute(session, user, idem, work)


def _apply(
    session: Session, user: CurrentUser, participation_id: int, action: str, decline_reason: str | None
) -> None:
    org_id = user.org_id
    participation = session.execute(
        select(Participation)
        .where(Participation.id == participation_id, Participation.org_id == org_id)
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if participation is None:
        raise NotFound("Participation not found")
    initiative = common.get_initiative(session, org_id, participation.initiative_id, lock="share")

    if action in ("accept", "decline"):
        if participation.user_id != user.id:
            raise Forbidden(f"Only the nominee can {action} this nomination")
    elif action == "reopen":
        if not may_nominate(session, user, initiative, participation.user_id):
            raise Forbidden("Only HR, the initiative owner or the nominee's manager can reopen")
    else:
        common.ensure_owner(user, initiative, "Only the initiative owner can mark a participation completed")

    values: dict[str, Any] = {}
    if action == "decline":
        reason = (decline_reason or "").strip()
        if not reason:
            raise Unprocessable("A reason is required to decline a nomination")
        values["decline_reason"] = reason

    if action == "complete":
        has_completed_task = session.execute(
            select(Task.id).where(
                Task.org_id == org_id,
                Task.initiative_id == initiative.id,
                Task.assignee_id == participation.user_id,
                Task.status == "completed",
            )
        ).first()
        if has_completed_task is None:
            raise Conflict("The participant has no completed task in this initiative")
    else:
        common.ensure_active(initiative)

    expected, new_status = TRANSITIONS[action]
    changed = session.execute(
        update(Participation)
        .where(
            Participation.id == participation_id,
            Participation.org_id == org_id,
            Participation.status == expected,
        )
        .values(status=new_status, **values)
        .returning(Participation.id)
    ).scalar_one_or_none()
    if changed is None:
        raise Conflict(f"The participation cannot be {_PAST[action]} from its current status")
