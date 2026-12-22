"""Scenario seed (Sample data): five initiatives with planted problems of known cause.

    cd backend && python -m app.seed --scenarios

Adds "Organization C" next to the V1 demo data; it never resets anything itself
(`seed()` does that first). V1's own seed and tests are unaffected.

Planted problems, each with a known cause (tests assert the findings match):

    S1 Warehouse go-live: Client Alpha     handoff Implementation -> Integration returned
                                           twice with unchanged criteria      -> stalled
    S2 Marketplace integration rollout     handoff Integration -> Warehouse Ops overdue and
                                           its successor task overdue          -> stalled
    S3 Courier integration rollout         open blocker, resolver: Integration -> at risk
    S4 Warehouse go-live: Client Beta      open blocker, resolver: Integration -> at risk
    S5 Improve dispatch SLA reporting      no delay; one blocker resolved in 5 hours
                                           -> on track

S3 and S4 wait on the same department (Integration), and the Integration employee
sits in three initiatives (S1, S2, S5: 18 committed hours a week): these are the
facts the Phase 1 portfolio findings will report. All dates are relative to the seed date.
"""

import os
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.auth import hash_password
from app.models import (
    Blocker,
    Department,
    Dependency,
    Handoff,
    HandoffEvent,
    Initiative,
    InitiativeDepartment,
    Organization,
    Participation,
    Skill,
    Task,
    User,
)

ORG_C_DOMAIN = "org-c.example"
ORG_C_SKILLS = ["Stakeholder communication", "Cross-team coordination", "API integration", "Training delivery"]

# (department, slug, manager, employee, employee role title)
ORG_C_DEPARTMENTS = [
    ("Account Management", "accountmgmt", "Nadia Rahman", "Arjun Mehta", "Account coordinator"),
    ("Implementation", "implementation", "Kofi Mensah", "Ishita Rao", "Implementation consultant"),
    ("Integration", "integration", "Lena Fischer", "Vikram Nair", "Integration engineer"),
    ("Warehouse Operations", "warehouseops", "Tomas Silva", "Meera Joshi", "Operations validator"),
    ("Training", "training", "Hana Sato", "Rohan Das", "Training lead"),
]
HOURS_PER_WEEK = {"Integration": 6}  # everyone else: 3


@dataclass
class TaskSpec:
    key: str
    dept: str
    title: str
    status: str
    due: int  # days from the seed date
    done_ago: int | None = None  # completed this many days ago


@dataclass
class HandoffSpec:
    giver: str  # task keys
    receiver: str
    status: str
    due: int
    criteria: str
    # (action, days ago, reason)
    events: list[tuple[str, int, str | None]] = field(default_factory=list)


@dataclass
class BlockerSpec:
    task: str
    resolver_dept: str
    description: str
    created_ago_days: int
    resolved_after_hours: int | None = None
    resolution_note: str | None = None


@dataclass
class InitiativeSpec:
    key: str
    title: str
    objective: str
    success_measure: str
    owner_dept: str
    due: int
    tasks: list[TaskSpec]
    handoffs: list[HandoffSpec]
    blockers: list[BlockerSpec] = field(default_factory=list)


