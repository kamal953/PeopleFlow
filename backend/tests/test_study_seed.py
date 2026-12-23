"""Phase 3, slice 3a: study organizations (claude.md B5a). Real PostgreSQL.

The facts asserted here are the study variation's planted problems, read from
the seed and the API. The private answer key is never read: it lives outside
the repository and only adds scoring criteria.
"""

import json
import re

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.models import Base, Intervention, Organization, User
from app.study_seed import MAX_SESSIONS, STUDY_DEPARTMENTS, seed_study

AM, IMP, INT, WHO, TRN = "Account Management", "Implementation", "Integration", "Warehouse Operations", "Training"
TITLES = {
    "v1": "Warehouse go-live: Client Delta",
    "v2": "Courier rollout: regional courier",
    "v3": "Marketplace rollout: second channel",
    "v4": "Warehouse go-live: Client Echo",
    "v5": "Improve returns processing",
}


def _strip_ids(obj):
    """Drop ids and timestamps, which differ between otherwise identical organizations."""
    if isinstance(obj, dict):
        return {k: _strip_ids(v) for k, v in obj.items()
                if k != "id" and not k.endswith("_id") and k != "created_at"}
    if isinstance(obj, list):
        return [_strip_ids(v) for v in obj]
    return obj


def _row_counts(db, org_ids):
    counts = {}
    for table in Base.metadata.sorted_tables:
        if "org_id" in table.c:
            for org_id in org_ids:
                counts[(table.name, org_id)] = db.execute(
                    select(func.count()).select_from(table).where(table.c.org_id == org_id)).scalar_one()
    return counts


def _trigger_states(db) -> dict[str, str]:
    """{table.trigger: tgenabled} for every user (append-only) trigger; 'O' is enabled, 'D' disabled."""
    rows = db.execute(text(
        "SELECT c.relname, g.tgname, g.tgenabled FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid "
        "WHERE NOT g.tgisinternal")).all()
    return {f"{table}.{trigger}": state for table, trigger, state in rows}


def _assert_append_only_enforced(db):
    for statement in ("UPDATE interventions SET note = 'x'",
                      "DELETE FROM handoff_events",
                      "UPDATE template_tasks SET title = 'x'"):
        with pytest.raises(DBAPIError):
            db.execute(text(statement))
        db.rollback()


# ---------------------------------------------------------------- planted problems

def test_planted_problems_appear_in_the_portfolio(call_s, study):
    p = call_s("hr", "GET", "/portfolio").json()
    assert p["label"] == "Sample data"
    # Two initiatives wait on Account Management (department R): shared.
    [group] = p["waiting_on_departments"]
    assert (group["department"]["name"], group["open_blockers"], group["initiatives"], group["shared"]) == (AM, 2, 2, True)
    assert sorted(b["initiative"]["title"] for b in group["blockers"]) == [TITLES["v3"], TITLES["v4"]]
    assert {b["blocker_id"] for b in group["blockers"]} == {study["blocker_v3_1_s01"], study["blocker_v4_4_s01"]}
    # Integration -> Warehouse Operations: two return events on one handoff.
    [pair] = p["repeated_returns"]
    assert (pair["giver_department"]["name"], pair["receiver_department"]["name"]) == (INT, WHO)
    assert (pair["return_events"], pair["handoffs_returned"], pair["handoffs_unaccepted"]) == (2, 1, 1)
    assert [i["title"] for i in pair["initiatives"]] == [TITLES["v1"]]
    # One overdue handoff, and the task waiting for it is overdue too.
    [overdue] = p["overdue_handoffs"]
    assert overdue["handoff_id"] == study["handoff_v2_1_2_s01"]
    assert (overdue["giver_department"]["name"], overdue["receiver_department"]["name"]) == (IMP, INT)
    assert overdue["successor_overdue"] is True and overdue["initiative"]["title"] == TITLES["v2"]
    # The initiative with no real delay appears in no finding.
    findings = json.dumps([p["waiting_on_departments"], p["repeated_returns"], p["overdue_handoffs"]])
    assert TITLES["v5"] not in findings


