"""HR dashboard and initiative report. All numbers are computed from records
on every request (CLAUDE.md "Health and metrics"):

- Initiative completion: completed / all initiatives.
- On-time completion: tasks completed on or before due date / completed tasks
  (completion date in server-local time, like health's "today").
- Pending handoffs: unaccepted and past due.
- Blocker resolution time: resolved_at - created_at (average over resolved).
- Returned handoffs: total return events, and unaccepted handoffs with a return.
- Participation: accepted or completed participations.
- Feedback completion: reviewed / completed participations ("n/a" when zero).
- Skills documented: distinct skills with manager-confirmed evidence.
"""

from datetime import date
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.models import Initiative, Participation, Review, Skill, SkillEvidence, User
from app.schemas.blockers import BlockerOut
from app.schemas.common import PersonRef
from app.schemas.development import SkillRef
from app.schemas.handoffs import HandoffOut
from app.schemas.metrics import (
    BlockerMetrics,
    HandoffMetrics,
    HrDashboard,
    InitiativeHealthRow,
    InitiativeReport,
    ParticipationMetrics,
    Ratio,
    ReportInitiative,
    SkillsDocumented,
    StalledHandoff,
    TaskMetrics,
)
from app.schemas.tasks import TaskOut
from app.services import blockers, development, handoffs, health, initiatives, tasks
from app.services.errors import Forbidden

PARTICIPATING = ("accepted", "completed")


def ratio(numerator: int, denominator: int) -> Ratio:
    return Ratio(
        numerator=numerator,
        denominator=denominator,
        rate=round(numerator / denominator, 4) if denominator else None,
    )


# ---------------------------------------------------------------- pure calculations

def task_metrics(task_list: list[TaskOut], found: health.Findings) -> TaskMetrics:
    completed = [t for t in task_list if t.status == "completed" and t.completed_at is not None]
    on_time = sum(1 for t in completed if t.completed_at.astimezone().date() <= t.due_date)
    return TaskMetrics(
        total=len(task_list),
        completed=len(completed),
        on_time_completion=ratio(on_time, len(completed)),
        delayed=found.delayed_tasks,
    )


def handoff_metrics(handoff_list: list[HandoffOut], found: health.Findings) -> HandoffMetrics:
    return HandoffMetrics(
        total=len(handoff_list),
        accepted=sum(1 for h in handoff_list if h.status == "accepted"),
        pending=found.overdue_handoffs,
        stalled=[StalledHandoff(handoff=h, reason=reason) for h, reason in found.stalled],
        return_events=sum(health.return_count(h) for h in handoff_list),
        unaccepted_with_return=sum(
            1 for h in handoff_list if h.status != "accepted" and health.return_count(h) > 0
        ),
    )


def blocker_metrics(blocker_list: list[BlockerOut]) -> BlockerMetrics:
    resolved = [b for b in blocker_list if b.resolved_at is not None]
    hours = [(b.resolved_at - b.created_at).total_seconds() / 3600 for b in resolved]
    return BlockerMetrics(
        total=len(blocker_list),
        resolved=len(resolved),
        open=[b for b in blocker_list if b.resolved_at is None],
        average_resolution_hours=round(sum(hours) / len(hours), 1) if hours else None,
    )


# ---------------------------------------------------------------- record queries

def participation_metrics(session: Session, org_id: int, *criteria: Any) -> ParticipationMetrics:
    rows = dict(
        session.execute(
            select(Participation.status, func.count())
            .where(Participation.org_id == org_id, Participation.status.in_(PARTICIPATING), *criteria)
            .group_by(Participation.status)
        ).all()
    )
    reviewed = session.execute(
        select(func.count())
        .select_from(Review)
        .join(
            Participation,
            and_(Participation.id == Review.participation_id, Participation.org_id == Review.org_id),
        )
        .where(Review.org_id == org_id, Participation.status == "completed", *criteria)
    ).scalar_one()
    completed = rows.get("completed", 0)
    return ParticipationMetrics(
        participating=rows.get("accepted", 0) + completed,
        completed=completed,
        feedback_completion=ratio(reviewed, completed),
    )


