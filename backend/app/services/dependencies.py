"""Dependencies between tasks.

- Initiative owner only.
- Both tasks belong to the same initiative and have assignees (422).
- Predecessor not completed, successor not_started (409).
- Lock the initiative row, then reject cycles (409).
- Different departments: a draft handoff is created in the same transaction,
  giver = predecessor's assignee, receiver = successor's assignee. criteria and
  due_date are then required (422).

Lock order: initiative (FOR UPDATE) -> both task rows (FOR UPDATE, by id).
"""

from typing import Any

from sqlalchemy import and_, insert, select, text
from sqlalchemy.orm import Session

from app import idempotency
from app.auth import CurrentUser
from app.idempotency import IdempotencyRequest
from app.models import Dependency, Handoff, Task
from app.schemas.dependencies import DependencyCreate, DependencyLink, DependencyOut
from app.services import common, handoffs
from app.services.errors import Conflict, Unprocessable

_CYCLE_SQL = text(
    """
    WITH RECURSIVE reachable(task_id) AS (
        SELECT successor_task_id FROM dependencies
         WHERE org_id = :org_id AND predecessor_task_id = :start
        UNION
        SELECT d.successor_task_id
          FROM dependencies d
          JOIN reachable r ON d.predecessor_task_id = r.task_id
         WHERE d.org_id = :org_id
    )
    SELECT 1 FROM reachable WHERE task_id = :target LIMIT 1
    """
)


def create_dependency(
    session: Session, user: CurrentUser, idem: IdempotencyRequest, payload: DependencyCreate
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        return 201, _create(session, user, payload).model_dump(mode="json")

    return idempotency.execute(session, user, idem, work)


def _create(session: Session, user: CurrentUser, payload: DependencyCreate) -> DependencyOut:
    org_id = user.org_id
    pred_id, succ_id = payload.predecessor_task_id, payload.successor_task_id

    predecessor = common.get_task(session, org_id, pred_id)
    successor = common.get_task(session, org_id, succ_id)
    initiative = common.get_initiative(session, org_id, predecessor.initiative_id)
    common.ensure_owner(user, initiative, "Only the initiative owner can create dependencies")
    if pred_id == succ_id:
        raise Unprocessable("A task cannot depend on itself")
    if predecessor.initiative_id != successor.initiative_id:
        raise Unprocessable("Both tasks must belong to the same initiative")

    initiative = common.get_initiative(session, org_id, initiative.id, lock="update")

    # Lock both tasks in id order and re-read them: values below are authoritative.
    locked = {t_id: common.get_task(session, org_id, t_id, lock=True) for t_id in sorted((pred_id, succ_id))}
    predecessor, successor = locked[pred_id], locked[succ_id]

    if predecessor.assignee_id is None or successor.assignee_id is None:
        raise Unprocessable("Both tasks need an assignee")
    cross_department = predecessor.department_id != successor.department_id
    criteria = (payload.criteria or "").strip()
    if cross_department and (not criteria or payload.due_date is None):
        raise Unprocessable("criteria and due_date are required for a cross-department handoff")

    common.ensure_active(initiative)
    if predecessor.status == "completed":
        raise Conflict("The predecessor task is already completed")
    if successor.status != "not_started":
        raise Conflict("The successor task has already started")

    exists = session.execute(
        select(Dependency.id).where(
            Dependency.org_id == org_id,
            Dependency.predecessor_task_id == pred_id,
            Dependency.successor_task_id == succ_id,
        )
    ).first()
    if exists is not None:
        raise Conflict("This dependency already exists")

    # Adding pred -> succ closes a cycle if pred is already reachable from succ.
    if session.execute(_CYCLE_SQL, {"org_id": org_id, "start": succ_id, "target": pred_id}).first():
        raise Conflict("This dependency would create a cycle")

    dependency_id = session.execute(
        insert(Dependency)
        .values(org_id=org_id, predecessor_task_id=pred_id, successor_task_id=succ_id)
        .returning(Dependency.id)
    ).scalar_one()

    handoff_out = None
    if cross_department:
        handoff_id = session.execute(
            insert(Handoff)
            .values(
                org_id=org_id,
                dependency_id=dependency_id,
                giver_id=predecessor.assignee_id,
                receiver_id=successor.assignee_id,
                criteria=criteria,
                due_date=payload.due_date,
                status="draft",
            )
            .returning(Handoff.id)
        ).scalar_one()
        handoff_out = handoffs.get_handoffs(session, org_id, Handoff.id == handoff_id)[0]

    return DependencyOut(
        id=dependency_id,
        predecessor_task_id=pred_id,
        successor_task_id=succ_id,
        handoff=handoff_out,
    )


def get_dependency_links(session: Session, org_id: int, initiative_id: int) -> list[DependencyLink]:
    rows = session.execute(
        select(
            Dependency.id,
            Dependency.predecessor_task_id,
            Dependency.successor_task_id,
            Handoff.id.label("handoff_id"),
        )
        .join(Task, and_(Task.id == Dependency.predecessor_task_id, Task.org_id == Dependency.org_id))
        .outerjoin(Handoff, and_(Handoff.dependency_id == Dependency.id, Handoff.org_id == Dependency.org_id))
        .where(Dependency.org_id == org_id, Task.initiative_id == initiative_id)
        .order_by(Dependency.id)
    ).all()
    return [
        DependencyLink(
            id=r.id,
            predecessor_task_id=r.predecessor_task_id,
            successor_task_id=r.successor_task_id,
            handoff_id=r.handoff_id,
        )
        for r in rows
    ]