SCENARIOS = [
    InitiativeSpec(
        key="s1",
        title="Warehouse go-live: Client Alpha",
        objective="Take a new warehouse client from signed scope to live operations.",
        success_measure="Warehouse processes its first live orders within 6 weeks of signature.",
        owner_dept="Implementation",
        due=21,
        tasks=[
            TaskSpec("t0", "Account Management", "Hand over signed warehouse scope", "completed", -20, 21),
            TaskSpec("t1", "Implementation", "Configure warehouse in the platform", "in_progress", 3),
            TaskSpec("t2", "Integration", "Connect shipping and ERP integrations", "not_started", 10),
            TaskSpec("t3", "Warehouse Operations", "Validate pick and pack flow", "not_started", 16),
        ],
        handoffs=[
            HandoffSpec("t0", "t1", "accepted", -18, "Scope lists sites, channels and go-live date.",
                        [("submit", 22, None), ("accept", 21, None)]),
            # Planted: returned twice, criteria never changed -> stalled.
            HandoffSpec("t1", "t2", "returned", 1,
                        "Platform configuration is complete and documented.",
                        [("submit", 6, None),
                         ("return", 5, "Criteria do not list API credentials or a test environment."),
                         ("submit", 3, None),
                         ("return", 2, "Still no API credentials; criteria are unchanged.")]),
            HandoffSpec("t2", "t3", "draft", 9, "Integrations pass an end-to-end test order."),
        ],
    ),
    InitiativeSpec(
        key="s2",
        title="Marketplace integration rollout",
        objective="Connect a new marketplace channel and make the warehouse ready to ship its orders.",
        success_measure="First marketplace orders ship from the warehouse without manual re-entry.",
        owner_dept="Integration",
        due=25,
        tasks=[
            TaskSpec("t0", "Integration", "Build marketplace order sync", "in_progress", 2),
            TaskSpec("t1", "Warehouse Operations", "Test order sync on live orders", "not_started", -2),
            TaskSpec("t2", "Training", "Train warehouse staff on the new channel", "not_started", 12),
        ],
        handoffs=[
            # Planted: overdue handoff whose successor task is also overdue -> stalled.
            HandoffSpec("t0", "t1", "submitted", -5, "Order sync passes the agreed test cases.",
                        [("submit", 8, None)]),
            HandoffSpec("t1", "t2", "draft", 10, "Order sync validated on live orders."),
        ],
    ),
    InitiativeSpec(
        key="s3",
        title="Courier integration rollout",
        objective="Add a new courier so warehouses can print labels and book pickups.",
        success_measure="Pilot warehouse books courier pickups from the platform.",
        owner_dept="Account Management",
        due=20,
        tasks=[
            TaskSpec("t0", "Implementation", "Collect courier requirements", "completed", -9, 10),
            TaskSpec("t1", "Warehouse Operations", "Pilot courier pickup", "blocked", 6),
        ],
        handoffs=[
            HandoffSpec("t0", "t1", "accepted", -8, "Requirements cover labels, pickup windows and cut-off times.",
                        [("submit", 11, None), ("accept", 10, None)]),
        ],
        # Planted: open blocker waiting on Integration.
        blockers=[BlockerSpec("t1", "Integration", "Courier sandbox credentials have not been issued.", 4)],
    ),
    InitiativeSpec(
        key="s4",
        title="Warehouse go-live: Client Beta",
        objective="Take a second warehouse client from signed scope to live operations.",
        success_measure="Warehouse processes its first live orders within 6 weeks of signature.",
        owner_dept="Implementation",
        due=28,
        tasks=[
            TaskSpec("t0", "Implementation", "Configure warehouse in the platform", "completed", -6, 7),
            TaskSpec("t1", "Training", "Prepare go-live training", "blocked", 8),
        ],
        handoffs=[
            HandoffSpec("t0", "t1", "accepted", -5, "Configuration is documented for trainers.",
                        [("submit", 8, None), ("accept", 7, None)]),
        ],
        # Planted: a second open blocker waiting on the same department.
        blockers=[BlockerSpec("t1", "Integration", "Label printer integration is not available in the test site.", 3)],
    ),
    InitiativeSpec(
        key="s5",
        title="Improve dispatch SLA reporting",
        objective="Give operations a clear daily view of dispatch against the agreed service level.",
        success_measure="Daily SLA report is published to every warehouse manager.",
        owner_dept="Warehouse Operations",
        due=30,
        tasks=[
            TaskSpec("t0", "Warehouse Operations", "Define dispatch SLA measures", "completed", -7, 8),
            TaskSpec("t1", "Integration", "Expose SLA data feed", "in_progress", 9),
            TaskSpec("t2", "Training", "Publish SLA dashboard guide", "not_started", 20),
        ],
        handoffs=[
            HandoffSpec("t0", "t1", "accepted", -6, "Measures are defined with formulas and data sources.",
                        [("submit", 9, None), ("accept", 8, None)]),
            HandoffSpec("t1", "t2", "draft", 8, "Data feed is live and documented."),
        ],
        # Planted: no delay. One blocker was resolved in 5 hours.
        blockers=[BlockerSpec("t1", "Warehouse Operations", "Need the agreed SLA cut-off time.", 3, 5,
                              "Cut-off confirmed at 18:00 local time.")],
    ),
]