def test_health_matches_the_planted_causes(call_s, study):
    health = {k: call_s("hr", "GET", f"/initiatives/{study[f'initiative_{k}_s01']}").json()["health"]["status"]
              for k in TITLES}
    assert health == {"v1": "stalled", "v2": "stalled", "v3": "at_risk", "v4": "at_risk", "v5": "on_track"}


def test_seeded_interventions_cannot_interfere_with_the_session(call_s, study, db):
    p = call_s("hr", "GET", "/portfolio").json()
    by_target = {(i["target"]["kind"], i["target"]["id"]): i for i in p["interventions"]}
    assert set(by_target) == {("blocker", study["blocker_v4_4_s01"]), ("blocker", study["blocker_v5_2_s01"])}
    escalation = by_target[("blocker", study["blocker_v4_4_s01"])]
    assert (escalation["action"], escalation["actor_label"], escalation["outcome"]["status"]) == ("escalate", "Owner", "open")
    assert escalation["actor"]["id"] == study["training_manager_s01"]
    note = by_target[("blocker", study["blocker_v5_2_s01"])]
    assert (note["action"], note["actor_label"]) == ("note", "HR")
    assert note["outcome"] == {"status": "resolved", "days": 0, "overdue": None}  # less than a day after
    # Nothing by the step 5 persona, nothing on blocker X, nothing on v1's returned handoff.
    db.expire_all()
    rows = db.execute(select(Intervention).where(Intervention.org_id == study["org_s01"])).scalars().all()
    assert all(r.actor_id != study["implementation_manager_s01"] for r in rows)
    assert all(r.blocker_id != study["blocker_v3_1_s01"] for r in rows)
    assert all(r.handoff_id != study["handoff_v1_3_4_s01"] for r in rows)


def test_the_scripted_session_is_executable(call_s, study):
    v1, v3 = study["initiative_v1_s01"], study["initiative_v3_s01"]
    # Step 5: the manager of the blocked department escalates blocker X.
    r = call_s("implementation_manager", "POST", f"/initiatives/{v3}/interventions",
               {"action": "escalate", "blocker_id": study["blocker_v3_1_s01"],
                "note": "Our requirements work cannot continue without the account list."})
    assert r.status_code == 201, r.text
    assert r.json()["recipient_user_ids"] == [study["accountmgmt_manager_s01"]]
    assert r.json()["actor_label"] == "Implementation manager"
    evaluator_escalation = r.json()["id"]
    # Step 6: the owner fixes the returned handoff's criteria.
    r = call_s("warehouseops_manager", "POST", f"/initiatives/{v1}/interventions",
               {"action": "edit_handoff", "handoff_id": study["handoff_v1_3_4_s01"],
                "criteria": "The end-to-end test order includes a return label."})
    assert r.status_code == 201, r.text
    # Step 7: R's manager sees both escalations on R's blockers, with role labels only.
    p = call_s("accountmgmt_manager", "GET", "/portfolio")
    views = [i for i in p.json()["interventions"] if i["action"] == "escalate"]
    assert {v["actor_label"] for v in views} == {"Implementation manager", "Owner"}
    assert all(v["detail"] == "other" and "note" not in v for v in views)
    assert "account list" not in p.text and "pickup windows are confirmed" not in p.text
    # Step 8: the facilitator, as R's manager, resolves blocker X.
    r = call_s("accountmgmt_manager", "PATCH", f"/blockers/{study['blocker_v3_1_s01']}",
               {"action": "resolve", "resolution_note": "Account list received."})
    assert r.status_code == 200, r.text
    outcomes = {i["id"]: i["outcome"] for i in call_s("hr", "GET", "/portfolio").json()["interventions"]}
    assert outcomes[evaluator_escalation]["status"] == "resolved"
    assert outcomes[study["intervention_v4_escalation_s01"]]["status"] == "open"


# ---------------------------------------------------------------- organizations

def test_study_organizations_are_identical(call_s):
    one = call_s("hr", "GET", "/portfolio", org="s01").json()
    two = call_s("hr", "GET", "/portfolio", org="s02").json()
    assert _strip_ids(one) == _strip_ids(two)


