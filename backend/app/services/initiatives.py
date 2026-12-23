"""Initiatives: list and detail (HR, owner, participants), create (HR) and
complete (owner).

- Create: HR only. Owner and sponsor must be users of the caller's
  organization and every department must exist there (422 otherwise).
  Phase 1: with template_version_id, the departments and the first tasks come
  from the template (rules in services/templates.py); department_map and
  start_date without a template, or neither a template nor department_ids,
  give 422.
- Complete: the owner, with a non-empty outcome_note (422). Conditional UPDATE
  active -> completed; no row means 409. Open tasks, handoffs and blockers do
  not prevent completion; afterwards writes on the initiative give 409, except
  marking participations completed.
"""

from datetime import date
from typing import Any

from sqlalchemy import and_, exists, func, insert, or_, select, update
from sqlalchemy.orm import Session, aliased

from app import idempotency
from app.auth import CurrentUser
from app.idempotency import IdempotencyRequest
from app.models import (
    Department,
    Dependency,
    Handoff,
    Initiative,
    InitiativeDepartment,
    Participation,
    Task,
    User,
)
from app.schemas.common import DepartmentRef, PersonRef
from app.schemas.initiatives import InitiativeCreate, InitiativeDetail, InitiativeSummary
from app.services import (
    blockers,
    common,
    dependencies,
    handoffs,
    health,
    interventions,
    participations,
    tasks,
    templates,
)
from app.services.errors import Conflict, Forbidden, Unprocessable


# ---------------------------------------------------------------- create