def seed_scenarios(session: Session) -> dict[str, int]:
    """Insert Organization C and its scenarios. Does not reset and does not commit."""
    password = os.environ.get("SEED_PASSWORD")
    if not password:
        raise RuntimeError("SEED_PASSWORD is not set")
    password_hash = hash_password(password)
    today = date.today()
    now = datetime.now(timezone.utc)
    ids: dict[str, int] = {}

    def add(obj):
        session.add(obj)
        session.flush()
        return obj

    org = add(Organization(name="Organization C"))
    ids["org_c"] = org.id
    hr = add(User(org_id=org.id, name="Riley Shah", email=f"hr@{ORG_C_DOMAIN}",
                  password_hash=password_hash, role="hr"))
    ids["hr_c"] = hr.id

    dept: dict[str, Department] = {}
    manager: dict[str, User] = {}
    employee: dict[str, User] = {}
    for name, slug, manager_name, employee_name, _ in ORG_C_DEPARTMENTS:
        dept[name] = add(Department(org_id=org.id, name=name))
        manager[name] = add(User(org_id=org.id, name=manager_name, email=f"{slug}.manager@{ORG_C_DOMAIN}",
                                 password_hash=password_hash, role="manager", department_id=dept[name].id))
        employee[name] = add(User(org_id=org.id, name=employee_name, email=f"{slug}.employee@{ORG_C_DOMAIN}",
                                  password_hash=password_hash, role="employee",
                                  department_id=dept[name].id, manager_id=manager[name].id))
        ids[f"dept_{slug}_c"] = dept[name].id
        ids[f"{slug}_manager_c"] = manager[name].id
        ids[f"{slug}_employee_c"] = employee[name].id
    role_title = {name: title for name, _, _, _, title in ORG_C_DEPARTMENTS}
    slug_of = {name: slug for name, slug, *_ in ORG_C_DEPARTMENTS}

    for skill in ORG_C_SKILLS:
        add(Skill(org_id=org.id, name=skill))

    for spec in SCENARIOS:
        initiative = add(Initiative(
            org_id=org.id, title=spec.title, objective=spec.objective,
            success_measure=spec.success_measure, owner_id=manager[spec.owner_dept].id,
            sponsor_id=hr.id, status="active", due_date=today + timedelta(days=spec.due)))
        ids[f"initiative_{spec.key}_c"] = initiative.id

        depts = list(dict.fromkeys(t.dept for t in spec.tasks))
        for d in depts:
            add(InitiativeDepartment(org_id=org.id, initiative_id=initiative.id, department_id=dept[d].id))
            add(Participation(org_id=org.id, initiative_id=initiative.id, user_id=employee[d].id,
                              role_title=role_title[d], hours_per_week=HOURS_PER_WEEK.get(d, 3),
                              status="accepted"))

        tasks: dict[str, Task] = {}
        for t in spec.tasks:
            tasks[t.key] = add(Task(
                org_id=org.id, initiative_id=initiative.id, department_id=dept[t.dept].id,
                assignee_id=employee[t.dept].id, title=t.title, status=t.status,
                due_date=today + timedelta(days=t.due),
                completed_at=now - timedelta(days=t.done_ago) if t.done_ago is not None else None))
            ids[f"task_{spec.key}_{t.key}_c"] = tasks[t.key].id

        for n, h in enumerate(spec.handoffs):
            giver_task, receiver_task = tasks[h.giver], tasks[h.receiver]
            dependency = add(Dependency(org_id=org.id, predecessor_task_id=giver_task.id,
                                        successor_task_id=receiver_task.id))
            handoff = add(Handoff(
                org_id=org.id, dependency_id=dependency.id, giver_id=giver_task.assignee_id,
                receiver_id=receiver_task.assignee_id, criteria=h.criteria,
                due_date=today + timedelta(days=h.due), status=h.status))
            ids[f"handoff_{spec.key}_{n}_c"] = handoff.id
            for action, days_ago, reason in h.events:
                actor = handoff.giver_id if action == "submit" else handoff.receiver_id
                add(HandoffEvent(org_id=org.id, handoff_id=handoff.id, actor_id=actor, action=action,
                                 reason=reason, created_at=now - timedelta(days=days_ago)))

        for n, b in enumerate(spec.blockers):
            task = tasks[b.task]
            created = now - timedelta(days=b.created_ago_days)
            resolved = created + timedelta(hours=b.resolved_after_hours) if b.resolved_after_hours else None
            blocker = add(Blocker(
                org_id=org.id, task_id=task.id, raised_by=task.assignee_id,
                resolver_department_id=dept[b.resolver_dept].id, description=b.description,
                resolved_at=resolved, resolution_note=b.resolution_note, created_at=created))
            ids[f"blocker_{spec.key}_{n}_c"] = blocker.id

    return ids
