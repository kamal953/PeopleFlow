"""Handoff lifecycle.

draft -> submitted -> accepted, or submitted -> returned -> submitted.

Rules:
- Submit: only the giver; the giver task must be in_progress.
- Accept / return: only the receiver.
- Return requires a non-empty reason (422).
- Accept is refused while the giver task is blocked.
- accepted is final.
- When the last outgoing handoff of a giver task is accepted, the giver task
  completes automatically. The giver task row is locked while checking.

Lock order is always giver task -> handoff, to avoid deadlocks.
Every state change is a conditional UPDATE ... WHERE status IN (expected)
RETURNING; no row means 409. The state change and its handoff_events row are
committed together by idempotency.execute.
"""

from typing import Any

from sqlalchemy import and_, func, insert, or_, select, update
from sqlalchemy.orm import Session, aliased

from app import idempotency
from app.auth import CurrentUser
from app.idempotency import IdempotencyRequest
from app.models import Dependency, Handoff, HandoffEvent, Initiative, Task, User
from app.schemas.handoffs import (
    HandoffEventOut,
    HandoffOut,
    InitiativeRef,
    PersonRef,
    TaskRef,
)
from app.services.errors import Conflict, Forbidden, NotFound, Unprocessable

# action -> (allowed current statuses, new status)
TRANSITIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "submit": (("draft", "returned"), "submitted"),
    "accept": (("submitted",), "accepted"),
    "return": (("submitted",), "returned"),
}


