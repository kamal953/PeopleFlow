"""Employee development: reflections, reviews and skill evidence.

- Reflection: the participant, once, on a completed participation. It may add
  self_reported skill evidence.
- Review: the employee's manager (users.manager_id), once, on a completed
  participation. It may confirm self-reported evidence or add evidence; both
  end up manager_confirmed with confirmed_by.
- Skill evidence must point to a skill of the organization and to a completed
  task of the same initiative assigned to that participant (422 otherwise).
- Reflection and review text is visible only to the employee, their manager
  and HR. Others see only whether a reflection was submitted and
  "reviewed" / "not reviewed". No scores, ratings or rankings.

Writes lock the participation row (FOR UPDATE) so evidence for one
participation is written one request at a time.
"""

from typing import Any

from sqlalchemy import and_, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, aliased

from app import idempotency
from app.auth import CurrentUser
from app.idempotency import IdempotencyRequest
from app.models import Participation, Reflection, Review, Skill, SkillEvidence, Task, User
from app.schemas.common import PersonRef
from app.schemas.development import (
    DevelopmentRecord,
    ReflectionIn,
    ReflectionOut,
    ReviewIn,
    ReviewOut,
    SkillClaim,
    SkillEvidenceOut,
    SkillRef,
    TaskBrief,
)
from app.services import participations
from app.services.errors import Conflict, Forbidden, NotFound, Unprocessable


# ---------------------------------------------------------------- privacy

def can_view_text(viewer: CurrentUser, employee_id: int, employee_manager_id: int | None) -> bool:
    return viewer.role == "hr" or viewer.id == employee_id or (
        employee_manager_id is not None and viewer.id == employee_manager_id
    )


# ---------------------------------------------------------------- read model

def get_records(session: Session, viewer: CurrentUser, *criteria: Any) -> list[DevelopmentRecord]:
    """Development records for the participations matching `criteria`, with
    text included only where the viewer may read it."""
    org_id = viewer.org_id
    parts = participations.get_participations(session, org_id, *criteria)
    if not parts:
        return []
    pids = [p.id for p in parts]
    user_ids = {p.user.id for p in parts}
    initiative_ids = {p.initiative.id for p in parts}

    managers = dict(
        session.execute(
            select(User.id, User.manager_id).where(User.org_id == org_id, User.id.in_(user_ids))
        ).all()
    )
    reflections = {
        r.participation_id: r
        for r in session.execute(
            select(Reflection).where(Reflection.org_id == org_id, Reflection.participation_id.in_(pids))
        ).scalars()
    }
    reviewer = aliased(User)
    reviews = {
        r.participation_id: (r, name)
        for r, name in session.execute(
            select(Review, reviewer.name)
            .join(reviewer, and_(reviewer.id == Review.reviewer_id, reviewer.org_id == Review.org_id))
            .where(Review.org_id == org_id, Review.participation_id.in_(pids))
        ).all()
    }
    confirmer = aliased(User)
    evidence: dict[int, list[SkillEvidenceOut]] = {pid: [] for pid in pids}
    for e, skill, task, confirmer_name in session.execute(
        select(SkillEvidence, Skill, Task, confirmer.name)
        .join(Skill, and_(Skill.id == SkillEvidence.skill_id, Skill.org_id == SkillEvidence.org_id))
        .join(Task, and_(Task.id == SkillEvidence.task_id, Task.org_id == SkillEvidence.org_id))
        .outerjoin(confirmer, and_(confirmer.id == SkillEvidence.confirmed_by, confirmer.org_id == SkillEvidence.org_id))
        .where(SkillEvidence.org_id == org_id, SkillEvidence.participation_id.in_(pids))
        .order_by(Skill.name, SkillEvidence.id)
    ).all():
        evidence[e.participation_id].append(
            SkillEvidenceOut(
                id=e.id,
                skill=SkillRef(id=skill.id, name=skill.name),
                task=TaskBrief(id=task.id, title=task.title),
                source=e.source,
                confirmed_by=PersonRef(id=e.confirmed_by, name=confirmer_name) if e.confirmed_by else None,
            )
        )
    completed: dict[tuple[int, int], list[TaskBrief]] = {}
    for t in session.execute(
        select(Task.id, Task.title, Task.initiative_id, Task.assignee_id)
        .where(
            Task.org_id == org_id,
            Task.status == "completed",
            Task.initiative_id.in_(initiative_ids),
            Task.assignee_id.in_(user_ids),
        )
        .order_by(Task.due_date, Task.id)
    ).all():
        completed.setdefault((t.initiative_id, t.assignee_id), []).append(TaskBrief(id=t.id, title=t.title))

    records = []
    for p in parts:
        visible = can_view_text(viewer, p.user.id, managers.get(p.user.id))
        reflection = reflections.get(p.id)
        review = reviews.get(p.id)
        records.append(
            DevelopmentRecord(
                participation=p,
                text_visible=visible,
                reflection_submitted=reflection is not None,
                review_status="reviewed" if review is not None else "not reviewed",
                reflection=ReflectionOut(
                    learned=reflection.learned,
                    wants_to_develop=reflection.wants_to_develop,
                    created_at=reflection.created_at,
                )
                if reflection is not None and visible
                else None,
                review=ReviewOut(
                    reviewer=PersonRef(id=review[0].reviewer_id, name=review[1]),
                    comment=review[0].comment,
                    created_at=review[0].created_at,
                )
                if review is not None and visible
                else None,
                skills=evidence[p.id],
                completed_tasks=completed.get((p.initiative.id, p.user.id), []),
            )
        )
    return records


