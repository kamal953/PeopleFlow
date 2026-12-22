"""Phase 0: the scenario seed plants problems with known causes; the existing
health and dashboard logic must report exactly those problems."""

import uuid

import pytest
from sqlalchemy import func, select

from app.auth import create_token
from app.db import SessionLocal
from app.models import Organization, Participation
from app.seed_scenarios import seed_scenarios

TITLES = {
    "s1": "Warehouse go-live: Client Alpha",
    "s2": "Marketplace integration rollout",
    "s3": "Courier integration rollout",
    "s4": "Warehouse go-live: Client Beta",
    "s5": "Improve dispatch SLA reporting",
}


@pytest.fixture
def sc(ids):
    """Scenario ids (Organization C), added after the normal per-test seed."""
    with SessionLocal() as session:
        result = seed_scenarios(session)
        session.commit()
    return result


@pytest.fixture
def call_c(client, sc):
    def make(user_key, method, path, json=None):
        headers = {"Authorization": f"Bearer {create_token(sc[user_key], sc['org_c'])}"}
        if method.upper() != "GET":
            headers["Idempotency-Key"] = uuid.uuid4().hex
        return client.request(method, f"/api/v1{path}", json=json, headers=headers)

    return make


def dashboard_c(call_c):
    r = call_c("hr_c", "GET", "/dashboard/hr")
    assert r.status_code == 200, r.text
    return r.json()


def test_scenarios_leave_v1_seed_alone(db, sc):
    names = set(db.execute(select(Organization.name)).scalars())
    assert names == {"Organization A", "Organization B", "Organization C"}


def test_each_planted_problem_gets_the_expected_health(call_c, sc):
    d = dashboard_c(call_c)
    assert d["label"] == "Sample data"
    assert {i["title"]: i["health"]["status"] for i in d["initiatives"]} == {
        TITLES["s1"]: "stalled",
        TITLES["s2"]: "stalled",
        TITLES["s3"]: "at_risk",
        TITLES["s4"]: "at_risk",
        TITLES["s5"]: "on_track",  # no real delay
    }


def test_stalled_handoffs_match_their_known_causes(call_c, sc):
    stalled = {s["handoff"]["id"]: s["reason"] for s in dashboard_c(call_c)["handoffs"]["stalled"]}
    assert set(stalled) == {sc["handoff_s1_1_c"], sc["handoff_s2_0_c"]}
    assert "returned 2 times" in stalled[sc["handoff_s1_1_c"]]
    assert "overdue and its successor task is overdue" in stalled[sc["handoff_s2_0_c"]]


def test_returns_and_overdue_handoffs(call_c, sc):
    d = dashboard_c(call_c)["handoffs"]
    assert d["return_events"] == 2 and d["unaccepted_with_return"] == 1
    assert [h["id"] for h in d["pending"]] == [sc["handoff_s2_0_c"]]  # the only unaccepted, past due handoff
    detail = call_c("hr_c", "GET", f"/initiatives/{sc['initiative_s1_c']}").json()
    returned = next(h for h in detail["handoffs"] if h["id"] == sc["handoff_s1_1_c"])
    assert [e["action"] for e in returned["events"]] == ["submit", "return", "submit", "return"]
    assert "API credentials" in returned["events"][1]["reason"]


def test_two_initiatives_wait_on_the_same_department(call_c, sc):
    blockers = dashboard_c(call_c)["blockers"]
    assert [b["resolver_department"]["id"] for b in blockers["open"]] == [sc["dept_integration_c"]] * 2
    assert {b["initiative"]["id"] for b in blockers["open"]} == {sc["initiative_s3_c"], sc["initiative_s4_c"]}
    assert blockers["resolved"] == 1 and blockers["average_resolution_hours"] == 5.0


def test_initiative_without_delay_has_no_findings(call_c, sc):
    health = call_c("hr_c", "GET", f"/initiatives/{sc['initiative_s5_c']}").json()["health"]
    assert health == {"status": "on_track", "reasons": []}
    assert dashboard_c(call_c)["tasks"]["delayed"] == []  # every overdue task is waiting on a handoff


def test_committed_hours_are_a_recorded_fact(db, sc):
    hours = db.execute(
        select(func.sum(Participation.hours_per_week)).where(
            Participation.user_id == sc["integration_employee_c"], Participation.status == "accepted"
        )
    ).scalar_one()
    assert float(hours) == 18.0  # three initiatives x 6 hours: a fact, not an "overload" verdict


def test_scenario_organization_is_isolated(call, call_c, ids, sc):
    assert call("hr_a", "GET", f"/initiatives/{sc['initiative_s1_c']}").status_code == 404
    assert call_c("hr_c", "GET", f"/initiatives/{ids['initiative_a']}").status_code == 404
    titles = {i["title"] for i in call("hr_a", "GET", "/dashboard/hr").json()["initiatives"]}
    assert titles.isdisjoint(TITLES.values())
