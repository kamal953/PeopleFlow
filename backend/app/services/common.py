"""Org-scoped lookups and resource-level authorization helpers.

Every lookup filters on the caller's org_id; a row in another organization is
indistinguishable from a missing row (404).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.models import Department, Initiative, InitiativeDepartment, Participation, Task, User
from app.services.errors import Conflict, Forbidden, NotFound

READ_PARTICIPATION_STATUSES = ("accepted", "completed")


def get_initiative(
    session: Session, org_id: int, initiative_id: int, lock: str | None = None
) -> Initiative:
    """lock: None, 'share' or 'update'."""
    stmt = select(Initiative).where(Initiative.id == initiative_id, Initiative.org_id == org_id)
    if lock == "update":
        stmt = stmt.with_for_update()
    elif lock == "share":
        stmt = stmt.with_for_update(read=True)
    initiative = session.execute(
        stmt.execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if initiative is None:
        raise NotFound("Initiative not found")
    return initiative


def get_task(session: Session, org_id: int, task_id: int, lock: bool = False) -> Task:
    stmt = select(Task).where(Task.id == task_id, Task.org_id == org_id)
    if lock:
        stmt = stmt.with_for_update()
    task = session.execute(stmt.execution_options(populate_existing=True)).scalar_one_or_none()
    if task is None:
        raise NotFound("Task not found")
    return task


def ensure_owner(user: CurrentUser, initiative: Initiative, message: str) -> None:
    if initiative.owner_id != user.id:
        raise Forbidden(message)


def ensure_active(initiative: Initiative) -> None:
    if initiative.status != "active":
        raise Conflict("The initiative is not active")


def can_read_initiative(session: Session, user: CurrentUser, initiative: Initiative) -> bool:
    """HR, the owner, and participants (accepted or completed) may read."""
    if user.role == "hr" or initiative.owner_id == user.id:
        return True
    return (
        session.execute(
            select(Participation.id).where(
                Participation.org_id == user.org_id,
                Participation.initiative_id == initiative.id,
                Participation.user_id == user.id,
                Participation.status.in_(READ_PARTICIPATION_STATUSES),
            )
        ).first()
        is not None
    )


def has_accepted_participation(
    session: Session, org_id: int, initiative_id: int, user_id: int
) -> bool:
    """Locks the participation row (FOR SHARE) so it cannot change status
    before the caller's transaction commits."""
    return (
        session.execute(
            select(Participation.id)
            .where(
                Participation.org_id == org_id,
                Participation.initiative_id == initiative_id,
                Participation.user_id == user_id,
                Participation.status == "accepted",
            )
            .with_for_update(read=True)
        ).first()
        is not None
    )


def department_in_initiative(
    session: Session, org_id: int, initiative_id: int, department_id: int
) -> bool:
    return (
        session.execute(
            select(InitiativeDepartment.id).where(
                InitiativeDepartment.org_id == org_id,
                InitiativeDepartment.initiative_id == initiative_id,
                InitiativeDepartment.department_id == department_id,
            )
        ).first()
        is not None
    )


def user_exists(session: Session, org_id: int, user_id: int) -> bool:
    return (
        session.execute(select(User.id).where(User.org_id == org_id, User.id == user_id)).first()
        is not None
    )


def department_exists(session: Session, org_id: int, department_id: int) -> bool:
    return (
        session.execute(
            select(Department.id).where(Department.org_id == org_id, Department.id == department_id)
        ).first()
        is not None
    )
