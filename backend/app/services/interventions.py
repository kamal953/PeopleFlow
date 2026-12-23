"""Phase 2: interventions (claude.md B5). The only code that writes intervention rows.

Actions: note on an open blocker or unaccepted handoff; escalate an open
blocker to the resolver department's managers; edit_handoff (the initiative
owner changes criteria and/or due date of a draft or returned handoff, and both
previous values are stored). The person allowed to act also approves (P2-D1);
no V1 permission is widened.

Lock order follows V1 (initiative, then task, then handoff or blocker):
- initiative FOR SHARE, so a concurrent completion serialises with us;
- blocker target: the blocked task row FOR UPDATE, then the blocker FOR UPDATE,
  rechecking that it is still open. V1's resolution locks the same task row
  first, so escalation and resolution serialise;
- handoff target: the giver task row FOR UPDATE, then the handoff FOR UPDATE.
  V1's submit locks the same giver task row first, so an edit and a submit
  serialise. edit_handoff then changes the handoff with a conditional UPDATE
  (status draft or returned); no row means 409. handoff_events is untouched.

The notifier runs only after commit, only when the action really ran (an
idempotent replay sends nothing), and its failure never changes the response.

Outcomes are computed on every request from recorded timestamps and never
stored. Interventions never change findings, health or metrics (P2-D14).
"""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session, aliased

from app import idempotency
from app.auth import CurrentUser
from app.idempotency import IdempotencyRequest
from app.models import Blocker, Department, Dependency, Handoff, Initiative, Intervention, Task, User
from app.schemas.blockers import BlockerOut
from app.schemas.common import DepartmentRef, InitiativeRef, PersonRef
from app.schemas.handoffs import HandoffOut
from app.schemas.interventions import (
    HrIntervention,
    HrTarget,
    InterventionCreate,
    InterventionFull,
    InterventionLimited,
    InterventionOutcome,
    ManagerOtherIntervention,
    ManagerOwnIntervention,
    ManagerTarget,
    TaskTitle,
)
from app.services import blockers as blocker_service
from app.services import common, health, notifier
from app.services import handoffs as handoff_service
from app.services import tasks as task_service
from app.services.errors import Conflict, Forbidden, NotFound, Unprocessable

DAY_SECONDS = 86400


# ---------------------------------------------------------------- recording

@dataclass(frozen=True)
class Recorded:
    intervention_id: int
    recipient_user_ids: list[int] | None  # escalate only


def _actor_role_for_blocker(user: CurrentUser, initiative: Initiative, task_dept: int, resolver_dept: int,
                            action: str) -> str:
    """First matching column of the permission matrix, from the left."""
    if user.role == "hr":
        return "hr"
    if initiative.owner_id == user.id:
        return "owner"
    if user.role == "manager" and user.department_id is not None:
        dept = user.department_id
        if action == "note" and dept in (task_dept, resolver_dept):
            return "manager"
        if action == "escalate" and dept == task_dept and dept != resolver_dept:
            return "manager"
    if action == "escalate":
        raise Forbidden(
            "Only HR, the initiative owner, or a manager whose department's task is blocked by "
            "another department can escalate this blocker"
        )
    raise Forbidden("Only HR, the initiative owner, or a manager of an involved department can add a note here")


def _actor_role_for_handoff(user: CurrentUser, initiative: Initiative, giver_dept: int, receiver_dept: int) -> str:
    if user.role == "hr":
        return "hr"
    if initiative.owner_id == user.id:
        return "owner"
    if user.role == "manager" and user.department_id in (giver_dept, receiver_dept):
        return "manager"
    raise Forbidden("Only HR, the initiative owner, or a manager of an involved department can add a note here")


def _resolver_managers(session: Session, org_id: int, department_id: int, actor_id: int) -> list[int]:
    """V1's rule: every user with role manager in that department, without the actor."""
    return list(
        session.execute(
            select(User.id)
            .where(
                User.org_id == org_id,
                User.role == "manager",
                User.department_id == department_id,
                User.id != actor_id,
            )
            .order_by(User.id)
        ).scalars()
    )