def record_event(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    handoff_id: int,
    action: str,
    reason: str | None,
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        handoff = _apply_event(session, user, handoff_id, action, reason)
        return 201, handoff.model_dump(mode="json")

    return idempotency.execute(session, user, idem, work)


def _apply_event(
    session: Session, user: CurrentUser, handoff_id: int, action: str, reason: str | None
) -> HandoffOut:
    org_id = user.org_id
    row = session.execute(
        select(Handoff.giver_id, Handoff.receiver_id, Dependency.predecessor_task_id)
        .join(
            Dependency,
            and_(Dependency.id == Handoff.dependency_id, Dependency.org_id == Handoff.org_id),
        )
        .where(Handoff.id == handoff_id, Handoff.org_id == org_id)
    ).one_or_none()
    if row is None:
        raise NotFound("Handoff not found")

    if action == "submit" and user.id != row.giver_id:
        raise Forbidden("Only the giver can submit this handoff")
    if action in ("accept", "return") and user.id != row.receiver_id:
        raise Forbidden(f"Only the receiver can {action} this handoff")

    clean_reason = (reason or "").strip() or None
    if action == "return" and clean_reason is None:
        raise Unprocessable("A reason is required to return a handoff")

    # Lock the giver task before touching the handoff.
    giver_task_status = session.execute(
        select(Task.status)
        .where(Task.id == row.predecessor_task_id, Task.org_id == org_id)
        .with_for_update()
    ).scalar_one()
    if action == "submit" and giver_task_status != "in_progress":
        raise Conflict("The giver task must be in progress to submit this handoff")
    if action == "accept" and giver_task_status == "blocked":
        raise Conflict("Cannot accept while the giver task is blocked")

    expected, new_status = TRANSITIONS[action]
    changed = session.execute(
        update(Handoff)
        .where(Handoff.id == handoff_id, Handoff.org_id == org_id, Handoff.status.in_(expected))
        .values(status=new_status)
        .returning(Handoff.id)
    ).scalar_one_or_none()
    if changed is None:
        raise Conflict(f"Handoff cannot be {_past(action)} from its current status")

    session.execute(
        insert(HandoffEvent).values(
            org_id=org_id,
            handoff_id=handoff_id,
            actor_id=user.id,
            action=action,
            reason=clean_reason,
        )
    )

    if action == "accept":
        _complete_giver_task_if_all_accepted(session, org_id, row.predecessor_task_id)

    return get_handoffs(session, org_id, Handoff.id == handoff_id)[0]


def _complete_giver_task_if_all_accepted(session: Session, org_id: int, task_id: int) -> None:
    """Caller must hold the giver task row lock."""
    remaining = session.execute(
        select(func.count())
        .select_from(Handoff)
        .join(
            Dependency,
            and_(Dependency.id == Handoff.dependency_id, Dependency.org_id == Handoff.org_id),
        )
        .where(
            Handoff.org_id == org_id,
            Dependency.predecessor_task_id == task_id,
            Handoff.status != "accepted",
        )
    ).scalar_one()
    if remaining:
        return
    completed = session.execute(
        update(Task)
        .where(Task.id == task_id, Task.org_id == org_id, Task.status == "in_progress")
        .values(status="completed", completed_at=func.now())
        .returning(Task.id)
    ).scalar_one_or_none()
    if completed is None:
        raise Conflict("The giver task cannot be completed from its current status")


def _past(action: str) -> str:
    return {"submit": "submitted", "accept": "accepted", "return": "returned"}[action]


def get_handoffs(session: Session, org_id: int, *criteria: Any) -> list[HandoffOut]:
    """Load handoffs (with people, tasks and event history) for one organization."""
    giver = aliased(User)
    receiver = aliased(User)
    giver_task = aliased(Task)
    receiver_task = aliased(Task)

    rows = session.execute(
        select(Handoff, giver, receiver, giver_task, receiver_task, Initiative)
        .join(
            Dependency,
            and_(Dependency.id == Handoff.dependency_id, Dependency.org_id == Handoff.org_id),
        )
        .join(giver, and_(giver.id == Handoff.giver_id, giver.org_id == Handoff.org_id))
        .join(receiver, and_(receiver.id == Handoff.receiver_id, receiver.org_id == Handoff.org_id))
        .join(
            giver_task,
            and_(
                giver_task.id == Dependency.predecessor_task_id,
                giver_task.org_id == Handoff.org_id,
            ),
        )
        .join(
            receiver_task,
            and_(
                receiver_task.id == Dependency.successor_task_id,
                receiver_task.org_id == Handoff.org_id,
            ),
        )
        .join(
            Initiative,
            and_(Initiative.id == giver_task.initiative_id, Initiative.org_id == Handoff.org_id),
        )
        .where(Handoff.org_id == org_id, *criteria)
        .order_by(Handoff.due_date, Handoff.id)
        .execution_options(populate_existing=True)
    ).all()
    if not rows:
        return []

    handoff_ids = [r[0].id for r in rows]
    events_by_handoff: dict[int, list[HandoffEventOut]] = {hid: [] for hid in handoff_ids}
    event_rows = session.execute(
        select(HandoffEvent, User.name)
        .join(User, and_(User.id == HandoffEvent.actor_id, User.org_id == HandoffEvent.org_id))
        .where(HandoffEvent.org_id == org_id, HandoffEvent.handoff_id.in_(handoff_ids))
        .order_by(HandoffEvent.created_at, HandoffEvent.id)
    ).all()
    for event, actor_name in event_rows:
        events_by_handoff[event.handoff_id].append(
            HandoffEventOut(
                id=event.id,
                action=event.action,
                reason=event.reason,
                actor=PersonRef(id=event.actor_id, name=actor_name),
                created_at=event.created_at,
            )
        )

    return [
        HandoffOut(
            id=h.id,
            status=h.status,
            criteria=h.criteria,
            due_date=h.due_date,
            initiative=InitiativeRef(id=ini.id, title=ini.title),
            giver=PersonRef(id=g.id, name=g.name),
            receiver=PersonRef(id=r.id, name=r.name),
            giver_task=TaskRef(id=gt.id, title=gt.title, status=gt.status, due_date=gt.due_date),
            receiver_task=TaskRef(
                id=rt.id, title=rt.title, status=rt.status, due_date=rt.due_date
            ),
            events=events_by_handoff[h.id],
        )
        for h, g, r, gt, rt, ini in rows
    ]


def handoffs_for_user(session: Session, user: CurrentUser) -> list[HandoffOut]:
    return get_handoffs(
        session, user.org_id, or_(Handoff.giver_id == user.id, Handoff.receiver_id == user.id)
    )