def records_for_user(session: Session, user: CurrentUser) -> list[DevelopmentRecord]:
    return get_records(
        session, user, Participation.user_id == user.id, Participation.status == "completed"
    )


def records_for_team(session: Session, user: CurrentUser) -> list[DevelopmentRecord]:
    """Completed participations of the caller's direct reports (users.manager_id)."""
    return get_records(
        session, user, User.manager_id == user.id, Participation.status == "completed"
    )


def _record_body(session: Session, user: CurrentUser, participation_id: int) -> dict:
    return get_records(session, user, Participation.id == participation_id)[0].model_dump(mode="json")


# ---------------------------------------------------------------- shared checks

def _lock_participation(session: Session, org_id: int, participation_id: int) -> Participation:
    participation = session.execute(
        select(Participation)
        .where(Participation.id == participation_id, Participation.org_id == org_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if participation is None:
        raise NotFound("Participation not found")
    return participation


def _clean(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise Unprocessable(f"{label} must not be empty")
    return cleaned


def _validate_claims(
    session: Session, org_id: int, participation: Participation, claims: list[SkillClaim]
) -> list[tuple[int, int]]:
    pairs = sorted({(c.skill_id, c.task_id) for c in claims})
    if not pairs:
        return []
    skill_ids = {s for s, _ in pairs}
    task_ids = {t for _, t in pairs}
    found_skills = session.execute(
        select(func.count()).select_from(Skill).where(Skill.org_id == org_id, Skill.id.in_(skill_ids))
    ).scalar_one()
    if found_skills != len(skill_ids):
        raise Unprocessable("Every skill must exist in this organization")
    found_tasks = session.execute(
        select(func.count())
        .select_from(Task)
        .where(
            Task.org_id == org_id,
            Task.id.in_(task_ids),
            Task.initiative_id == participation.initiative_id,
            Task.assignee_id == participation.user_id,
            Task.status == "completed",
        )
    ).scalar_one()
    if found_tasks != len(task_ids):
        raise Unprocessable(
            "Skill evidence must point to a completed task of this initiative assigned to the participant"
        )
    return pairs


# ---------------------------------------------------------------- reflection

def submit_reflection(
    session: Session, user: CurrentUser, idem: IdempotencyRequest, participation_id: int, payload: ReflectionIn
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        org_id = user.org_id
        participation = _lock_participation(session, org_id, participation_id)
        if participation.user_id != user.id:
            raise Forbidden("Only the participant can submit a reflection")
        learned = _clean(payload.learned, "What you learned")
        wants = _clean(payload.wants_to_develop, "What you want to develop")
        if participation.status != "completed":
            raise Conflict("A reflection requires a completed participation")
        pairs = _validate_claims(session, org_id, participation, payload.skills)

        reflection_id = session.execute(
            pg_insert(Reflection)
            .values(org_id=org_id, participation_id=participation.id, learned=learned, wants_to_develop=wants)
            .on_conflict_do_nothing(index_elements=["participation_id"])
            .returning(Reflection.id)
        ).scalar_one_or_none()
        if reflection_id is None:
            raise Conflict("A reflection has already been submitted for this participation")
        if pairs:
            session.execute(
                insert(SkillEvidence),
                [
                    {"org_id": org_id, "participation_id": participation.id, "skill_id": s,
                     "task_id": t, "source": "self_reported"}
                    for s, t in pairs
                ],
            )
        return 201, _record_body(session, user, participation.id)

    return idempotency.execute(session, user, idem, work)


# ---------------------------------------------------------------- review

def submit_review(
    session: Session, user: CurrentUser, idem: IdempotencyRequest, participation_id: int, payload: ReviewIn
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        org_id = user.org_id
        participation = _lock_participation(session, org_id, participation_id)
        manager_id = session.execute(
            select(User.manager_id).where(User.id == participation.user_id, User.org_id == org_id)
        ).scalar_one()
        if manager_id != user.id:
            raise Forbidden("Only the employee's manager can review this contribution")
        comment = _clean(payload.comment, "Comment")
        if participation.status != "completed":
            raise Conflict("A review requires a completed participation")
        pairs = _validate_claims(session, org_id, participation, payload.skills)
        confirm_ids = sorted(set(payload.confirm_evidence_ids))
        if confirm_ids:
            owned = session.execute(
                select(func.count())
                .select_from(SkillEvidence)
                .where(
                    SkillEvidence.org_id == org_id,
                    SkillEvidence.participation_id == participation.id,
                    SkillEvidence.id.in_(confirm_ids),
                )
            ).scalar_one()
            if owned != len(confirm_ids):
                raise Unprocessable("Evidence to confirm must belong to this participation")

        review_id = session.execute(
            pg_insert(Review)
            .values(org_id=org_id, participation_id=participation.id, reviewer_id=user.id, comment=comment)
            .on_conflict_do_nothing(index_elements=["participation_id"])
            .returning(Review.id)
        ).scalar_one_or_none()
        if review_id is None:
            raise Conflict("This contribution has already been reviewed")

        for evidence_id in confirm_ids:
            if _confirm(session, org_id, participation.id, user.id, SkillEvidence.id == evidence_id) is None:
                raise Conflict("Evidence is already manager-confirmed")
        for skill_id, task_id in pairs:
            match = (SkillEvidence.skill_id == skill_id, SkillEvidence.task_id == task_id)
            existing = session.execute(
                select(SkillEvidence.id, SkillEvidence.source).where(
                    SkillEvidence.org_id == org_id, SkillEvidence.participation_id == participation.id, *match
                )
            ).all()
            if not existing:
                session.execute(
                    insert(SkillEvidence).values(
                        org_id=org_id, participation_id=participation.id, skill_id=skill_id, task_id=task_id,
                        source="manager_confirmed", confirmed_by=user.id,
                    )
                )
            elif all(e.source == "self_reported" for e in existing):
                _confirm(session, org_id, participation.id, user.id, *match)
        return 201, _record_body(session, user, participation.id)

    return idempotency.execute(session, user, idem, work)


def _confirm(session: Session, org_id: int, participation_id: int, manager_id: int, *criteria: Any) -> int | None:
    """Conditional UPDATE self_reported -> manager_confirmed; None if no row matched."""
    return session.execute(
        update(SkillEvidence)
        .where(
            SkillEvidence.org_id == org_id,
            SkillEvidence.participation_id == participation_id,
            SkillEvidence.source == "self_reported",
            *criteria,
        )
        .values(source="manager_confirmed", confirmed_by=manager_id)
        .returning(SkillEvidence.id)
    ).first()