def create_initiative(
    session: Session, user: CurrentUser, idem: IdempotencyRequest, payload: InitiativeCreate
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        org_id = user.org_id
        if user.role != "hr":
            raise Forbidden("Only HR can create initiatives")

        text = {}
        for field in ("title", "objective", "success_measure"):
            value = getattr(payload, field).strip()
            if not value:
                raise Unprocessable(f"{field.replace('_', ' ').capitalize()} must not be empty")
            text[field] = value
        if not common.user_exists(session, org_id, payload.owner_id):
            raise Unprocessable("The owner is not a user in this organization")
        if payload.sponsor_id is not None and not common.user_exists(session, org_id, payload.sponsor_id):
            raise Unprocessable("The sponsor is not a user in this organization")

        plan = None
        if payload.template_version_id is None:
            if payload.department_map is not None or payload.start_date is not None:
                raise Unprocessable("department_map and start_date are only allowed with template_version_id")
            if payload.department_ids is None:
                raise Unprocessable("department_ids is required unless the initiative is created from a template")
            department_ids = sorted(set(payload.department_ids))
            found = session.execute(
                select(func.count())
                .select_from(Department)
                .where(Department.org_id == org_id, Department.id.in_(department_ids))
            ).scalar_one()
            if found != len(department_ids):
                raise Unprocessable("Every department must exist in this organization")
        else:
            plan = templates.plan_from_template(session, org_id, payload, date.today())
            department_ids = plan.department_ids

        initiative_id = session.execute(
            insert(Initiative)
            .values(
                org_id=org_id,
                owner_id=payload.owner_id,
                sponsor_id=payload.sponsor_id,
                status="active",
                due_date=payload.due_date,
                template_version_id=plan.version_id if plan else None,
                **text,
            )
            .returning(Initiative.id)
        ).scalar_one()
        session.execute(
            insert(InitiativeDepartment),
            [
                {"org_id": org_id, "initiative_id": initiative_id, "department_id": d}
                for d in department_ids
            ],
        )
        if plan is not None:
            templates.create_tasks(session, org_id, initiative_id, plan)
        return 201, get_initiative_detail(session, user, initiative_id).model_dump(mode="json")

    return idempotency.execute(session, user, idem, work)


# ---------------------------------------------------------------- complete

def complete_initiative(
    session: Session, user: CurrentUser, idem: IdempotencyRequest, initiative_id: int, outcome_note: str
) -> tuple[int, Any]:
    def work() -> tuple[int, Any]:
        org_id = user.org_id
        initiative = common.get_initiative(session, org_id, initiative_id)
        common.ensure_owner(user, initiative, "Only the initiative owner can complete it")
        note = outcome_note.strip()
        if not note:
            raise Unprocessable("An outcome note is required to complete the initiative")

        changed = session.execute(
            update(Initiative)
            .where(Initiative.id == initiative_id, Initiative.org_id == org_id, Initiative.status == "active")
            .values(status="completed", completed_at=func.now(), outcome_note=note)
            .returning(Initiative.id)
        ).scalar_one_or_none()
        if changed is None:
            raise Conflict("The initiative is already completed")
        return 200, get_initiative_detail(session, user, initiative_id).model_dump(mode="json")

    return idempotency.execute(session, user, idem, work)


# ---------------------------------------------------------------- read models


def list_initiatives(session: Session, user: CurrentUser) -> list[InitiativeSummary]:
    criteria = [Initiative.org_id == user.org_id]
    if user.role != "hr":
        participates = exists().where(
            Participation.org_id == Initiative.org_id,
            Participation.initiative_id == Initiative.id,
            Participation.user_id == user.id,
            Participation.status.in_(common.READ_PARTICIPATION_STATUSES),
        )
        criteria.append(or_(Initiative.owner_id == user.id, participates))
    rows = session.execute(
        select(Initiative, User)
        .join(User, and_(User.id == Initiative.owner_id, User.org_id == Initiative.org_id))
        .where(*criteria)
        .order_by(Initiative.due_date, Initiative.id)
    ).all()
    return [
        InitiativeSummary(
            id=i.id,
            title=i.title,
            status=i.status,
            due_date=i.due_date,
            owner=PersonRef(id=o.id, name=o.name),
        )
        for i, o in rows
    ]


def get_initiative_detail(
    session: Session, user: CurrentUser, initiative_id: int, today: date | None = None
) -> InitiativeDetail:
    org_id = user.org_id
    initiative = common.get_initiative(session, org_id, initiative_id)
    if not common.can_read_initiative(session, user, initiative):
        raise Forbidden("You cannot view this initiative")

    owner = aliased(User)
    sponsor = aliased(User)
    _, owner_row, sponsor_row = session.execute(
        select(Initiative.id, owner, sponsor)
        .join(owner, and_(owner.id == Initiative.owner_id, owner.org_id == Initiative.org_id))
        .outerjoin(sponsor, and_(sponsor.id == Initiative.sponsor_id, sponsor.org_id == Initiative.org_id))
        .where(Initiative.id == initiative.id, Initiative.org_id == org_id)
    ).one()

    departments = [
        DepartmentRef(id=d.id, name=d.name)
        for d in session.execute(
            select(Department)
            .join(
                InitiativeDepartment,
                and_(
                    InitiativeDepartment.department_id == Department.id,
                    InitiativeDepartment.org_id == Department.org_id,
                ),
            )
            .where(InitiativeDepartment.org_id == org_id, InitiativeDepartment.initiative_id == initiative.id)
            .order_by(Department.name)
        ).scalars()
    ]

    # HR and the owner also see nominated and declined participations (with the
    # decline reason) so they can follow up and reopen; others see participants.
    participant_criteria = [Participation.initiative_id == initiative.id]
    if not (user.role == "hr" or initiative.owner_id == user.id):
        participant_criteria.append(Participation.status.in_(common.READ_PARTICIPATION_STATUSES))
    participants = participations.get_participations(session, org_id, *participant_criteria)

    task_list = tasks.get_tasks(session, org_id, Task.initiative_id == initiative.id)
    predecessor = aliased(Task)
    handoff_list = handoffs.get_handoffs(
        session,
        org_id,
        Handoff.dependency_id.in_(
            select(Dependency.id)
            .join(predecessor, and_(predecessor.id == Dependency.predecessor_task_id, predecessor.org_id == Dependency.org_id))
            .where(Dependency.org_id == org_id, predecessor.initiative_id == initiative.id)
        ),
    )
    blocker_list = blockers.get_blockers(session, org_id, Task.initiative_id == initiative.id)
    dependency_links = dependencies.get_dependency_links(session, org_id, initiative.id)

    return InitiativeDetail(
        id=initiative.id,
        title=initiative.title,
        objective=initiative.objective,
        success_measure=initiative.success_measure,
        status=initiative.status,
        due_date=initiative.due_date,
        completed_at=initiative.completed_at,
        outcome_note=initiative.outcome_note,
        owner=PersonRef(id=owner_row.id, name=owner_row.name),
        sponsor=PersonRef(id=sponsor_row.id, name=sponsor_row.name) if sponsor_row else None,
        departments=departments,
        participants=participants,
        tasks=task_list,
        dependencies=dependency_links,
        handoffs=handoff_list,
        blockers=blocker_list,
        health=health.compute_health(task_list, handoff_list, blocker_list, today or date.today()),
        template=templates.template_ref(session, org_id, initiative.template_version_id),
        planned_links=templates.planned_links(session, org_id, initiative, task_list, dependency_links),
        interventions=interventions.for_initiative(session, user, initiative, today),
    )