def record(
    session: Session,
    user: CurrentUser,
    initiative_id: int,
    payload: InterventionCreate,
    created_at: datetime | None = None,
) -> Recorded:
    """Check, lock and insert one intervention. Does not commit. `created_at` is
    for the sample-data seed only; the API never passes it."""
    org_id = user.org_id
    if (payload.handoff_id is None) == (payload.blocker_id is None):
        raise Unprocessable("Give exactly one target: handoff_id or blocker_id")
    if payload.action == "escalate" and payload.blocker_id is None:
        raise Unprocessable("Only an open blocker can be escalated")
    editing = payload.action == "edit_handoff"
    note = (payload.note or "").strip()
    new_criteria: str | None = None
    if editing:
        if payload.handoff_id is None:
            raise Unprocessable("Only a handoff can be edited")
        if payload.criteria is None and payload.due_date is None:
            raise Unprocessable("Give new criteria, a new due date, or both")
        if payload.criteria is not None:
            new_criteria = payload.criteria.strip()
            if not new_criteria:
                raise Unprocessable("The criteria must not be empty")
        if payload.due_date is not None and payload.due_date < date.today():
            raise Unprocessable("The due date must not be in the past")
    else:
        if payload.criteria is not None or payload.due_date is not None:
            raise Unprocessable("criteria and due_date are only for edit_handoff")
        if not note:
            raise Unprocessable("A note is required")
    previous_criteria: str | None = None
    previous_due_date: date | None = None

    initiative = common.get_initiative(session, org_id, initiative_id, lock="share")
    recipients: list[int] | None = None

    if payload.blocker_id is not None:
        row = session.execute(
            select(Blocker.task_id, Blocker.resolver_department_id, Task.department_id, Task.initiative_id)
            .join(Task, and_(Task.id == Blocker.task_id, Task.org_id == Blocker.org_id))
            .where(Blocker.id == payload.blocker_id, Blocker.org_id == org_id)
        ).one_or_none()
        if row is None or row.initiative_id != initiative.id:
            raise NotFound("Blocker not found")
        role = _actor_role_for_blocker(user, initiative, row.department_id, row.resolver_department_id, payload.action)
        common.ensure_active(initiative)
        common.get_task(session, org_id, row.task_id, lock=True)
        resolved_at = session.execute(
            select(Blocker.resolved_at)
            .where(Blocker.id == payload.blocker_id, Blocker.org_id == org_id)
            .with_for_update()
        ).scalar_one()
        if resolved_at is not None:
            raise Conflict("The blocker is already resolved")
        if payload.action == "escalate":
            earlier = session.execute(
                select(Intervention.id).where(
                    Intervention.org_id == org_id,
                    Intervention.blocker_id == payload.blocker_id,
                    Intervention.actor_id == user.id,
                    Intervention.action == "escalate",
                )
            ).first()
            if earlier is not None:
                raise Conflict("You have already escalated this blocker")
            recipients = _resolver_managers(session, org_id, row.resolver_department_id, user.id)
    else:
        giver = aliased(Task)
        receiver = aliased(Task)
        row = session.execute(
            select(giver.id.label("giver_task_id"), giver.department_id.label("giver_dept"),
                   receiver.department_id.label("receiver_dept"), giver.initiative_id)
            .select_from(Handoff)
            .join(Dependency, and_(Dependency.id == Handoff.dependency_id, Dependency.org_id == Handoff.org_id))
            .join(giver, and_(giver.id == Dependency.predecessor_task_id, giver.org_id == Handoff.org_id))
            .join(receiver, and_(receiver.id == Dependency.successor_task_id, receiver.org_id == Handoff.org_id))
            .where(Handoff.id == payload.handoff_id, Handoff.org_id == org_id)
        ).one_or_none()
        if row is None or row.initiative_id != initiative.id:
            raise NotFound("Handoff not found")
        if editing:
            # Permission comes from ownership alone, whatever the account role.
            if initiative.owner_id != user.id:
                raise Forbidden("Only the initiative owner can edit a handoff")
            # The role snapshot keeps B5's priority (HR > owner > manager), so an
            # HR user who owns the initiative is recorded as HR.
            role = "hr" if user.role == "hr" else "owner"
        else:
            role = _actor_role_for_handoff(user, initiative, row.giver_dept, row.receiver_dept)
        common.ensure_active(initiative)
        common.get_task(session, org_id, row.giver_task_id, lock=True)
        current = session.execute(
            select(Handoff.status, Handoff.criteria, Handoff.due_date)
            .where(Handoff.id == payload.handoff_id, Handoff.org_id == org_id)
            .with_for_update()
        ).one()
        if not editing and current.status == "accepted":
            raise Conflict("The handoff is already accepted")
        if editing:
            # Both previous values, read under the lock, even if one field changes.
            previous_criteria, previous_due_date = current.criteria, current.due_date
            criteria = new_criteria if new_criteria is not None else current.criteria
            due_date = payload.due_date if payload.due_date is not None else current.due_date
            # The conditional UPDATE decides whether the handoff may change.
            changed = session.execute(
                update(Handoff)
                .where(
                    Handoff.id == payload.handoff_id,
                    Handoff.org_id == org_id,
                    Handoff.status.in_(("draft", "returned")),
                )
                .values(criteria=criteria, due_date=due_date)
                .returning(Handoff.id)
            ).scalar_one_or_none()
            if changed is None:
                raise Conflict(
                    f"The handoff is {current.status}; only a draft or returned handoff can be edited"
                )
            if (criteria, due_date) == (previous_criteria, previous_due_date):
                # Raising rolls the UPDATE back with the rest of the transaction.
                raise Unprocessable("Nothing to change: the criteria and due date already have these values")

    values: dict[str, Any] = dict(
        org_id=org_id,
        initiative_id=initiative.id,
        handoff_id=payload.handoff_id,
        blocker_id=payload.blocker_id,
        actor_id=user.id,
        actor_role=role,
        actor_department_id=user.department_id,
        action=payload.action,
        note=note or None,
        previous_criteria=previous_criteria,
        previous_due_date=previous_due_date,
    )
    if created_at is not None:
        values["created_at"] = created_at
    intervention = Intervention(**values)
    session.add(intervention)
    session.flush()
    return Recorded(intervention_id=intervention.id, recipient_user_ids=recipients)


