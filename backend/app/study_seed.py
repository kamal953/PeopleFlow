"""Phase 3 study organizations (claude.md B5a, slice 3a). Sample data only.

    cd backend && python -m app.study_seed --sessions 6

Creates "Study S01" to "Study S06": identical organizations for the
concept-validation study, one per session, so sessions never see each other's
actions. Running it again first removes every study organization (and nothing
else), then creates the requested number. `python -m app.seed` resets the whole
database, study organizations included; run this afterwards. Seed on the day of
the session: every date is relative to the seed date.

Accounts are pseudonymous (role names, `sNN.study.example` addresses) and use
SEED_PASSWORD. Organizations A to C and the login page's demo list are untouched.

The study variation uses the three Organization C templates with different
initiatives and a different shared department, so its answers are not the ones
published for Organization C. The private answer key (outside the repository)
holds the expected answers and scoring criteria; the tests assert the facts
below from the seed itself.

    v1 Warehouse go-live: Client Delta   link 3->4, Integration -> Warehouse Operations,
                                         returned twice                     -> stalled
    v2 Courier rollout: regional courier link 1->2 overdue, successor task overdue
                                                                            -> stalled
    v3 Marketplace rollout: second channel  blocker X on step 1 (Implementation),
                                         resolver Account Management        -> at risk
    v4 Warehouse go-live: Client Echo    blocker Y on step 4 (Warehouse Operations),
                                         resolver Account Management        -> at risk
    v5 Improve returns processing        no delay; one blocker resolved in 5 hours
                                                                            -> on track

Session personas (B5a): step 5 is the Implementation manager (blocker X is on
their department's task; they do not own v3); step 6 is the Warehouse
Operations manager, owner of v1; step 7 and the step 8 counterpart are the
Account Management manager (department R).

Seeded interventions, chosen so they cannot interfere with the session:
1. open: an escalation of blocker Y by v4's owner (the Training manager), not
   by the step 5 persona and not on blocker X;
2. resolved: an HR note on v5's blocker, recorded one hour after it was raised
   and before its resolution.
Nothing is seeded on v1's returned handoff.

Replacing study organizations deletes their rows only. Four tables reject
DELETE by trigger (handoff_events, interventions, the template tables); their
user triggers are disabled for that one transaction and enabled again before
it commits, and a failure rolls both back.
"""

import argparse
import re
from datetime import timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Base, Organization
from app.schemas.interventions import InterventionCreate
from app.seed_scenarios import (
    AM,
    IMP,
    INT,
    TRN,
    WHO,
    BlockerSpec,
    BuildContext,
    InitiativeSpec,
    LinkState,
    OrgSpec,
    TaskState,
    build_scenario_org,
    seed_password_hash,
)
from app.services import interventions

STUDY_NAME = re.compile(r"^Study S\d{2}$")
MAX_SESSIONS = 20

# (department, slug, manager, employee, employee role title). Pseudonymous: role names only.
STUDY_DEPARTMENTS = [
    (d, slug, f"{d} Manager", f"{d} Specialist", title)
    for d, slug, title in (
        (AM, "accountmgmt", "Account coordinator"),
        (IMP, "implementation", "Implementation consultant"),
        (INT, "integration", "Integration engineer"),
        (WHO, "warehouseops", "Operations validator"),
        (TRN, "training", "Training lead"),
    )
]
STUDY_SKILLS = ["Stakeholder communication", "Cross-team coordination", "API integration", "Training delivery"]
SHARED_RESOLVER = AM  # department R

