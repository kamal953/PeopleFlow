"""Scenario organization (Sample data): three initiative templates and five
initiatives built from them, with planted problems of known cause.

    cd backend && python -m app.seed     # always adds Organization C (Phase 1, D9)

Adds "Organization C" next to the V1 demo data; it never resets anything itself
(`seed()` does that first). V1's own seed and tests are unaffected.

Templates (version 1; departments are named exactly like the template roles):
    warehouse    Warehouse onboarding and go-live           5 steps, 4 links
    integration  Marketplace or courier integration rollout 4 steps, 3 links
    fulfilment   Fulfilment improvement                     3 steps, 2 links

Planted problems, each with a known cause (tests assert the findings match):

    S1 Warehouse go-live: Client Alpha   (warehouse)    link 2->3, Implementation ->
                                         Integration, returned twice with unchanged
                                         criteria                         -> stalled
    S2 Marketplace integration rollout   (integration)  link 2->3 overdue and its
                                         successor task overdue           -> stalled
    S3 Courier integration rollout       (integration)  open blocker on step 3,
                                         resolver: Integration            -> at risk
    S4 Warehouse go-live: Client Beta    (warehouse)    open blocker on step 5,
                                         resolver: Integration            -> at risk
    S5 Improve dispatch SLA reporting    (fulfilment)   no delay; one blocker resolved
                                         in 5 hours                       -> on track

Phase 2 interventions (claude.md B5, P2-D13), written through
services/interventions.py: an HR note on S1's twice-returned handoff (1 day
ago) and an escalation of S3's blocker by the Warehouse Operations manager
(2 days ago, recorded for the Integration manager). Interventions change no
finding.

S3 and S4 wait on the same department (Integration). Committed hours come only
from participation rows: one accepted participation per department per
initiative, each for a person with an assigned task there. The Integration
employee works in all five initiatives at 6 hours a week (30 hours): a recorded
fact, not an "overload" verdict. All dates are relative to the seed date and
are set directly to plant the problems.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.auth import CurrentUser, hash_password
from app.models import (
    Blocker,
    Department,
    Dependency,
    Handoff,
    HandoffEvent,
    Initiative,
    InitiativeDepartment,
    InitiativeTemplate,
    Organization,
    Participation,
    Skill,
    Task,
    TemplateDependency,
    TemplateTask,
    TemplateVersion,
    User,
)
from app.schemas.interventions import InterventionCreate
from app.services import interventions

ORG_C_DOMAIN = "org-c.example"
ORG_C_SKILLS = ["Stakeholder communication", "Cross-team coordination", "API integration", "Training delivery"]

AM, IMP, INT, WHO, TRN = (
    "Account Management", "Implementation", "Integration", "Warehouse Operations", "Training"
)

# (department, slug, manager, employee, employee role title)
# frontend/src/demo.ts lists these people on the login page: keep the two in step.
ORG_C_DEPARTMENTS = [
    (AM, "accountmgmt", "Nadia Rahman", "Arjun Mehta", "Account coordinator"),
    (IMP, "implementation", "Kofi Mensah", "Ishita Rao", "Implementation consultant"),
    (INT, "integration", "Lena Fischer", "Vikram Nair", "Integration engineer"),
    (WHO, "warehouseops", "Tomas Silva", "Meera Joshi", "Operations validator"),
    (TRN, "training", "Hana Sato", "Rohan Das", "Training lead"),
]
HOURS_PER_WEEK = {INT: 6}  # everyone else: 3


# ---------------------------------------------------------------- templates

@dataclass(frozen=True)
class StepSpec:
    role: str
    title: str
    offset: int  # days after the initiative's start date


@dataclass(frozen=True)
class TemplateSpec:
    key: str
    name: str
    description: str
    steps: list[StepSpec]  # positions 1..n, in order
    links: list[tuple[int, int, str]]  # (from position, to position, criteria)


TEMPLATES = [
    TemplateSpec(
        key="warehouse",
        name="Warehouse onboarding and go-live",
        description="Take a new warehouse client from signed scope to live operations.",
        steps=[
            StepSpec(AM, "Hand over signed warehouse scope", 3),
            StepSpec(IMP, "Configure warehouse in the platform", 14),
            StepSpec(INT, "Connect shipping and ERP integrations", 24),
            StepSpec(WHO, "Validate pick, pack and dispatch flow", 30),
            StepSpec(TRN, "Prepare go-live training", 35),
        ],
        links=[
            (1, 2, "Scope lists sites, sales channels and the go-live date."),
            # Leaves out API credentials and a test environment: the planted cause
            # of Client Alpha's two returns, and a natural reason for a version 2.
            (2, 3, "Platform configuration is complete and documented."),
            (3, 4, "Integrations pass an end-to-end test order."),
            (2, 5, "Configuration is documented for trainers."),
        ],
    ),
    TemplateSpec(
        key="integration",
        name="Marketplace or courier integration rollout",
        description="Connect a new sales channel or courier and make the warehouse ready to ship its orders.",
        steps=[
            StepSpec(IMP, "Collect channel requirements", 5),
            StepSpec(INT, "Build order and label sync", 15),
            StepSpec(WHO, "Test on live orders", 20),
            StepSpec(TRN, "Train warehouse staff on the new channel", 26),
        ],
        links=[
            (1, 2, "Requirements cover order flow, labels, pickup windows and cut-off times."),
            (2, 3, "Sync passes the agreed test cases in the test environment."),
            (3, 4, "Live-order test results are signed off."),
        ],
    ),
    TemplateSpec(
        key="fulfilment",
        name="Fulfilment improvement",
        description="Define, measure and roll out an improvement to fulfilment operations.",
        steps=[
            StepSpec(WHO, "Define the improvement measures", 5),
            StepSpec(INT, "Expose the data feed", 15),
            StepSpec(TRN, "Publish the operating guide", 25),
        ],
        links=[
            (1, 2, "Measures are defined with formulas and data sources."),
            (2, 3, "Data feed is live and documented."),
        ],
    ),
]


# ---------------------------------------------------------------- scenarios

@dataclass(frozen=True)
class TaskState:
    status: str
    due: int  # days from the seed date
    done_ago: int | None = None  # completed this many days ago


@dataclass(frozen=True)
class LinkState:
    status: str
    due: int  # days from the seed date
    # (action, days ago, reason)
    events: list[tuple[str, int, str | None]] = field(default_factory=list)


@dataclass(frozen=True)
class BlockerSpec:
    step: int
    resolver: str
    description: str
    created_ago_days: int
    resolved_after_hours: int | None = None
    resolution_note: str | None = None


@dataclass(frozen=True)
class InitiativeSpec:
    key: str
    template: str
    title: str
    objective: str
    success_measure: str
    owner_dept: str
    due: int
    tasks: dict[int, TaskState]  # every template step, by position
    links: dict[tuple[int, int], LinkState]  # the template links already created
    blockers: list[BlockerSpec] = field(default_factory=list)


SCENARIOS = [
    InitiativeSpec(
        key="s1",
        template="warehouse",
        title="Warehouse go-live: Client Alpha",
        objective="Take a new warehouse client from signed scope to live operations.",
        success_measure="Warehouse processes its first live orders within 6 weeks of signature.",
        owner_dept=IMP,
        due=21,
        tasks={
            1: TaskState("completed", -20, 21),
            2: TaskState("in_progress", 3),
            3: TaskState("not_started", 10),
            4: TaskState("not_started", 16),
            5: TaskState("not_started", 18),
        },
        links={
            (1, 2): LinkState("accepted", -18, [("submit", 22, None), ("accept", 21, None)]),
            # Planted: returned twice, criteria never changed -> stalled.
            (2, 3): LinkState("returned", 1, [
                ("submit", 6, None),
                ("return", 5, "Criteria do not list API credentials or a test environment."),
                ("submit", 3, None),
                ("return", 2, "Still no API credentials; criteria are unchanged."),
            ]),
            (3, 4): LinkState("draft", 10),
            (2, 5): LinkState("draft", 3),
        },
    ),
    InitiativeSpec(
        key="s2",
        template="integration",
        title="Marketplace integration rollout",
        objective="Connect a new marketplace channel and make the warehouse ready to ship its orders.",
        success_measure="First marketplace orders ship from the warehouse without manual re-entry.",
        owner_dept=INT,
        due=25,
        tasks={
            1: TaskState("completed", -10, 11),
            2: TaskState("in_progress", 2),
            3: TaskState("not_started", -2),
            4: TaskState("not_started", 12),
        },
        links={
            (1, 2): LinkState("accepted", -9, [("submit", 12, None), ("accept", 11, None)]),
            # Planted: overdue handoff whose successor task is also overdue -> stalled.
            (2, 3): LinkState("submitted", -5, [("submit", 8, None)]),
            (3, 4): LinkState("draft", 10),
        },
    ),
    InitiativeSpec(
        key="s3",
        template="integration",
        title="Courier integration rollout",
        objective="Add a new courier so warehouses can print labels and book pickups.",
        success_measure="Pilot warehouse books courier pickups from the platform.",
        owner_dept=AM,
        due=20,
        tasks={
            1: TaskState("completed", -9, 10),
            2: TaskState("completed", -3, 4),
            3: TaskState("blocked", 6),
            4: TaskState("not_started", 14),
        },
        links={
            (1, 2): LinkState("accepted", -8, [("submit", 11, None), ("accept", 10, None)]),
            (2, 3): LinkState("accepted", -3, [("submit", 5, None), ("accept", 4, None)]),
            (3, 4): LinkState("draft", 6),
        },
        # Planted: open blocker waiting on Integration.
        blockers=[BlockerSpec(3, INT, "Courier sandbox credentials have not been issued.", 4)],
    ),
    InitiativeSpec(
        key="s4",
        template="warehouse",
        title="Warehouse go-live: Client Beta",
        objective="Take a second warehouse client from signed scope to live operations.",
        success_measure="Warehouse processes its first live orders within 6 weeks of signature.",
        owner_dept=IMP,
        due=28,
        tasks={
            1: TaskState("completed", -12, 13),
            2: TaskState("completed", -6, 7),
            3: TaskState("in_progress", 9),
            4: TaskState("not_started", 15),
            5: TaskState("blocked", 8),
        },
        links={
            (1, 2): LinkState("accepted", -11, [("submit", 14, None), ("accept", 13, None)]),
            (2, 3): LinkState("accepted", -6, [("submit", 8, None), ("accept", 7, None)]),
            (2, 5): LinkState("accepted", -6, [("submit", 8, None), ("accept", 7, None)]),
            (3, 4): LinkState("draft", 9),
        },
        # Planted: a second open blocker waiting on the same department.
        blockers=[BlockerSpec(5, INT, "Label printer integration is not available in the test site.", 3)],
    ),
    InitiativeSpec(
        key="s5",
        template="fulfilment",
        title="Improve dispatch SLA reporting",
        objective="Give operations a clear daily view of dispatch against the agreed service level.",
        success_measure="Daily SLA report is published to every warehouse manager.",
        owner_dept=WHO,
        due=30,
        tasks={
            1: TaskState("completed", -7, 8),
            2: TaskState("in_progress", 9),
            3: TaskState("not_started", 20),
        },
        links={
            (1, 2): LinkState("accepted", -6, [("submit", 9, None), ("accept", 8, None)]),
            (2, 3): LinkState("draft", 9),
        },
        # Planted: no delay. One blocker was resolved in 5 hours.
        blockers=[BlockerSpec(2, WHO, "Need the agreed SLA cut-off time.", 3, 5,
                              "Cut-off confirmed at 18:00 local time.")],
    ),
]


def _check_specs(scenarios: list[InitiativeSpec]) -> None:
    """Fail fast on a mistyped spec: every step has a state, every link is a template link."""
    by_key = {t.key: t for t in TEMPLATES}
    for spec in scenarios:
        template = by_key[spec.template]
        positions = set(range(1, len(template.steps) + 1))
        assert set(spec.tasks) == positions, f"{spec.key}: tasks must cover steps {sorted(positions)}"
        template_links = {(a, b) for a, b, _ in template.links}
        assert set(spec.links) <= template_links, f"{spec.key}: unknown template link"
        steps_with_blocker = [b.step for b in spec.blockers]
        assert len(steps_with_blocker) == len(set(steps_with_blocker)), f"{spec.key}: one blocker per step"


# ---------------------------------------------------------------- building an organization

@dataclass(frozen=True)
class OrgSpec:
    """One scenario organization. Record keys end in `_{suffix}` (Organization C: "c")."""

    name: str
    domain: str
    suffix: str
    hr_name: str
    departments: list[tuple[str, str, str, str, str]]  # (department, slug, manager, employee, role title)
    skills: list[str]
    scenarios: list[InitiativeSpec]
    hours_per_week: dict[str, int]  # by department; everyone else 3


@dataclass
class BuildContext:
    """Handed to an organization's intervention callback, after every record exists
    and before any blocker is marked resolved (a note needs an open blocker)."""

    session: Session
    org_id: int
    suffix: str
    ids: dict[str, int]
    dept: dict[str, Department]
    now: datetime

    def actor(self, user_key: str, role: str, department: str | None) -> CurrentUser:
        user = self.session.get(User, self.ids[user_key])
        return CurrentUser(id=user.id, org_id=self.org_id, role=role, name=user.name,
                           department_id=self.dept[department].id if department else None)


def build_scenario_org(
    session: Session,
    spec: OrgSpec,
    password_hash: str,
    seed_interventions: Callable[[BuildContext], None],
) -> dict[str, int]:
    """Insert one scenario organization: people, templates (version 1),
    initiatives with their planted states, then the seeded interventions through
    services/interventions.py, then blocker resolutions. Does not commit."""
    _check_specs(spec.scenarios)
    today = date.today()
    now = datetime.now(timezone.utc)
    sfx = spec.suffix
    ids: dict[str, int] = {}

    def add(obj):
        session.add(obj)
        session.flush()
        return obj

    org = add(Organization(name=spec.name))
    ids[f"org_{sfx}"] = org.id
    hr = add(User(org_id=org.id, name=spec.hr_name, email=f"hr@{spec.domain}",
                  password_hash=password_hash, role="hr"))
    ids[f"hr_{sfx}"] = hr.id

    dept: dict[str, Department] = {}
    manager: dict[str, User] = {}
    employee: dict[str, User] = {}
    for name, slug, manager_name, employee_name, _ in spec.departments:
        dept[name] = add(Department(org_id=org.id, name=name))
        manager[name] = add(User(org_id=org.id, name=manager_name, email=f"{slug}.manager@{spec.domain}",
                                 password_hash=password_hash, role="manager", department_id=dept[name].id))
        employee[name] = add(User(org_id=org.id, name=employee_name, email=f"{slug}.employee@{spec.domain}",
                                  password_hash=password_hash, role="employee",
                                  department_id=dept[name].id, manager_id=manager[name].id))
        ids[f"dept_{slug}_{sfx}"] = dept[name].id
        ids[f"{slug}_manager_{sfx}"] = manager[name].id
        ids[f"{slug}_employee_{sfx}"] = employee[name].id
    role_title = {name: title for name, _, _, _, title in spec.departments}

    for skill in spec.skills:
        add(Skill(org_id=org.id, name=skill))

    # Templates, version 1 (immutable once inserted).
    version_of: dict[str, TemplateVersion] = {}
    step_of: dict[tuple[str, int], TemplateTask] = {}
    criteria_of: dict[tuple[str, int, int], str] = {}
    for t in TEMPLATES:
        template = add(InitiativeTemplate(org_id=org.id, name=t.name, description=t.description))
        version = add(TemplateVersion(org_id=org.id, template_id=template.id, version=1))
        ids[f"template_{t.key}_{sfx}"] = template.id
        ids[f"version_{t.key}_{sfx}"] = version.id
        version_of[t.key] = version
        for position, s in enumerate(t.steps, start=1):
            step = add(TemplateTask(org_id=org.id, version_id=version.id, position=position,
                                    department_role=s.role, title=s.title, due_offset_days=s.offset))
            step_of[(t.key, position)] = step
            ids[f"template_task_{t.key}_{position}_{sfx}"] = step.id
        for a, b, criteria in t.links:
            add(TemplateDependency(org_id=org.id, version_id=version.id,
                                   predecessor_template_task_id=step_of[(t.key, a)].id,
                                   successor_template_task_id=step_of[(t.key, b)].id, criteria=criteria))
            criteria_of[(t.key, a, b)] = criteria
    steps_of = {t.key: t.steps for t in TEMPLATES}

    resolutions: list[tuple[Blocker, datetime, str | None]] = []
    for scenario in spec.scenarios:
        initiative = add(Initiative(
            org_id=org.id, title=scenario.title, objective=scenario.objective,
            success_measure=scenario.success_measure, owner_id=manager[scenario.owner_dept].id,
            sponsor_id=hr.id, status="active", due_date=today + timedelta(days=scenario.due),
            template_version_id=version_of[scenario.template].id))
        ids[f"initiative_{scenario.key}_{sfx}"] = initiative.id

        # The department map is the identity: each role maps to the department of that name.
        roles = list(dict.fromkeys(s.role for s in steps_of[scenario.template]))
        for role in roles:
            add(InitiativeDepartment(org_id=org.id, initiative_id=initiative.id, department_id=dept[role].id))
            add(Participation(org_id=org.id, initiative_id=initiative.id, user_id=employee[role].id,
                              role_title=role_title[role], hours_per_week=spec.hours_per_week.get(role, 3),
                              status="accepted"))

        tasks: dict[int, Task] = {}
        for position, s in enumerate(steps_of[scenario.template], start=1):
            state = scenario.tasks[position]
            tasks[position] = add(Task(
                org_id=org.id, initiative_id=initiative.id, department_id=dept[s.role].id,
                assignee_id=employee[s.role].id, title=s.title, status=state.status,
                due_date=today + timedelta(days=state.due),
                completed_at=now - timedelta(days=state.done_ago) if state.done_ago is not None else None,
                template_task_id=step_of[(scenario.template, position)].id))
            ids[f"task_{scenario.key}_{position}_{sfx}"] = tasks[position].id

        for (a, b), link in scenario.links.items():
            giver_task, receiver_task = tasks[a], tasks[b]
            dependency = add(Dependency(org_id=org.id, predecessor_task_id=giver_task.id,
                                        successor_task_id=receiver_task.id))
            handoff = add(Handoff(
                org_id=org.id, dependency_id=dependency.id, giver_id=giver_task.assignee_id,
                receiver_id=receiver_task.assignee_id, criteria=criteria_of[(scenario.template, a, b)],
                due_date=today + timedelta(days=link.due), status=link.status))
            ids[f"handoff_{scenario.key}_{a}_{b}_{sfx}"] = handoff.id
            for action, days_ago, reason in link.events:
                actor_id = handoff.giver_id if action == "submit" else handoff.receiver_id
                add(HandoffEvent(org_id=org.id, handoff_id=handoff.id, actor_id=actor_id, action=action,
                                 reason=reason, created_at=now - timedelta(days=days_ago)))

        for b in scenario.blockers:
            task = tasks[b.step]
            created = now - timedelta(days=b.created_ago_days)
            blocker = add(Blocker(
                org_id=org.id, task_id=task.id, raised_by=task.assignee_id,
                resolver_department_id=dept[b.resolver].id, description=b.description,
                created_at=created))
            ids[f"blocker_{scenario.key}_{b.step}_{sfx}"] = blocker.id
            if b.resolved_after_hours:
                resolutions.append((blocker, created + timedelta(hours=b.resolved_after_hours), b.resolution_note))

    # Interventions first, through the only service that writes them, while every
    # blocker is still open; then the planted resolutions.
    seed_interventions(BuildContext(session=session, org_id=org.id, suffix=sfx, ids=ids, dept=dept, now=now))
    for blocker, resolved_at, note in resolutions:
        blocker.resolved_at = resolved_at
        blocker.resolution_note = note
    session.flush()
    return ids


# ---------------------------------------------------------------- Organization C

ORG_C = OrgSpec(
    name="Organization C",
    domain=ORG_C_DOMAIN,
    suffix="c",
    hr_name="Riley Shah",
    departments=ORG_C_DEPARTMENTS,
    skills=ORG_C_SKILLS,
    scenarios=SCENARIOS,
    hours_per_week=HOURS_PER_WEEK,
)


def _org_c_interventions(ctx: BuildContext) -> None:
    """Phase 2 (P2-D13): an HR note and a manager's escalation."""
    ids, now = ctx.ids, ctx.now
    ids["intervention_s1_note_c"] = interventions.record(
        ctx.session, ctx.actor("hr_c", "hr", None), ids["initiative_s1_c"],
        InterventionCreate(action="note", handoff_id=ids["handoff_s1_2_3_c"],
                           note="Asked Implementation and Integration to agree a configuration "
                                "checklist before the next submission."),
        created_at=now - timedelta(days=1),
    ).intervention_id
    ids["intervention_s3_escalation_c"] = interventions.record(
        ctx.session, ctx.actor("warehouseops_manager_c", "manager", WHO), ids["initiative_s3_c"],
        InterventionCreate(action="escalate", blocker_id=ids["blocker_s3_3_c"],
                           note="The live-order test has been waiting on this blocker for several days."),
        created_at=now - timedelta(days=2),
    ).intervention_id


def seed_password_hash() -> str:
    password = os.environ.get("SEED_PASSWORD")
    if not password:
        raise RuntimeError("SEED_PASSWORD is not set")
    return hash_password(password)


def seed_scenarios(session: Session) -> dict[str, int]:
    """Insert Organization C, its templates and its scenarios. Does not reset and does not commit."""
    return build_scenario_org(session, ORG_C, seed_password_hash(), _org_c_interventions)