def create_intervention(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    initiative_id: int,
    payload: InterventionCreate,
) -> tuple[int, Any]:
    ran: list[Recorded] = []

    def work() -> tuple[int, Any]:
        recorded = record(session, user, initiative_id, payload)
        ran.append(recorded)
        full = _initiative_views(session, user, Intervention.id == recorded.intervention_id)[0]
        body = full.model_dump(mode="json")
        if recorded.recipient_user_ids is not None:
            body["recipient_user_ids"] = recorded.recipient_user_ids
            body["recipients"] = "managers" if recorded.recipient_user_ids else "none"
        return 201, body

    status_code, body = idempotency.execute(session, user, idem, work)
    # After commit. A replay returns the saved response without running work(),
    # so `ran` is empty and nothing is sent. Empty recipients: no call at all.
    if ran and ran[0].recipient_user_ids:
        notifier.send_after_commit(
            ran[0].recipient_user_ids,
            "blocker_escalated",
            {"intervention_id": ran[0].intervention_id, "blocker_id": payload.blocker_id or 0},
        )
    return status_code, body


# ---------------------------------------------------------------- reading

@dataclass(frozen=True)
class _Row:
    intervention: Intervention
    actor: PersonRef
    actor_department: str | None
    initiative: InitiativeRef


def _label(row: _Row) -> str:
    role = row.intervention.actor_role
    if role == "hr":
        return "HR"
    if role == "owner":
        return "Owner"
    return f"{row.actor_department} manager" if row.actor_department else "Manager"