STUDY_SCENARIOS = [
    InitiativeSpec(
        key="v1",
        template="warehouse",
        title="Warehouse go-live: Client Delta",
        objective="Take a new warehouse client from signed scope to live operations.",
        success_measure="Warehouse processes its first live orders within 6 weeks of signature.",
        owner_dept=WHO,
        due=24,
        tasks={
            1: TaskState("completed", -15, 16),
            2: TaskState("completed", -6, 7),
            3: TaskState("in_progress", 2),
            4: TaskState("not_started", 12),
            5: TaskState("not_started", 16),
        },
        links={
            (1, 2): LinkState("accepted", -14, [("submit", 17, None), ("accept", 16, None)]),
            (2, 3): LinkState("accepted", -6, [("submit", 8, None), ("accept", 7, None)]),
            (2, 5): LinkState("accepted", -6, [("submit", 8, None), ("accept", 7, None)]),
            # Planted: returned twice, criteria never changed -> stalled.
            (3, 4): LinkState("returned", 3, [
                ("submit", 6, None),
                ("return", 5, "The test order did not include a return label."),
                ("submit", 3, None),
                ("return", 2, "Still no return label in the test order; the criteria are unchanged."),
            ]),
        },
    ),
    InitiativeSpec(
        key="v2",
        template="integration",
        title="Courier rollout: regional courier",
        objective="Add a regional courier so warehouses can print labels and book pickups.",
        success_measure="Pilot warehouse books regional courier pickups from the platform.",
        owner_dept=AM,
        due=22,
        tasks={
            1: TaskState("in_progress", 1),
            2: TaskState("not_started", -1),
            3: TaskState("not_started", 8),
            4: TaskState("not_started", 14),
        },
        links={
            # Planted: overdue handoff whose successor task is also overdue -> stalled.
            (1, 2): LinkState("submitted", -4, [("submit", 6, None)]),
        },
    ),
    InitiativeSpec(
        key="v3",
        template="integration",
        title="Marketplace rollout: second channel",
        objective="Connect a second marketplace channel and make the warehouse ready to ship its orders.",
        success_measure="First orders from the second channel ship without manual re-entry.",
        owner_dept=INT,
        due=30,
        tasks={
            1: TaskState("blocked", 4),
            2: TaskState("not_started", 12),
            3: TaskState("not_started", 18),
            4: TaskState("not_started", 24),
        },
        links={(1, 2): LinkState("draft", 4)},
        # Planted: blocker X, waiting on department R.
        blockers=[BlockerSpec(1, SHARED_RESOLVER,
                              "The client has not confirmed which marketplace accounts to connect.", 3)],
    ),
    InitiativeSpec(
        key="v4",
        template="warehouse",
        title="Warehouse go-live: Client Echo",
        objective="Take a second warehouse client from signed scope to live operations.",
        success_measure="Warehouse processes its first live orders within 6 weeks of signature.",
        owner_dept=TRN,
        due=26,
        tasks={
            1: TaskState("completed", -18, 19),
            2: TaskState("completed", -10, 11),
            3: TaskState("completed", -4, 5),
            4: TaskState("blocked", 5),
            5: TaskState("not_started", 14),
        },
        links={
            (1, 2): LinkState("accepted", -18, [("submit", 20, None), ("accept", 19, None)]),
            (2, 3): LinkState("accepted", -10, [("submit", 12, None), ("accept", 11, None)]),
            (2, 5): LinkState("accepted", -10, [("submit", 12, None), ("accept", 11, None)]),
            (3, 4): LinkState("accepted", -4, [("submit", 6, None), ("accept", 5, None)]),
        },
        # Planted: blocker Y, a second initiative waiting on department R.
        blockers=[BlockerSpec(4, SHARED_RESOLVER, "The client has not confirmed the pickup windows for the site.", 4)],
    ),
    InitiativeSpec(
        key="v5",
        template="fulfilment",
        title="Improve returns processing",
        objective="Give operations a clear daily view of returns and their reasons.",
        success_measure="Daily returns report is published to every warehouse manager.",
        owner_dept=WHO,
        due=32,
        tasks={
            1: TaskState("completed", -6, 7),
            2: TaskState("in_progress", 10),
            3: TaskState("not_started", 20),
        },
        links={
            (1, 2): LinkState("accepted", -6, [("submit", 8, None), ("accept", 7, None)]),
            (2, 3): LinkState("draft", 10),
        },
        # Planted: no delay. One blocker was resolved in 5 hours.
        blockers=[BlockerSpec(2, WHO, "Need the agreed list of return reason codes.", 3, 5,
                              "Reason codes agreed and shared.")],
    ),
]


def study_spec(number: int) -> OrgSpec:
    code = f"s{number:02d}"
    return OrgSpec(
        name=f"Study S{number:02d}",
        domain=f"{code}.study.example",
        suffix=code,
        hr_name="HR Lead",
        departments=STUDY_DEPARTMENTS,
        skills=STUDY_SKILLS,
        scenarios=STUDY_SCENARIOS,
        hours_per_week={},
    )