def test_study_organizations_are_isolated(call_s, call, study, sc, ids):
    # Another study organization's initiative and Organization C's look missing.
    assert call_s("hr", "GET", f"/initiatives/{study['initiative_v1_s02']}").status_code == 404
    assert call_s("hr", "GET", f"/initiatives/{sc['initiative_s1_c']}").status_code == 404
    titles = [i["title"] for i in call_s("hr", "GET", "/initiatives").json()]
    assert sorted(titles) == sorted(TITLES.values())
    # Organization A's HR sees none of it.
    assert not set(TITLES.values()) & {i["title"] for i in call("hr_a", "GET", "/initiatives").json()}


def test_reseeding_replaces_only_study_organizations(db, ids, sc, call_c):
    seed_study(db, 3)
    db.commit()
    # A change in Organization C between the two runs must survive.
    r = call_c("hr_c", "POST", f"/initiatives/{sc['initiative_s1_c']}/interventions",
               {"action": "note", "handoff_id": sc["handoff_s1_2_3_c"], "note": "Kept"})
    assert r.status_code == 201, r.text
    others = [o for o in db.execute(select(Organization.id, Organization.name)).all()
              if not o.name.startswith("Study ")]
    before = _row_counts(db, [o.id for o in others])
    old_study = {o.id for o in db.execute(select(Organization.id).where(Organization.name.like("Study %"))).all()}

    result = seed_study(db, 2)
    db.commit()
    db.expire_all()
    assert _row_counts(db, [o.id for o in others]) == before
    names = sorted(db.execute(select(Organization.name).where(Organization.name.like("Study %"))).scalars())
    assert names == ["Study S01", "Study S02"]
    assert not old_study & {result["org_s01"], result["org_s02"]}
    for org_id in old_study:
        assert db.get(Organization, org_id) is None
    # The append-only triggers are enabled again, and enforced.
    states = _trigger_states(db)
    assert states and set(states.values()) == {"O"}, states
    db.rollback()
    _assert_append_only_enforced(db)


def test_a_failed_reseed_rolls_back_the_rows_and_the_triggers(db, study, monkeypatch):
    """Re-seeding fails while the append-only triggers are disabled and part of
    the old study rows are already deleted: the rollback restores both."""
    import app.study_seed as study_seed

    org_ids = [study["org_s01"], study["org_s02"]]
    before_rows = _row_counts(db, org_ids)
    before_triggers = _trigger_states(db)
    assert before_triggers and set(before_triggers.values()) == {"O"}
    db.commit()  # hold no locks when the re-seed starts

    seen = {}

    def fail_halfway(session, tables, ids):
        for table in tables[: len(tables) // 2]:  # children first, so no foreign key breaks
            session.execute(table.delete().where(table.c.org_id.in_(ids)))
        seen["rows"] = _row_counts(session, ids)
        seen["triggers"] = _trigger_states(session)
        raise RuntimeError("simulated failure while re-seeding")

    monkeypatch.setattr(study_seed, "_delete_study_rows", fail_halfway)
    with pytest.raises(RuntimeError, match="simulated failure"):
        seed_study(db, 2)
    # Inside the failed transaction: rows were gone and every trigger was off.
    assert seen["rows"] != before_rows
    assert seen["triggers"].keys() == before_triggers.keys() and set(seen["triggers"].values()) == {"D"}
    db.rollback()

    db.expire_all()
    assert _row_counts(db, org_ids) == before_rows
    assert _trigger_states(db) == before_triggers
    db.rollback()
    _assert_append_only_enforced(db)


def test_study_accounts_are_pseudonymous(db, study):
    allowed = {"HR Lead"} | {n for d in STUDY_DEPARTMENTS for n in (d[2], d[3])}
    for code in ("s01", "s02"):
        users = db.execute(select(User).where(User.org_id == study[f"org_{code}"])).scalars().all()
        assert len(users) == 11
        for u in users:
            assert u.name in allowed, u.name
            assert re.fullmatch(rf"[a-z]+(\.[a-z]+)?@{code}\.study\.example", u.email), u.email


def test_session_count_is_bounded(db, ids):
    for bad in (0, MAX_SESSIONS + 1):
        with pytest.raises(ValueError):
            seed_study(db, bad)
