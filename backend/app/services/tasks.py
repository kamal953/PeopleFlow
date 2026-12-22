"""Tasks: create, assign, start, complete.

not_started -> in_progress -> completed, with in_progress <-> blocked (blockers.py).

- Create / assign: initiative owner only. Assignee needs an accepted participation.
- Assign only while not_started. Draft handoffs on the task follow the new
  assignee; a handoff past draft makes reassignment a 409.
- Start: the assignee. Every incoming cross-department handoff must be accepted
  and every same-department predecessor completed.
- Complete (manual): the assignee, only for a task with no outgoing handoffs.
  A task with outgoing handoffs completes when its last handoff is accepted.

The task row is locked (FOR UPDATE) before its state is checked; every state
change is a conditional UPDATE; no row means 409.
"""

from typing import Any

from sqlalchemy import and_, func, insert, or_, select, update
from sqlalchemy.orm import Session

from app import idempotency
from app.auth import CurrentUser
from app.idempotency import IdempotencyRequest
from app.models import Department, Dependency, Handoff, Task, User
from app.schemas.common import DepartmentRef, PersonRef
from app.schemas.tasks import TaskCreate, TaskOut
from app.services import common
from app.services.errors import Conflict, Forbidden, Unprocessable


# ---------------------------------------------------------------- read models

def get_tasks(session: Session, org_id: int, *criteria: Any) -> list[TaskOut]:
    rows = session.execute(
        select(Task, Department, User)
        .join(Department, and_(Department.id == Task.department_id, Department.org_id == Task.org_id))
        .outerjoin(User, and_(User.id == Task.assignee_id, User.org_id == Task.org_id))
        .where(Task.org_id == org_id, *criteria)
        .order_by(Task.due_date, Task.id)
        .execution_options(populate_existing=True)
    ).all()
    return [
        TaskOut(
            id=t.id,
            initiative_id=t.initiative_id,
            title=t.title,
            status=t.status,
            due_date=t.due_date,
            completed_at=t.completed_at,
            department=DepartmentRef(id=d.id, name=d.name),
            assignee=PersonRef(id=u.id, name=u.name) if u is not None else None,
        )
        for t, d, u in rows
    ]


def _task_body(session: Session, org_id: int, task_id: int) -> dict:
    return get_tasks(session, org_id, Task.id == task_id)[0].model_dump(mode="json")


# ---------------------------------------------------------------- create

