"""Phase 1: initiative templates and planned links.

Templates are seed-only and immutable (a trigger rejects UPDATE and DELETE).

- GET /templates: HR only (403 otherwise).
- Create from a template (POST /initiatives with template_version_id, HR only;
  called by services/initiatives.py inside its transaction):
  - 404 when the version is not in the caller's organization; a missing and a
    foreign version give the identical response.
  - 422 when: department_ids is also sent; department_map is missing; the map
    names a role the version does not have; a role is unmapped; two roles map
    to the same department; a mapped department is not in the organization;
    start_date is before today; due_date is before start_date plus the largest
    step offset (the message names the earliest allowed date).
  - start_date defaults to today and is not stored. Each step becomes an
    unassigned not_started task: department from the map, title copied,
    due_date = start_date + due_offset_days, template_task_id set.
- Planned links (GET /initiatives/{id}): computed from records, never stored.
  status is the first that applies:
    1. created          a dependency between the two tasks exists
    2. not_possible     V1 would refuse with 409; reason, first that applies:
                        initiative_completed, predecessor_completed,
                        successor_started, would_cycle
    3. needs_assignees  either task has no assignee
    4. ready
  The status is advice: POST /dependencies still enforces every rule.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import and_, func, insert, select
from sqlalchemy.orm import Session, aliased

from app.auth import CurrentUser
from app.models import (
    Department,
    Initiative,
    InitiativeTemplate,
    Task,
    TemplateDependency,
    TemplateTask,
    TemplateVersion,
)
from app.schemas.dependencies import DependencyLink
from app.schemas.tasks import TaskOut
from app.schemas.templates import (
    InitiativeTemplateRef,
    NotPossibleReason,
    PlannedLink,
    PlannedLinkStatus,
    TemplateLinkOut,
    TemplateOut,
    TemplateStepOut,
    TemplateVersionOut,
)
from app.services.errors import Forbidden, NotFound, Unprocessable

VERSION_NOT_FOUND = "Template version not found"


# ---------------------------------------------------------------- read: GET /templates

def list_templates(session: Session, user: CurrentUser) -> list[TemplateOut]:
    if user.role != "hr":
        raise Forbidden("Only HR can view templates")
    org_id = user.org_id
    templates = session.execute(
        select(InitiativeTemplate)
        .where(InitiativeTemplate.org_id == org_id)
        .order_by(InitiativeTemplate.name, InitiativeTemplate.id)
    ).scalars().all()
    versions = session.execute(
        select(TemplateVersion)
        .where(TemplateVersion.org_id == org_id)
        .order_by(TemplateVersion.version, TemplateVersion.id)
    ).scalars().all()
    steps = session.execute(
        select(TemplateTask)
        .where(TemplateTask.org_id == org_id)
        .order_by(TemplateTask.position, TemplateTask.id)
    ).scalars().all()
    links = session.execute(
        select(TemplateDependency).where(TemplateDependency.org_id == org_id)
    ).scalars().all()

    position = {s.id: s.position for s in steps}
    steps_by_version: dict[int, list[TemplateTask]] = {}
    for s in steps:
        steps_by_version.setdefault(s.version_id, []).append(s)
    links_by_version: dict[int, list[TemplateDependency]] = {}
    for link in sorted(
        links, key=lambda d: (position[d.predecessor_template_task_id], position[d.successor_template_task_id])
    ):
        links_by_version.setdefault(link.version_id, []).append(link)
    versions_by_template: dict[int, list[TemplateVersionOut]] = {}
    for v in versions:
        v_steps = steps_by_version.get(v.id, [])
        versions_by_template.setdefault(v.template_id, []).append(
            TemplateVersionOut(
                id=v.id,
                version=v.version,
                roles=list(dict.fromkeys(s.department_role for s in v_steps)),
                steps=[
                    TemplateStepOut(
                        id=s.id,
                        position=s.position,
                        department_role=s.department_role,
                        title=s.title,
                        due_offset_days=s.due_offset_days,
                    )
                    for s in v_steps
                ],
                links=[
                    TemplateLinkOut(
                        id=d.id,
                        predecessor_template_task_id=d.predecessor_template_task_id,
                        successor_template_task_id=d.successor_template_task_id,
                        criteria=d.criteria,
                    )
                    for d in links_by_version.get(v.id, [])
                ],
            )
        )
    return [
        TemplateOut(id=t.id, name=t.name, description=t.description, versions=versions_by_template.get(t.id, []))
        for t in templates
    ]


# ---------------------------------------------------------------- create from a template

@dataclass(frozen=True)
class TemplatePlan:
    """A validated create-from-template request, ready to insert."""

    version_id: int
    department_ids: list[int]  # the mapped departments, distinct and sorted
    tasks: list[dict[str, Any]]  # Task values without org_id and initiative_id


def plan_from_template(session: Session, org_id: int, payload: Any, today: date) -> TemplatePlan:
    """Validate the template fields of an InitiativeCreate payload (404 / 422)."""
    version = session.execute(
        select(TemplateVersion).where(
            TemplateVersion.org_id == org_id, TemplateVersion.id == payload.template_version_id
        )
    ).scalar_one_or_none()
    if version is None:
        raise NotFound(VERSION_NOT_FOUND)
    if payload.department_ids is not None:
        raise Unprocessable(
            "Leave out department_ids when creating from a template: the departments come from department_map"
        )
    if payload.department_map is None:
        raise Unprocessable("department_map is required when creating from a template")

    steps = session.execute(
        select(TemplateTask)
        .where(TemplateTask.org_id == org_id, TemplateTask.version_id == version.id)
        .order_by(TemplateTask.position)
    ).scalars().all()
    roles = list(dict.fromkeys(s.department_role for s in steps))
    mapping: dict[str, int] = payload.department_map

    unknown = sorted(set(mapping) - set(roles))
    if unknown:
        raise Unprocessable(f"This template version has no role named: {', '.join(unknown)}")
    unmapped = [r for r in roles if r not in mapping]
    if unmapped:
        raise Unprocessable(f"Every template role needs a department. Unmapped: {', '.join(unmapped)}")
    department_ids = sorted(set(mapping.values()))
    if len(department_ids) != len(mapping):
        raise Unprocessable("Each template role must map to a different department")
    found = session.execute(
        select(func.count())
        .select_from(Department)
        .where(Department.org_id == org_id, Department.id.in_(department_ids))
    ).scalar_one()
    if found != len(department_ids):
        raise Unprocessable("Every mapped department must exist in this organization")

    start = payload.start_date or today
    if start < today:
        raise Unprocessable("start_date must not be in the past")
    earliest_due = start + timedelta(days=max((s.due_offset_days for s in steps), default=0))
    if payload.due_date < earliest_due:
        raise Unprocessable(
            f"The due date must be on or after {earliest_due.isoformat()}, the due date of the template's last step"
        )

    return TemplatePlan(
        version_id=version.id,
        department_ids=department_ids,
        tasks=[
            {
                "department_id": mapping[s.department_role],
                "title": s.title,
                "due_date": start + timedelta(days=s.due_offset_days),
                "template_task_id": s.id,
            }
            for s in steps
        ],
    )


def create_tasks(session: Session, org_id: int, initiative_id: int, plan: TemplatePlan) -> None:
    """One unassigned, not_started task per template step."""
    if plan.tasks:
        session.execute(
            insert(Task),
            [
                {"org_id": org_id, "initiative_id": initiative_id, "assignee_id": None, "status": "not_started", **t}
                for t in plan.tasks
            ],
        )


# ---------------------------------------------------------------- initiative detail

def template_ref(session: Session, org_id: int, version_id: int | None) -> InitiativeTemplateRef | None:
    if version_id is None:
        return None
    row = session.execute(
        select(InitiativeTemplate.name, TemplateVersion.version)
        .join(
            InitiativeTemplate,
            and_(
                InitiativeTemplate.id == TemplateVersion.template_id,
                InitiativeTemplate.org_id == TemplateVersion.org_id,
            ),
        )
        .where(TemplateVersion.org_id == org_id, TemplateVersion.id == version_id)
    ).one()
    return InitiativeTemplateRef(name=row.name, version=row.version)


def planned_links(
    session: Session,
    org_id: int,
    initiative: Initiative,
    task_list: list[TaskOut],
    dependency_links: list[DependencyLink],
) -> list[PlannedLink]:
    if initiative.template_version_id is None:
        return []
    pred = aliased(TemplateTask)
    succ = aliased(TemplateTask)
    template_links = session.execute(
        select(
            TemplateDependency.predecessor_template_task_id,
            TemplateDependency.successor_template_task_id,
            TemplateDependency.criteria,
        )
        .join(pred, and_(pred.id == TemplateDependency.predecessor_template_task_id, pred.org_id == TemplateDependency.org_id))
        .join(succ, and_(succ.id == TemplateDependency.successor_template_task_id, succ.org_id == TemplateDependency.org_id))
        .where(TemplateDependency.org_id == org_id, TemplateDependency.version_id == initiative.template_version_id)
        .order_by(pred.position, succ.position)
    ).all()
    step_rows = session.execute(
        select(Task.template_task_id, Task.id)
        .where(Task.org_id == org_id, Task.initiative_id == initiative.id, Task.template_task_id.is_not(None))
        .order_by(Task.id)
    ).all()
    tasks_by_id = {t.id: t for t in task_list}
    task_for_step: dict[int, TaskOut] = {}
    for step_id, task_id in step_rows:
        if step_id not in task_for_step and task_id in tasks_by_id:
            task_for_step[step_id] = tasks_by_id[task_id]
    return compute_planned_links(
        [(r.predecessor_template_task_id, r.successor_template_task_id, r.criteria) for r in template_links],
        task_for_step,
        [(d.predecessor_task_id, d.successor_task_id) for d in dependency_links],
        initiative.status,
    )


def compute_planned_links(
    template_links: list[tuple[int, int, str]],
    task_for_step: dict[int, TaskOut],
    dependency_pairs: list[tuple[int, int]],
    initiative_status: str,
) -> list[PlannedLink]:
    """Pure: template links (step ids, criteria) -> planned links for one initiative.
    dependency_pairs are the initiative's existing (predecessor, successor) task ids."""
    existing = set(dependency_pairs)
    successors: dict[int, set[int]] = {}
    for p, s in dependency_pairs:
        successors.setdefault(p, set()).add(s)

    result = []
    for pred_step, succ_step, criteria in template_links:
        pred, succ = task_for_step.get(pred_step), task_for_step.get(succ_step)
        if pred is None or succ is None:  # not expected: every step became a task
            continue
        status, reason = _status(pred, succ, existing, successors, initiative_status)
        result.append(
            PlannedLink(
                predecessor_task_id=pred.id,
                successor_task_id=succ.id,
                criteria=criteria,
                due_date=pred.due_date,
                status=status,
                reason=reason,
            )
        )
    return result


def _status(
    pred: TaskOut,
    succ: TaskOut,
    existing: set[tuple[int, int]],
    successors: dict[int, set[int]],
    initiative_status: str,
) -> tuple[PlannedLinkStatus, NotPossibleReason | None]:
    if (pred.id, succ.id) in existing:
        return "created", None
    if initiative_status != "active":
        return "not_possible", "initiative_completed"
    if pred.status == "completed":
        return "not_possible", "predecessor_completed"
    if succ.status != "not_started":
        return "not_possible", "successor_started"
    if _reaches(successors, succ.id, pred.id):
        return "not_possible", "would_cycle"
    if pred.assignee is None or succ.assignee is None:
        return "needs_assignees", None
    return "ready", None


def _reaches(successors: dict[int, set[int]], start: int, target: int) -> bool:
    """True if target is reachable from start through existing dependencies."""
    seen = {start}
    stack = [start]
    while stack:
        for nxt in successors.get(stack.pop(), ()):
            if nxt == target:
                return True
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return False
