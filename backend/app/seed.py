"""Reset and seed demo data (Sample data).

    cd backend && python -m app.seed

Organization A: HR + Sales, Pre-sales, Product, Onboarding (manager + employee
each). The Onboarding manager owns "Improve customer onboarding coordination".
Tasks run Sales -> Pre-sales -> Product -> Onboarding with handoffs. Earlier
handoffs are accepted; Product -> Onboarding is draft with Product in_progress.

Organization B: one HR user and one initiative, to prove isolation.

All due dates are relative to the seed date. All passwords come from
SEED_PASSWORD.

`python -m app.seed` also always adds Organization C, the scenario organization
with templates and planted problems (app/seed_scenarios.py; Phase 1, D9).
`seed()` itself covers Organizations A and B only, so V1 tests keep their data.
"""

import os
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import hash_password
from app.models import (
    Base,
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

# Fixed skills list per organization; skill evidence refers to these.
ORG_A_SKILLS = [
    ("communication", "Stakeholder communication"),
    ("coordination", "Cross-team coordination"),
    ("requirements", "Requirements analysis"),
    ("onboarding", "Customer onboarding"),
    ("problem_solving", "Problem solving"),
]
ORG_B_SKILLS = [("planning", "Planning"), ("facilitation", "Facilitation")]

ORG_A_DOMAIN = "org-a.example"
ORG_B_DOMAIN = "org-b.example"

# (department, manager name, employee name, employee role title, task title)
# frontend/src/demo.ts lists these people on the login page: keep the two in step.
ORG_A_CHAIN = [
    ("Sales", "Maya Lopez", "Sam Patel", "Sales liaison", "Share signed deal summary"),
    ("Pre-sales", "Daniel Kim", "Priya Shah", "Solutions engineer", "Confirm technical requirements"),
    ("Product", "Elena Rossi", "Tom Becker", "Product specialist", "Configure customer workspace"),
    ("Onboarding", "Grace Okafor", "Leo Martin", "Onboarding lead", "Run customer kickoff session"),
]

HANDOFF_CRITERIA = [
    "Deal summary lists contract scope, key customer contacts and target go-live date.",
    "Requirements document is approved by the customer's technical lead.",
    "Workspace is configured, the admin account exists and a test login is verified.",
]


def _email(local: str, domain: str) -> str:
    return f"{local}@{domain}"


def _slug(department: str) -> str:
    return department.lower().replace("-", "")


def reset(session: Session) -> None:
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def seed(session: Session) -> dict[str, int]:
    """Reset all data and insert the demo dataset. Returns named ids.
    Does not commit."""
    password = os.environ.get("SEED_PASSWORD")
    if not password:
        raise RuntimeError("SEED_PASSWORD is not set")
    # One hash shared by all demo users: they share the password anyway, and
    # bcrypt is deliberately slow.
    password_hash = hash_password(password)

    today = date.today()
    now = datetime.now(timezone.utc)
    ids: dict[str, int] = {}

    reset(session)

    def add(obj):
        session.add(obj)
        session.flush()
        return obj

    # ---------------- Organization A ----------------
    org_a = add(Organization(name="Organization A"))
    ids["org_a"] = org_a.id

    hr_a = add(
        User(
            org_id=org_a.id,
            name="Avery Hart",
            email=_email("hr", ORG_A_DOMAIN),
            password_hash=password_hash,
            role="hr",
        )
    )
    ids["hr_a"] = hr_a.id

    departments: dict[str, Department] = {}
    managers: dict[str, User] = {}
    employees: dict[str, User] = {}
    for dept_name, manager_name, employee_name, _, _ in ORG_A_CHAIN:
        dept = add(Department(org_id=org_a.id, name=dept_name))
        slug = _slug(dept_name)
        manager = add(
            User(
                org_id=org_a.id,
                name=manager_name,
                email=_email(f"{slug}.manager", ORG_A_DOMAIN),
                password_hash=password_hash,
                role="manager",
                department_id=dept.id,
            )
        )
        employee = add(
            User(
                org_id=org_a.id,
                name=employee_name,
                email=_email(f"{slug}.employee", ORG_A_DOMAIN),
                password_hash=password_hash,
                role="employee",
                department_id=dept.id,
                manager_id=manager.id,
            )
        )
        departments[dept_name] = dept
        managers[dept_name] = manager
        employees[dept_name] = employee
        ids[f"dept_{slug}"] = dept.id
        ids[f"{slug}_manager"] = manager.id
        ids[f"{slug}_employee"] = employee.id

    for key, name in ORG_A_SKILLS:
        ids[f"skill_{key}"] = add(Skill(org_id=org_a.id, name=name)).id

    initiative = add(
        Initiative(
            org_id=org_a.id,
            title="Improve customer onboarding coordination",
            objective="Cut the time from signed deal to customer kickoff by making each "
            "department handoff explicit and accountable.",
            success_measure="Every new customer reaches kickoff with no returned handoffs "
            "and within 30 days of signature.",
            owner_id=managers["Onboarding"].id,
            sponsor_id=hr_a.id,
            status="active",
            due_date=today + timedelta(days=30),
        )
    )
    ids["initiative_a"] = initiative.id

    for dept_name, _, _, role_title, _ in ORG_A_CHAIN:
        add(
            InitiativeDepartment(
                org_id=org_a.id, initiative_id=initiative.id, department_id=departments[dept_name].id
            )
        )
        add(
            Participation(
                org_id=org_a.id,
                initiative_id=initiative.id,
                user_id=employees[dept_name].id,
                role_title=role_title,
                hours_per_week=3,
                status="accepted",
            )
        )

    # Task plan: (status, due offset days, completed days ago)
    task_plan = [
        ("completed", -12, 13),
        ("completed", -6, 7),
        ("in_progress", 4, None),
        ("not_started", 10, None),
    ]
    tasks: list[Task] = []
    for (dept_name, _, _, _, title), (status, due_offset, done_ago) in zip(ORG_A_CHAIN, task_plan):
        task = add(
            Task(
                org_id=org_a.id,
                initiative_id=initiative.id,
                department_id=departments[dept_name].id,
                assignee_id=employees[dept_name].id,
                title=title,
                status=status,
                due_date=today + timedelta(days=due_offset),
                completed_at=now - timedelta(days=done_ago) if done_ago is not None else None,
            )
        )
        tasks.append(task)
        ids[f"task_{_slug(dept_name)}"] = task.id

    # Handoffs: (status, due offset, submitted days ago, accepted days ago)
    handoff_plan = [
        ("accepted", -12, 14, 13),
        ("accepted", -6, 8, 7),
        ("draft", 4, None, None),
    ]
    handoff_keys = ["handoff_sales_presales", "handoff_presales_product", "handoff_product_onboarding"]
    for i, (status, due_offset, submitted_ago, accepted_ago) in enumerate(handoff_plan):
        giver_task, receiver_task = tasks[i], tasks[i + 1]
        dependency = add(
            Dependency(
                org_id=org_a.id,
                predecessor_task_id=giver_task.id,
                successor_task_id=receiver_task.id,
            )
        )
        handoff = add(
            Handoff(
                org_id=org_a.id,
                dependency_id=dependency.id,
                giver_id=giver_task.assignee_id,
                receiver_id=receiver_task.assignee_id,
                criteria=HANDOFF_CRITERIA[i],
                due_date=today + timedelta(days=due_offset),
                status=status,
            )
        )
        ids[handoff_keys[i]] = handoff.id
        if submitted_ago is not None:
            add(
                HandoffEvent(
                    org_id=org_a.id,
                    handoff_id=handoff.id,
                    actor_id=handoff.giver_id,
                    action="submit",
                    created_at=now - timedelta(days=submitted_ago),
                )
            )
        if accepted_ago is not None:
            add(
                HandoffEvent(
                    org_id=org_a.id,
                    handoff_id=handoff.id,
                    actor_id=handoff.receiver_id,
                    action="accept",
                    created_at=now - timedelta(days=accepted_ago),
                )
            )

    # ---------------- Organization B ----------------
    org_b = add(Organization(name="Organization B"))
    ids["org_b"] = org_b.id
    hr_b = add(
        User(
            org_id=org_b.id,
            name="Jordan Blake",
            email=_email("hr", ORG_B_DOMAIN),
            password_hash=password_hash,
            role="hr",
        )
    )
    ids["hr_b"] = hr_b.id
    initiative_b = add(
        Initiative(
            org_id=org_b.id,
            title="Streamline quarterly planning",
            objective="Agree quarterly priorities across teams in one planning cycle.",
            success_measure="Quarterly plan signed off within two weeks of quarter start.",
            owner_id=hr_b.id,
            sponsor_id=hr_b.id,
            status="active",
            due_date=today + timedelta(days=45),
        )
    )
    ids["initiative_b"] = initiative_b.id
    for key, name in ORG_B_SKILLS:
        ids[f"skill_{key}_b"] = add(Skill(org_id=org_b.id, name=name)).id

    return ids


def main() -> None:
    from app.db import SessionLocal
    from app.seed_scenarios import ORG_C_DEPARTMENTS, ORG_C_DOMAIN, seed_scenarios

    with SessionLocal() as session:
        ids = seed(session)
        ids.update(seed_scenarios(session))
        session.commit()

    print("Seeded Sample data. Every user's password is the value of SEED_PASSWORD.")
    print(f"Organization A (id {ids['org_a']}):")
    print(f"  hr@{ORG_A_DOMAIN}")
    for dept_name, *_ in ORG_A_CHAIN:
        slug = _slug(dept_name)
        print(f"  {slug}.manager@{ORG_A_DOMAIN}   {slug}.employee@{ORG_A_DOMAIN}")
    print(f"Organization B (id {ids['org_b']}):")
    print(f"  hr@{ORG_B_DOMAIN}")
    print(f"Organization C, scenario organization (id {ids['org_c']}):")
    print(f"  hr@{ORG_C_DOMAIN}")
    for _, slug, *_ in ORG_C_DEPARTMENTS:
        print(f"  {slug}.manager@{ORG_C_DOMAIN}   {slug}.employee@{ORG_C_DOMAIN}")


if __name__ == "__main__":
    main()