def create_task(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    initiative_id: int,
    payload: TaskCreate,
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        org_id = user.org_id
        initiative = common.get_initiative(session, org_id, initiative_id, lock="share")
        common.ensure_owner(user, initiative, "Only the initiative owner can create tasks")

        title = payload.title.strip()
        if not title:
            raise Unprocessable("Title must not be empty")
        if not common.department_in_initiative(session, org_id, initiative.id, payload.department_id):
            raise Unprocessable("The department is not part of this initiative")
        if payload.assignee_id is not None and not common.has_accepted_participation(
            session, org_id, initiative.id, payload.assignee_id
        ):
            raise Unprocessable("The assignee needs an accepted participation in this initiative")
        common.ensure_active(initiative)

        task_id = session.execute(
            insert(Task)
            .values(
                org_id=org_id,
                initiative_id=initiative.id,
                department_id=payload.department_id,
                assignee_id=payload.assignee_id,
                title=title,
                status="not_started",
                due_date=payload.due_date,
            )
            .returning(Task.id)
        ).scalar_one()
        return 201, _task_body(session, org_id, task_id)

    return idempotency.execute(session, user, idem, work)


# ---------------------------------------------------------------- patch

def patch_task(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    task_id: int,
    action: str,
    assignee_id: int | None,
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        if action == "assign":
            assert assignee_id is not None
            _assign(session, user, task_id, assignee_id)
        elif action == "start":
            _start(session, user, task_id)
        else:
            _complete(session, user, task_id)
        return 200, _task_body(session, user.org_id, task_id)

    return idempotency.execute(session, user, idem, work)


def _assign(session: Session, user: CurrentUser, task_id: int, assignee_id: int) -> None:
    org_id = user.org_id
    task = common.get_task(session, org_id, task_id)
    initiative = common.get_initiative(session, org_id, task.initiative_id, lock="share")
    common.ensure_owner(user, initiative, "Only the initiative owner can assign tasks")
    if not common.has_accepted_participation(session, org_id, initiative.id, assignee_id):
        raise Unprocessable("The assignee needs an accepted participation in this initiative")
    common.ensure_active(initiative)

    task = common.get_task(session, org_id, task_id, lock=True)
    if task.status != "not_started":
        raise Conflict("Only a task that has not started can be assigned")

    handoffs = session.execute(
        select(Handoff.id, Handoff.status, Dependency.predecessor_task_id)
        .join(Dependency, and_(Dependency.id == Handoff.dependency_id, Dependency.org_id == Handoff.org_id))
        .where(
            Handoff.org_id == org_id,
            or_(Dependency.predecessor_task_id == task_id, Dependency.successor_task_id == task_id),
        )
        .with_for_update(of=Handoff)
    ).all()
    if any(h.status != "draft" for h in handoffs):
        raise Conflict("The task has a handoff that is no longer a draft")

    changed = session.execute(
        update(Task)
        .where(Task.id == task_id, Task.org_id == org_id, Task.status == "not_started")
        .values(assignee_id=assignee_id)
        .returning(Task.id)
    ).scalar_one_or_none()
    if changed is None:
        raise Conflict("Only a task that has not started can be assigned")

    outgoing = [h.id for h in handoffs if h.predecessor_task_id == task_id]
    incoming = [h.id for h in handoffs if h.predecessor_task_id != task_id]
    if outgoing:
        session.execute(
            update(Handoff)
            .where(Handoff.org_id == org_id, Handoff.id.in_(outgoing), Handoff.status == "draft")
            .values(giver_id=assignee_id)
        )
    if incoming:
        session.execute(
            update(Handoff)
            .where(Handoff.org_id == org_id, Handoff.id.in_(incoming), Handoff.status == "draft")
            .values(receiver_id=assignee_id)
        )


def _start(session: Session, user: CurrentUser, task_id: int) -> None:
    org_id = user.org_id
    task = common.get_task(session, org_id, task_id)
    if task.assignee_id != user.id:
        raise Forbidden("Only the assignee can start this task")
    initiative = common.get_initiative(session, org_id, task.initiative_id)
    common.ensure_active(initiative)

    task = common.get_task(session, org_id, task_id, lock=True)
    if task.status != "not_started":
        raise Conflict("Only a task that has not started can be started")

    predecessors = session.execute(
        select(Task.title, Task.department_id, Task.status, Handoff.status.label("handoff_status"))
        .select_from(Dependency)
        .join(Task, and_(Task.id == Dependency.predecessor_task_id, Task.org_id == Dependency.org_id))
        .outerjoin(Handoff, and_(Handoff.dependency_id == Dependency.id, Handoff.org_id == Dependency.org_id))
        .where(Dependency.org_id == org_id, Dependency.successor_task_id == task_id)
    ).all()
    waiting = []
    for p in predecessors:
        if p.department_id != task.department_id:
            if p.handoff_status != "accepted":
                waiting.append(f"handoff from '{p.title}' is not accepted")
        elif p.status != "completed":
            waiting.append(f"'{p.title}' is not completed")
    if waiting:
        raise Conflict("Cannot start yet: " + "; ".join(waiting))

    changed = session.execute(
        update(Task)
        .where(Task.id == task_id, Task.org_id == org_id, Task.status == "not_started")
        .values(status="in_progress")
        .returning(Task.id)
    ).scalar_one_or_none()
    if changed is None:
        raise Conflict("Only a task that has not started can be started")


def _complete(session: Session, user: CurrentUser, task_id: int) -> None:
    org_id = user.org_id
    task = common.get_task(session, org_id, task_id)
    if task.assignee_id != user.id:
        raise Forbidden("Only the assignee can complete this task")

    common.get_task(session, org_id, task_id, lock=True)
    outgoing = session.execute(
        select(func.count())
        .select_from(Handoff)
        .join(Dependency, and_(Dependency.id == Handoff.dependency_id, Dependency.org_id == Handoff.org_id))
        .where(Handoff.org_id == org_id, Dependency.predecessor_task_id == task_id)
    ).scalar_one()
    if outgoing:
        raise Conflict(
            "A task with outgoing handoffs completes automatically when its last handoff is accepted"
        )

    changed = session.execute(
        update(Task)
        .where(Task.id == task_id, Task.org_id == org_id, Task.status == "in_progress")
        .values(status="completed", completed_at=func.now())
        .returning(Task.id)
    ).scalar_one_or_none()
    if changed is None:
        raise Conflict("Only a task in progress can be completed")