def skills_documented(session: Session, org_id: int, *criteria: Any) -> SkillsDocumented:
    skills = session.execute(
        select(Skill.id, Skill.name)
        .join(SkillEvidence, and_(SkillEvidence.skill_id == Skill.id, SkillEvidence.org_id == Skill.org_id))
        .join(
            Participation,
            and_(Participation.id == SkillEvidence.participation_id, Participation.org_id == SkillEvidence.org_id),
        )
        .where(Skill.org_id == org_id, SkillEvidence.source == "manager_confirmed", *criteria)
        .distinct()
        .order_by(Skill.name)
    ).all()
    return SkillsDocumented(count=len(skills), skills=[SkillRef(id=s.id, name=s.name) for s in skills])


# ---------------------------------------------------------------- HR dashboard

def hr_dashboard(session: Session, user: CurrentUser, today: date | None = None) -> HrDashboard:
    if user.role != "hr":
        raise Forbidden("Only HR can view the HR dashboard")
    org_id = user.org_id
    today = today or date.today()

    task_list = tasks.get_tasks(session, org_id)
    handoff_list = handoffs.get_handoffs(session, org_id)
    blocker_list = blockers.get_blockers(session, org_id)
    found = health.find_issues(task_list, handoff_list, blocker_list, today)

    rows = []
    initiative_rows = session.execute(
        select(Initiative, User)
        .join(User, and_(User.id == Initiative.owner_id, User.org_id == Initiative.org_id))
        .where(Initiative.org_id == org_id)
        .order_by(Initiative.due_date, Initiative.id)
    ).all()
    for i, owner in initiative_rows:
        i_tasks = [t for t in task_list if t.initiative_id == i.id]
        i_handoffs = [h for h in handoff_list if h.initiative.id == i.id]
        i_blockers = [b for b in blocker_list if b.initiative.id == i.id]
        rows.append(
            InitiativeHealthRow(
                id=i.id,
                title=i.title,
                status=i.status,
                due_date=i.due_date,
                owner=PersonRef(id=owner.id, name=owner.name),
                health=health.compute_health(i_tasks, i_handoffs, i_blockers, today),
                tasks_total=len(i_tasks),
                tasks_completed=sum(1 for t in i_tasks if t.status == "completed"),
            )
        )

    return HrDashboard(
        initiative_completion=ratio(sum(1 for r in rows if r.status == "completed"), len(rows)),
        initiatives=rows,
        tasks=task_metrics(task_list, found),
        handoffs=handoff_metrics(handoff_list, found),
        blockers=blocker_metrics(blocker_list),
        participation=participation_metrics(session, org_id),
        skills_documented=skills_documented(session, org_id),
    )


# ---------------------------------------------------------------- initiative report

def initiative_report(
    session: Session, user: CurrentUser, initiative_id: int, today: date | None = None
) -> InitiativeReport:
    """HR, the owner and participants. Development text follows the privacy rule."""
    org_id = user.org_id
    today = today or date.today()
    detail = initiatives.get_initiative_detail(session, user, initiative_id, today=today)  # 404 / 403
    found = health.find_issues(detail.tasks, detail.handoffs, detail.blockers, today)
    in_initiative = Participation.initiative_id == detail.id

    return InitiativeReport(
        initiative=ReportInitiative(
            id=detail.id,
            title=detail.title,
            objective=detail.objective,
            success_measure=detail.success_measure,
            status=detail.status,
            due_date=detail.due_date,
            completed_at=detail.completed_at,
            outcome_note=detail.outcome_note,
            owner=detail.owner,
            sponsor=detail.sponsor,
        ),
        health=detail.health,
        tasks=task_metrics(detail.tasks, found),
        handoffs=handoff_metrics(detail.handoffs, found),
        blockers=blocker_metrics(detail.blockers),
        participation=participation_metrics(session, org_id, in_initiative),
        skills_documented=skills_documented(session, org_id, in_initiative),
        development=development.get_records(
            session, user, in_initiative, Participation.status.in_(PARTICIPATING)
        ),
    )
