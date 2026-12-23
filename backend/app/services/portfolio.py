"""Phase 1, slice 1b: portfolio findings across active initiatives (GET /portfolio).

Computed from records on every request and never stored (claude.md B4).

- HR: every finding in the organization (HrPortfolio).
- Manager: only items their department takes part in (ManagerPortfolio): a
  blocker it resolves or whose blocked task is its own, a handoff where it is
  giver or receiver. The department filter is applied in the queries
  (`_involving`); the manager response model has no field for the other side's
  task titles, people or free text. Committed hours only for direct reports.
- Employee: 403.

Definitions reuse V1's (services/health.py): "overdue" is past due and not
completed (task) or accepted (handoff); "today" is the server's local date.
Thresholds (D7): a department pair is listed at 2 or more return events; a
resolver department is "shared" when its open blockers come from 2 or more
initiatives. Every list is alphabetical (template steps by position), never
ranked by size.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, aliased

from app.auth import CurrentUser
from app.models import (
    Blocker,
    Department,
    Dependency,
    Handoff,
    Initiative,
    InitiativeTemplate,
    Participation,
    Task,
    TemplateDependency,
    TemplateTask,
    TemplateVersion,
    User,
)
from app.schemas.blockers import BlockerOut
from app.schemas.common import DepartmentRef, InitiativeRef, PersonRef
from app.schemas.handoffs import HandoffOut
from app.schemas.portfolio import (
    CommittedHours,
    CommittedInitiative,
    DepartmentWaiting,
    HrPortfolio,
    ManagerOverdueHandoff,
    ManagerPortfolio,
    ManagerReturnPair,
    OverdueHandoff,
    ResolverSummary,
    ReturnPair,
    TaskTitleRef,
    TemplateLinkCounts,
    TemplateStepCounts,
    TemplateStepRef,
    TemplateStepsFinding,
    WaitingBlocker,
    WaitingOnYou,
    YourTaskWaiting,
)
from app.schemas.tasks import TaskOut
from app.services import blockers, handoffs, health, interventions, tasks
from app.services.errors import Forbidden

REPEATED_RETURN_EVENTS = 2  # D7
SHARED_INITIATIVES = 2  # D7
TEMPLATE_MIN_INITIATIVES = 2  # D6

ACTIVE = Initiative.status == "active"


def get_portfolio(
    session: Session, user: CurrentUser, today: date | None = None
) -> HrPortfolio | ManagerPortfolio:
    today = today or date.today()
    if user.role == "hr":
        return _hr_portfolio(session, user.org_id, today)
    if user.role == "manager":
        return _manager_portfolio(session, user, today)
    raise Forbidden("Only HR and managers can view the portfolio")


# ---------------------------------------------------------------- shared calculations

def _days_open(b: BlockerOut, today: date) -> int:
    return (today - b.created_at.astimezone().date()).days


def _successor_overdue(h: HandoffOut, today: date) -> bool:
    return health._task_overdue(h.receiver_task.due_date, h.receiver_task.status, today)


@dataclass
class _Pair:
    giver: DepartmentRef
    receiver: DepartmentRef
    return_events: int = 0
    handoffs_returned: int = 0
    handoffs_unaccepted: int = 0
    initiatives: dict[int, InitiativeRef] = field(default_factory=dict)


def _return_pairs(handoff_list: list[HandoffOut], dept_of: dict[int, DepartmentRef]) -> list[_Pair]:
    """Return events grouped by (giver task's department -> receiver task's
    department); pairs with at least REPEATED_RETURN_EVENTS, alphabetical."""
    pairs: dict[tuple[int, int], _Pair] = {}
    for h in handoff_list:
        returns = health.return_count(h)
        if returns == 0:
            continue
        giver, receiver = dept_of[h.giver_task.id], dept_of[h.receiver_task.id]
        pair = pairs.setdefault((giver.id, receiver.id), _Pair(giver, receiver))
        pair.return_events += returns
        pair.handoffs_returned += 1
        if h.status != "accepted":
            pair.handoffs_unaccepted += 1
        pair.initiatives[h.initiative.id] = h.initiative
    listed = [p for p in pairs.values() if p.return_events >= REPEATED_RETURN_EVENTS]
    return sorted(listed, key=lambda p: (p.giver.name, p.receiver.name, p.giver.id, p.receiver.id))


def _committed_hours(session: Session, org_id: int, *criteria: Any) -> list[CommittedHours]:
    """Accepted participations in active initiatives, summed per person; by name."""
    rows = session.execute(
        select(User, Department, Initiative.id, Initiative.title, Participation.hours_per_week)
        .join(Participation, and_(Participation.user_id == User.id, Participation.org_id == User.org_id))
        .join(Initiative, and_(Initiative.id == Participation.initiative_id, Initiative.org_id == Participation.org_id))
        .outerjoin(Department, and_(Department.id == User.department_id, Department.org_id == User.org_id))
        .where(User.org_id == org_id, Participation.status == "accepted", ACTIVE, *criteria)
        .order_by(User.name, User.id, Initiative.title, Initiative.id)
    ).all()
    people: dict[int, CommittedHours] = {}
    for person, department, initiative_id, title, hours in rows:
        entry = people.get(person.id)
        if entry is None:
            entry = people[person.id] = CommittedHours(
                person=PersonRef(id=person.id, name=person.name),
                department=DepartmentRef(id=department.id, name=department.name) if department else None,
                hours_per_week=0.0,
                initiatives=[],
            )
        entry.initiatives.append(
            CommittedInitiative(initiative=InitiativeRef(id=initiative_id, title=title), hours_per_week=float(hours))
        )
        entry.hours_per_week = round(entry.hours_per_week + float(hours), 2)
    return list(people.values())


# ---------------------------------------------------------------- HR

def _hr_portfolio(session: Session, org_id: int, today: date) -> HrPortfolio:
    active_ids = select(Initiative.id).where(Initiative.org_id == org_id, ACTIVE)
    task_list = tasks.get_tasks(session, org_id, Task.initiative_id.in_(active_ids))
    handoff_list = handoffs.get_handoffs(session, org_id, ACTIVE)
    open_blockers = blockers.get_blockers(session, org_id, ACTIVE, Blocker.resolved_at.is_(None))
    task_of = {t.id: t for t in task_list}
    dept_of = {t.id: t.department for t in task_list}

    groups: dict[int, list[BlockerOut]] = defaultdict(list)
    for b in open_blockers:
        groups[b.resolver_department.id].append(b)
    waiting = []
    for group in groups.values():
        initiatives = {b.initiative.id for b in group}
        waiting.append(
            DepartmentWaiting(
                department=group[0].resolver_department,
                open_blockers=len(group),
                initiatives=len(initiatives),
                shared=len(initiatives) >= SHARED_INITIATIVES,
                blockers=[
                    WaitingBlocker(
                        blocker_id=b.id,
                        initiative=b.initiative,
                        task=TaskTitleRef(id=b.task.id, title=b.task.title),
                        task_department=dept_of[b.task.id],
                        task_status=b.task.status,
                        days_open=_days_open(b, today),
                    )
                    for b in sorted(group, key=lambda b: (b.initiative.title, b.task.title, b.id))
                ],
            )
        )
    waiting.sort(key=lambda w: (w.department.name, w.department.id))

    overdue = [
        OverdueHandoff(
            handoff_id=h.id,
            initiative=h.initiative,
            giver_department=dept_of[h.giver_task.id],
            giver_task=TaskTitleRef(id=h.giver_task.id, title=h.giver_task.title),
            receiver_department=dept_of[h.receiver_task.id],
            receiver_task=TaskTitleRef(id=h.receiver_task.id, title=h.receiver_task.title),
            days_overdue=(today - h.due_date).days,
            successor_overdue=_successor_overdue(h, today),
        )
        for h in handoff_list
        if health.handoff_overdue(h, today)
    ]
    overdue.sort(key=lambda o: (o.initiative.title, o.giver_department.name, o.receiver_department.name, o.giver_task.id))

    return HrPortfolio(
        waiting_on_departments=waiting,
        repeated_returns=[
            ReturnPair(
                giver_department=p.giver,
                receiver_department=p.receiver,
                return_events=p.return_events,
                handoffs_returned=p.handoffs_returned,
                handoffs_unaccepted=p.handoffs_unaccepted,
                initiatives=sorted(p.initiatives.values(), key=lambda i: (i.title, i.id)),
            )
            for p in _return_pairs(handoff_list, dept_of)
        ],
        overdue_handoffs=overdue,
        template_steps=_template_steps(session, org_id, task_of, handoff_list, today),
        committed_hours=_committed_hours(session, org_id),
        interventions=interventions.for_hr_portfolio(session, org_id, today),
    )


def _template_steps(
    session: Session,
    org_id: int,
    task_of: dict[int, TaskOut],
    handoff_list: list[HandoffOut],
    today: date,
) -> list[TemplateStepsFinding]:
    """Per template version used by TEMPLATE_MIN_INITIATIVES or more active initiatives."""
    using = session.execute(
        select(Initiative.id, Initiative.title, Initiative.template_version_id)
        .where(Initiative.org_id == org_id, ACTIVE, Initiative.template_version_id.is_not(None))
        .order_by(Initiative.title, Initiative.id)
    ).all()
    initiatives_of: dict[int, list[InitiativeRef]] = defaultdict(list)
    for initiative_id, title, version_id in using:
        initiatives_of[version_id].append(InitiativeRef(id=initiative_id, title=title))
    version_ids = [v for v, used in initiatives_of.items() if len(used) >= TEMPLATE_MIN_INITIATIVES]
    if not version_ids:
        return []

    versions = session.execute(
        select(TemplateVersion.id, TemplateVersion.version, InitiativeTemplate.name)
        .join(
            InitiativeTemplate,
            and_(InitiativeTemplate.id == TemplateVersion.template_id, InitiativeTemplate.org_id == TemplateVersion.org_id),
        )
        .where(TemplateVersion.org_id == org_id, TemplateVersion.id.in_(version_ids))
        .order_by(InitiativeTemplate.name, TemplateVersion.version)
    ).all()
    steps = session.execute(
        select(TemplateTask)
        .where(TemplateTask.org_id == org_id, TemplateTask.version_id.in_(version_ids))
        .order_by(TemplateTask.position)
    ).scalars().all()
    links = session.execute(
        select(TemplateDependency).where(
            TemplateDependency.org_id == org_id, TemplateDependency.version_id.in_(version_ids)
        )
    ).scalars().all()
    initiative_ids = [i.id for v in version_ids for i in initiatives_of[v]]
    task_rows = session.execute(
        select(Task.id, Task.initiative_id, Task.template_task_id).where(
            Task.org_id == org_id, Task.initiative_id.in_(initiative_ids), Task.template_task_id.is_not(None)
        )
    ).all()

    task_for: dict[tuple[int, int], int] = {}  # (initiative, step) -> task id
    tasks_of_step: dict[int, list[TaskOut]] = defaultdict(list)
    for task_id, initiative_id, step_id in sorted(task_rows):
        task_for.setdefault((initiative_id, step_id), task_id)
        if task_id in task_of:
            tasks_of_step[step_id].append(task_of[task_id])
    handoff_for = {(h.giver_task.id, h.receiver_task.id): h for h in handoff_list}
    step_ref = {
        s.id: TemplateStepRef(position=s.position, title=s.title, department_role=s.department_role) for s in steps
    }

    findings = []
    for version_id, version, name in versions:
        used = initiatives_of[version_id]
        link_counts = []
        version_links = sorted(
            (d for d in links if d.version_id == version_id),
            key=lambda d: (step_ref[d.predecessor_template_task_id].position, step_ref[d.successor_template_task_id].position),
        )
        for d in version_links:
            created = []
            for initiative in used:
                pred = task_for.get((initiative.id, d.predecessor_template_task_id))
                succ = task_for.get((initiative.id, d.successor_template_task_id))
                h = handoff_for.get((pred, succ))
                if h is not None:
                    created.append(h)
            link_counts.append(
                TemplateLinkCounts(
                    from_step=step_ref[d.predecessor_template_task_id],
                    to_step=step_ref[d.successor_template_task_id],
                    initiatives_created=len(created),
                    handoffs_returned=sum(1 for h in created if health.return_count(h) > 0),
                    return_events=sum(health.return_count(h) for h in created),
                    overdue_now=sum(1 for h in created if health.handoff_overdue(h, today)),
                )
            )
        step_counts = [
            TemplateStepCounts(
                step=step_ref[s.id],
                tasks_overdue_now=sum(
                    1 for t in tasks_of_step[s.id] if health._task_overdue(t.due_date, t.status, today)
                ),
                tasks_completed_late=sum(
                    1
                    for t in tasks_of_step[s.id]
                    if t.status == "completed" and t.completed_at is not None
                    and t.completed_at.astimezone().date() > t.due_date
                ),
            )
            for s in steps
            if s.version_id == version_id
        ]
        findings.append(
            TemplateStepsFinding(template=name, version=version, initiatives=used, links=link_counts, steps=step_counts)
        )
    return findings


# ---------------------------------------------------------------- manager

@dataclass(frozen=True)
class _Scope:
    handoffs: Any
    blockers: Any


def _involving(org_id: int, department_id: int) -> _Scope:
    """The manager visibility filter, applied in the queries: handoffs where the
    department's task is giver or receiver, and blockers the department resolves
    or whose blocked task is its own."""
    pred = aliased(Task)
    succ = aliased(Task)
    handoff_scope = Handoff.dependency_id.in_(
        select(Dependency.id)
        .join(pred, and_(pred.id == Dependency.predecessor_task_id, pred.org_id == Dependency.org_id))
        .join(succ, and_(succ.id == Dependency.successor_task_id, succ.org_id == Dependency.org_id))
        .where(
            Dependency.org_id == org_id,
            or_(pred.department_id == department_id, succ.department_id == department_id),
        )
    )
    blocker_scope = or_(Blocker.resolver_department_id == department_id, Task.department_id == department_id)
    return _Scope(handoffs=handoff_scope, blockers=blocker_scope)


def _manager_portfolio(session: Session, user: CurrentUser, today: date) -> ManagerPortfolio:
    org_id, dept_id = user.org_id, user.department_id
    department = None
    handoff_list: list[HandoffOut] = []
    scope: _Scope | None = None
    open_blockers: list[BlockerOut] = []
    if dept_id is not None:
        row = session.execute(
            select(Department).where(Department.org_id == org_id, Department.id == dept_id)
        ).scalar_one()
        department = DepartmentRef(id=row.id, name=row.name)
        scope = _involving(org_id, dept_id)
        handoff_list = handoffs.get_handoffs(session, org_id, ACTIVE, scope.handoffs)
        open_blockers = blockers.get_blockers(session, org_id, ACTIVE, Blocker.resolved_at.is_(None), scope.blockers)

    task_ids = {b.task.id for b in open_blockers}
    for h in handoff_list:
        task_ids.update((h.giver_task.id, h.receiver_task.id))
    dept_of = (
        {t.id: t.department for t in tasks.get_tasks(session, org_id, Task.id.in_(task_ids))} if task_ids else {}
    )

    waiting_on_you, your_tasks = [], []
    resolved_by_you = [b for b in open_blockers if b.resolver_department.id == dept_id]
    for b in open_blockers:
        if dept_of[b.task.id].id == dept_id:
            your_tasks.append(
                YourTaskWaiting(
                    blocker_id=b.id,
                    initiative=b.initiative,
                    task=TaskTitleRef(id=b.task.id, title=b.task.title),
                    task_status=b.task.status,
                    resolver_department=b.resolver_department,
                    days_open=_days_open(b, today),
                )
            )
        else:  # the department resolves it: no task title
            waiting_on_you.append(
                WaitingOnYou(
                    blocker_id=b.id,
                    initiative=b.initiative,
                    task_department=dept_of[b.task.id],
                    task_status=b.task.status,
                    days_open=_days_open(b, today),
                )
            )
    waiting_on_you.sort(key=lambda w: (w.initiative.title, w.task_department.name, w.initiative.id))
    your_tasks.sort(key=lambda y: (y.initiative.title, y.task.title, y.task.id))
    initiatives_waiting = {b.initiative.id for b in resolved_by_you}

    overdue = []
    for h in handoff_list:
        if not health.handoff_overdue(h, today):
            continue
        giver, receiver = dept_of[h.giver_task.id], dept_of[h.receiver_task.id]
        if giver.id == dept_id:
            side, own, other = "giver", h.giver_task, receiver
        else:
            side, own, other = "receiver", h.receiver_task, giver
        overdue.append(
            ManagerOverdueHandoff(
                handoff_id=h.id,
                initiative=h.initiative,
                side=side,
                your_task=TaskTitleRef(id=own.id, title=own.title),
                other_department=other,
                days_overdue=(today - h.due_date).days,
                successor_overdue=_successor_overdue(h, today),
            )
        )
    overdue.sort(key=lambda o: (o.initiative.title, o.other_department.name, o.your_task.id))

    return ManagerPortfolio(
        department=department,
        waiting_on_you_summary=ResolverSummary(
            open_blockers=len(resolved_by_you),
            initiatives=len(initiatives_waiting),
            shared=len(initiatives_waiting) >= SHARED_INITIATIVES,
        ),
        waiting_on_you=waiting_on_you,
        your_tasks_waiting=your_tasks,
        return_pairs=[
            ManagerReturnPair(
                giver_department=p.giver,
                receiver_department=p.receiver,
                return_events=p.return_events,
                handoffs_returned=p.handoffs_returned,
                handoffs_unaccepted=p.handoffs_unaccepted,
            )
            for p in _return_pairs(handoff_list, dept_of)
        ],
        overdue_handoffs=overdue,
        committed_hours=_committed_hours(session, org_id, User.manager_id == user.id),
        # Phase 2: own interventions, plus others on items in the same scope.
        interventions=interventions.for_manager_portfolio(
            session, user,
            scope.handoffs if scope is not None else None,
            scope.blockers if scope is not None else None,
            today,
        ),
    )
