"""Blockers.

- Report: the task's assignee, only on an in_progress or blocked task. The task
  becomes blocked.
- Resolve: the initiative owner or a manager of the resolver department. A
  non-empty resolution_note is required. The task returns to in_progress when
  no blocker on it is open.

Lock order: task row (FOR UPDATE) -> blocker row (conditional update).
"""

from typing import Any

from sqlalchemy import and_, func, insert, or_, select, update
from sqlalchemy.orm import Session, aliased

from app import idempotency
from app.auth import CurrentUser
from app.idempotency import IdempotencyRequest
from app.models import Blocker, Department, Initiative, Task, User
from app.schemas.blockers import BlockerOut, BlockerTaskRef
from app.schemas.common import DepartmentRef, InitiativeRef, PersonRef
from app.services import common
from app.services.errors import Conflict, Forbidden, NotFound, Unprocessable


# ---------------------------------------------------------------- read models

def get_blockers(session: Session, org_id: int, *criteria: Any) -> list[BlockerOut]:
    raiser = aliased(User)
    rows = session.execute(
        select(Blocker, Task, Initiative, raiser, Department)
        .join(Task, and_(Task.id == Blocker.task_id, Task.org_id == Blocker.org_id))
        .join(Initiative, and_(Initiative.id == Task.initiative_id, Initiative.org_id == Blocker.org_id))
        .join(raiser, and_(raiser.id == Blocker.raised_by, raiser.org_id == Blocker.org_id))
        .join(
            Department,
            and_(Department.id == Blocker.resolver_department_id, Department.org_id == Blocker.org_id),
        )
        .where(Blocker.org_id == org_id, *criteria)
        .order_by(Blocker.created_at, Blocker.id)
        .execution_options(populate_existing=True)
    ).all()
    return [
        BlockerOut(
            id=b.id,
            task=BlockerTaskRef(id=t.id, title=t.title, status=t.status),
            initiative=InitiativeRef(id=i.id, title=i.title),
            raised_by=PersonRef(id=r.id, name=r.name),
            resolver_department=DepartmentRef(id=d.id, name=d.name),
            description=b.description,
            created_at=b.created_at,
            resolved_at=b.resolved_at,
            resolution_note=b.resolution_note,
        )
        for b, t, i, r, d in rows
    ]


def blockers_user_can_resolve(session: Session, user: CurrentUser) -> list[BlockerOut]:
    """Open blockers where the user owns the initiative or manages the resolver department."""
    may_resolve = Initiative.owner_id == user.id
    if user.role == "manager" and user.department_id is not None:
        may_resolve = or_(may_resolve, Blocker.resolver_department_id == user.department_id)
    return get_blockers(session, user.org_id, Blocker.resolved_at.is_(None), may_resolve)


def _blocker_body(session: Session, org_id: int, blocker_id: int) -> dict:
    return get_blockers(session, org_id, Blocker.id == blocker_id)[0].model_dump(mode="json")


# ---------------------------------------------------------------- report

def report_blocker(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    task_id: int,
    resolver_department_id: int,
    description: str,
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        org_id = user.org_id
        task = common.get_task(session, org_id, task_id)
        if task.assignee_id != user.id:
            raise Forbidden("Only the assignee can report a blocker on this task")
        text = description.strip()
        if not text:
            raise Unprocessable("A description is required")
        if not common.department_exists(session, org_id, resolver_department_id):
            raise Unprocessable("Unknown resolver department")

        task = common.get_task(session, org_id, task_id, lock=True)
        if task.status not in ("in_progress", "blocked"):
            raise Conflict("Blockers can be reported only on tasks in progress or blocked")

        blocker_id = session.execute(
            insert(Blocker)
            .values(
                org_id=org_id,
                task_id=task_id,
                raised_by=user.id,
                resolver_department_id=resolver_department_id,
                description=text,
            )
            .returning(Blocker.id)
        ).scalar_one()
        changed = session.execute(
            update(Task)
            .where(Task.id == task_id, Task.org_id == org_id, Task.status.in_(("in_progress", "blocked")))
            .values(status="blocked")
            .returning(Task.id)
        ).scalar_one_or_none()
        if changed is None:
            raise Conflict("Blockers can be reported only on tasks in progress or blocked")
        return 201, _blocker_body(session, org_id, blocker_id)

    return idempotency.execute(session, user, idem, work)


# ---------------------------------------------------------------- resolve

def resolve_blocker(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    blocker_id: int,
    resolution_note: str | None,
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        org_id = user.org_id
        row = session.execute(
            select(Blocker.task_id, Blocker.resolver_department_id, Initiative.owner_id)
            .join(Task, and_(Task.id == Blocker.task_id, Task.org_id == Blocker.org_id))
            .join(Initiative, and_(Initiative.id == Task.initiative_id, Initiative.org_id == Blocker.org_id))
            .where(Blocker.id == blocker_id, Blocker.org_id == org_id)
        ).one_or_none()
        if row is None:
            raise NotFound("Blocker not found")

        is_owner = row.owner_id == user.id
        is_resolver_manager = (
            user.role == "manager" and user.department_id == row.resolver_department_id
        )
        if not (is_owner or is_resolver_manager):
            raise Forbidden("Only the initiative owner or a manager of the resolver department can resolve this blocker")

        note = (resolution_note or "").strip()
        if not note:
            raise Unprocessable("A resolution note is required")

        common.get_task(session, org_id, row.task_id, lock=True)
        resolved = session.execute(
            update(Blocker)
            .where(Blocker.id == blocker_id, Blocker.org_id == org_id, Blocker.resolved_at.is_(None))
            .values(resolved_at=func.now(), resolution_note=note)
            .returning(Blocker.id)
        ).scalar_one_or_none()
        if resolved is None:
            raise Conflict("The blocker is already resolved")

        still_open = session.execute(
            select(func.count())
            .select_from(Blocker)
            .where(Blocker.org_id == org_id, Blocker.task_id == row.task_id, Blocker.resolved_at.is_(None))
        ).scalar_one()
        if not still_open:
            unblocked = session.execute(
                update(Task)
                .where(Task.id == row.task_id, Task.org_id == org_id, Task.status == "blocked")
                .values(status="in_progress")
                .returning(Task.id)
            ).scalar_one_or_none()
            if unblocked is None:
                raise Conflict("The task is not blocked")
        return 200, _blocker_body(session, org_id, blocker_id)

    return idempotency.execute(session, user, idem, work)