def _study_interventions(ctx: BuildContext) -> None:
    sfx, ids, now = ctx.suffix, ctx.ids, ctx.now
    # 1. Open outcome: escalation of blocker Y by v4's owner.
    ids[f"intervention_v4_escalation_{sfx}"] = interventions.record(
        ctx.session, ctx.actor(f"training_manager_{sfx}", "manager", TRN), ids[f"initiative_v4_{sfx}"],
        InterventionCreate(action="escalate", blocker_id=ids[f"blocker_v4_4_{sfx}"],
                           note="Go-live training cannot be scheduled until the pickup windows are confirmed."),
        created_at=now - timedelta(days=2),
    ).intervention_id
    # 2. Resolved outcome: HR note on v5's blocker, an hour after it was raised.
    ids[f"intervention_v5_note_{sfx}"] = interventions.record(
        ctx.session, ctx.actor(f"hr_{sfx}", "hr", None), ids[f"initiative_v5_{sfx}"],
        InterventionCreate(action="note", blocker_id=ids[f"blocker_v5_2_{sfx}"],
                           note="Asked Warehouse Operations to share the reason codes today."),
        created_at=now - timedelta(days=3) + timedelta(hours=1),
    ).intervention_id


def study_org_ids(session: Session) -> list[int]:
    rows = session.execute(select(Organization.id, Organization.name)).all()
    return [r.id for r in rows if STUDY_NAME.match(r.name)]


def _delete_study_rows(session: Session, tables: list, org_ids: list[int]) -> None:
    """Delete the given organizations' rows from `tables` (children first), then
    the organizations themselves."""
    for table in tables:
        session.execute(table.delete().where(table.c.org_id.in_(org_ids)))
    session.execute(Organization.__table__.delete().where(Organization.id.in_(org_ids)))


def remove_study_orgs(session: Session) -> int:
    """Delete every study organization's rows, children first. Other organizations
    are never touched. Does not commit.

    The append-only triggers (handoff_events, interventions, template tables)
    reject DELETE, so they are disabled for the deletes and re-enabled before
    returning, all inside the caller's transaction. PostgreSQL DDL is
    transactional: if anything fails before commit, the rollback restores both
    the deleted rows and the triggers. A test covers that failure path."""
    org_ids = study_org_ids(session)
    if not org_ids:
        return 0
    tables = [t for t in reversed(Base.metadata.sorted_tables) if "org_id" in t.c]
    guarded = session.execute(text(
        "SELECT DISTINCT c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
        "WHERE NOT g.tgisinternal")).scalars().all()
    guarded = [t.name for t in tables if t.name in guarded]
    for name in guarded:
        session.execute(text(f'ALTER TABLE "{name}" DISABLE TRIGGER USER'))
    _delete_study_rows(session, tables, org_ids)
    for name in guarded:
        session.execute(text(f'ALTER TABLE "{name}" ENABLE TRIGGER USER'))
    return len(org_ids)


def seed_study(session: Session, sessions: int) -> dict[str, int]:
    """Replace the study organizations with `sessions` fresh ones. Does not commit."""
    if not 1 <= sessions <= MAX_SESSIONS:
        raise ValueError(f"sessions must be between 1 and {MAX_SESSIONS}")
    password_hash = seed_password_hash()
    remove_study_orgs(session)
    ids: dict[str, int] = {}
    for number in range(1, sessions + 1):
        ids.update(build_scenario_org(session, study_spec(number), password_hash, _study_interventions))
    return ids


def main() -> None:
    parser = argparse.ArgumentParser(description="Create the Phase 3 study organizations (sample data).")
    parser.add_argument("--sessions", type=int, required=True, help=f"number of study organizations, 1 to {MAX_SESSIONS}")
    args = parser.parse_args()
    with SessionLocal() as session:
        try:
            seed_study(session, args.sessions)
            session.commit()
        except Exception:
            session.rollback()  # restores the previous study rows and the append-only triggers
            raise
    for number in range(1, args.sessions + 1):
        print(f"Study S{number:02d}: sign in as hr@s{number:02d}.study.example (password: SEED_PASSWORD)")


if __name__ == "__main__":
    main()