def _whole_days(start: datetime, end: datetime) -> int:
    return max(0, int((end - start).total_seconds() // DAY_SECONDS))


def compute_outcome(
    created_at: datetime,
    blocker: BlockerOut | None,
    handoff: HandoffOut | None,
    now: datetime,
    today: date,
) -> InterventionOutcome:
    """Pure: from recorded transition timestamps (P2-D9)."""
    if blocker is not None:
        if blocker.resolved_at is not None:
            return InterventionOutcome(status="resolved", days=_whole_days(created_at, blocker.resolved_at), overdue=None)
        return InterventionOutcome(status="open", days=_whole_days(created_at, now), overdue=None)
    assert handoff is not None
    accepts = [e.created_at for e in handoff.events if e.action == "accept" and e.created_at > created_at]
    if accepts:
        return InterventionOutcome(status="accepted", days=_whole_days(created_at, min(accepts)), overdue=None)
    return InterventionOutcome(
        status="unaccepted", days=_whole_days(created_at, now), overdue=health.handoff_overdue(handoff, today)
    )


@dataclass
class _Context:
    rows: list[_Row]
    blockers: dict[int, BlockerOut]
    handoffs: dict[int, HandoffOut]
    dept_of: dict[int, DepartmentRef]
    title_of: dict[int, str]


def _load(session: Session, org_id: int, *criteria: Any) -> _Context:
    actor = aliased(User)
    rows = [
        _Row(intervention=i, actor=PersonRef(id=u.id, name=u.name), actor_department=d,
             initiative=InitiativeRef(id=ini.id, title=ini.title))
        for i, u, d, ini in session.execute(
            select(Intervention, actor, Department.name, Initiative)
            .join(actor, and_(actor.id == Intervention.actor_id, actor.org_id == Intervention.org_id))
            .join(Initiative, and_(Initiative.id == Intervention.initiative_id,
                                   Initiative.org_id == Intervention.org_id))
            .outerjoin(Department, and_(Department.id == Intervention.actor_department_id,
                                        Department.org_id == Intervention.org_id))
            .where(Intervention.org_id == org_id, *criteria)
            .order_by(Initiative.title, Intervention.created_at, Intervention.id)
        ).all()
    ]
    blocker_ids = [r.intervention.blocker_id for r in rows if r.intervention.blocker_id is not None]
    handoff_ids = [r.intervention.handoff_id for r in rows if r.intervention.handoff_id is not None]
    blockers = {b.id: b for b in blocker_service.get_blockers(session, org_id, Blocker.id.in_(blocker_ids))} \
        if blocker_ids else {}
    handoffs = {h.id: h for h in handoff_service.get_handoffs(session, org_id, Handoff.id.in_(handoff_ids))} \
        if handoff_ids else {}
    task_ids = {b.task.id for b in blockers.values()}
    for h in handoffs.values():
        task_ids.update((h.giver_task.id, h.receiver_task.id))
    task_list = task_service.get_tasks(session, org_id, Task.id.in_(task_ids)) if task_ids else []
    return _Context(
        rows=rows,
        blockers=blockers,
        handoffs=handoffs,
        dept_of={t.id: t.department for t in task_list},
        title_of={t.id: t.title for t in task_list},
    )


def _outcome(ctx: _Context, row: _Row, now: datetime, today: date) -> InterventionOutcome:
    i = row.intervention
    return compute_outcome(
        i.created_at,
        ctx.blockers.get(i.blocker_id) if i.blocker_id is not None else None,
        ctx.handoffs.get(i.handoff_id) if i.handoff_id is not None else None,
        now,
        today,
    )


def _clock(today: date | None) -> tuple[datetime, date]:
    return datetime.now(timezone.utc), today or date.today()


def _initiative_views(
    session: Session, user: CurrentUser, *criteria: Any, initiative: Initiative | None = None,
    today: date | None = None,
) -> list[InterventionFull | InterventionLimited]:
    ctx = _load(session, user.org_id, *criteria)
    now, today = _clock(today)
    views: list[InterventionFull | InterventionLimited] = []
    for row in ctx.rows:
        i = row.intervention
        common_fields = dict(
            id=i.id, action=i.action, handoff_id=i.handoff_id, blocker_id=i.blocker_id,
            created_at=i.created_at, outcome=_outcome(ctx, row, now, today),
        )
        owner_id = initiative.owner_id if initiative is not None else None
        if user.role == "hr" or owner_id == user.id or i.actor_id == user.id:
            views.append(InterventionFull(
                **common_fields, actor=row.actor, actor_label=_label(row), note=i.note,
                previous_criteria=i.previous_criteria, previous_due_date=i.previous_due_date,
            ))
        else:
            views.append(InterventionLimited(**common_fields))
    return views


def for_initiative(
    session: Session, user: CurrentUser, initiative: Initiative, today: date | None = None
) -> list[InterventionFull | InterventionLimited]:
    """The caller may already read the initiative (checked by the caller)."""
    views = _initiative_views(
        session, user, Intervention.initiative_id == initiative.id, initiative=initiative, today=today
    )
    # Chronological on the initiative page.
    return sorted(views, key=lambda v: (v.created_at, v.id))


def _hr_target(ctx: _Context, i: Intervention) -> HrTarget:
    empty = dict(task=None, task_department=None, resolver_department=None, giver_department=None,
                 giver_task=None, receiver_department=None, receiver_task=None)
    if i.blocker_id is not None:
        b = ctx.blockers[i.blocker_id]
        return HrTarget(**{**empty, "kind": "blocker", "id": b.id,
                           "task": TaskTitle(id=b.task.id, title=b.task.title),
                           "task_department": ctx.dept_of[b.task.id],
                           "resolver_department": b.resolver_department})
    h = ctx.handoffs[i.handoff_id]
    return HrTarget(**{**empty, "kind": "handoff", "id": h.id,
                       "giver_department": ctx.dept_of[h.giver_task.id],
                       "giver_task": TaskTitle(id=h.giver_task.id, title=h.giver_task.title),
                       "receiver_department": ctx.dept_of[h.receiver_task.id],
                       "receiver_task": TaskTitle(id=h.receiver_task.id, title=h.receiver_task.title)})


def for_hr_portfolio(session: Session, org_id: int, today: date) -> list[HrIntervention]:
    ctx = _load(session, org_id, Initiative.status == "active")
    now, today = _clock(today)
    return [
        HrIntervention(
            id=row.intervention.id, action=row.intervention.action, created_at=row.intervention.created_at,
            initiative=row.initiative, target=_hr_target(ctx, row.intervention), actor=row.actor,
            actor_label=_label(row), note=row.intervention.note,
            previous_criteria=row.intervention.previous_criteria,
            previous_due_date=row.intervention.previous_due_date,
            outcome=_outcome(ctx, row, now, today),
        )
        for row in ctx.rows
    ]


def _manager_target(ctx: _Context, i: Intervention, dept_id: int | None) -> ManagerTarget:
    def own(task_id: int) -> TaskTitle | None:
        if dept_id is not None and ctx.dept_of[task_id].id == dept_id:
            return TaskTitle(id=task_id, title=ctx.title_of[task_id])
        return None

    if i.blocker_id is not None:
        b = ctx.blockers[i.blocker_id]
        return ManagerTarget(kind="blocker", id=b.id, task_department=ctx.dept_of[b.task.id],
                             resolver_department=b.resolver_department, giver_department=None,
                             receiver_department=None, your_task=own(b.task.id))
    h = ctx.handoffs[i.handoff_id]
    return ManagerTarget(kind="handoff", id=h.id, task_department=None, resolver_department=None,
                         giver_department=ctx.dept_of[h.giver_task.id],
                         receiver_department=ctx.dept_of[h.receiver_task.id],
                         your_task=own(h.giver_task.id) or own(h.receiver_task.id))


def for_manager_portfolio(
    session: Session, user: CurrentUser, handoff_scope: Any, blocker_scope: Any, today: date
) -> list[ManagerOwnIntervention | ManagerOtherIntervention]:
    """Own interventions, plus others on items involving the manager's department.
    handoff_scope / blocker_scope are the Phase 1 visibility criteria (None when
    the manager has no department); the filter runs in the query."""
    org_id = user.org_id
    visible = [Intervention.actor_id == user.id]
    if handoff_scope is not None and blocker_scope is not None:
        visible.append(Intervention.handoff_id.in_(
            select(Handoff.id).where(Handoff.org_id == org_id, handoff_scope)))
        visible.append(Intervention.blocker_id.in_(
            select(Blocker.id)
            .join(Task, and_(Task.id == Blocker.task_id, Task.org_id == Blocker.org_id))
            .where(Blocker.org_id == org_id, blocker_scope)))
    ctx = _load(session, org_id, Initiative.status == "active", or_(*visible))
    now, today = _clock(today)
    views: list[ManagerOwnIntervention | ManagerOtherIntervention] = []
    for row in ctx.rows:
        i = row.intervention
        fields = dict(id=i.id, action=i.action, created_at=i.created_at, initiative=row.initiative,
                      target=_manager_target(ctx, i, user.department_id), actor_label=_label(row),
                      outcome=_outcome(ctx, row, now, today))
        if i.actor_id == user.id:
            views.append(ManagerOwnIntervention(**fields, note=i.note, previous_criteria=i.previous_criteria,
                                                previous_due_date=i.previous_due_date))
        else:
            views.append(ManagerOtherIntervention(**fields))
    return views
