"""Phase 0, rebuilt in Phase 1 (D8): the scenario seed plants problems with
known causes in initiatives built from templates; the existing health and
dashboard logic must report exactly those problems."""

from sqlalchemy import and_, exists, func, select

from app.models import Initiative, Organization, Participation, Task

TITLES = {
    "s1": "Warehouse go-live: Client Alpha",
    "s2": "Marketplace integration rollout",
    "s3": "Courier integration rollout",
    "s4": "Warehouse go-live: Client Beta",
    "s5": "Improve dispatch SLA reporting",
}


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
    assert set(stalled) == {sc["handoff_s1_2_3_c"], sc["handoff_s2_2_3_c"]}
    assert "returned 2 times" in stalled[sc["handoff_s1_2_3_c"]]
    assert "overdue and its successor task is overdue" in stalled[sc["handoff_s2_2_3_c"]]


def test_returns_and_overdue_handoffs(call_c, sc):
    d = dashboard_c(call_c)["handoffs"]
    assert d["return_events"] == 2 and d["unaccepted_with_return"] == 1
    assert [h["id"] for h in d["pending"]] == [sc["handoff_s2_2_3_c"]]  # the only unaccepted, past due handoff
    detail = call_c("hr_c", "GET", f"/initiatives/{sc['initiative_s1_c']}").json()
    returned = next(h for h in detail["handoffs"] if h["id"] == sc["handoff_s1_2_3_c"])
    assert [e["action"] for e in returned["events"]] == ["submit", "return", "submit", "return"]
    assert "API credentials" in returned["events"][1]["reason"]
    # The returned handoff runs Implementation -> Integration (template link 2 -> 3).
    assert (returned["giver_task"]["id"], returned["receiver_task"]["id"]) == (sc["task_s1_2_c"], sc["task_s1_3_c"])


def test_two_initiatives_wait_on_the_same_department(call_c, sc):
    blockers = dashboard_c(call_c)["blockers"]
    assert [b["resolver_department"]["id"] for b in blockers["open"]] == [sc["dept_integration_c"]] * 2
    assert {b["initiative"]["id"] for b in blockers["open"]} == {sc["initiative_s3_c"], sc["initiative_s4_c"]}
    assert {b["id"] for b in blockers["open"]} == {sc["blocker_s3_3_c"], sc["blocker_s4_5_c"]}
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
    assert float(hours) == 30.0  # five initiatives x 6 hours: a fact, not an "overload" verdict


def test_every_accepted_participation_has_an_assigned_task(db, sc):
    """Committed hours come only from real participation rows, each backed by work."""
    has_task = exists().where(
        Task.org_id == Participation.org_id,
        Task.initiative_id == Participation.initiative_id,
        Task.assignee_id == Participation.user_id,
    )
    accepted = and_(Participation.org_id == sc["org_c"], Participation.status == "accepted")
    total = db.execute(select(func.count()).select_from(Participation).where(accepted)).scalar_one()
    without_task = db.execute(
        select(func.count()).select_from(Participation).where(accepted, ~has_task)
    ).scalar_one()
    assert total == 21 and without_task == 0  # 5 + 4 + 4 + 5 + 3 departments


def test_scenarios_are_built_from_templates(db, sc, call_c):
    initiatives = db.execute(select(Initiative).where(Initiative.org_id == sc["org_c"])).scalars().all()
    assert len(initiatives) == 5 and all(i.template_version_id is not None for i in initiatives)
    untemplated = db.execute(
        select(func.count()).select_from(Task).where(Task.org_id == sc["org_c"], Task.template_task_id.is_(None))
    ).scalar_one()
    assert untemplated == 0
    detail = call_c("hr_c", "GET", f"/initiatives/{sc['initiative_s1_c']}").json()
    assert detail["template"] == {"name": "Warehouse onboarding and go-live", "version": 1}
    assert {(p["predecessor_task_id"], p["successor_task_id"]): p["status"] for p in detail["planned_links"]} == {
        (sc["task_s1_1_c"], sc["task_s1_2_c"]): "created",
        (sc["task_s1_2_c"], sc["task_s1_3_c"]): "created",
        (sc["task_s1_2_c"], sc["task_s1_5_c"]): "created",
        (sc["task_s1_3_c"], sc["task_s1_4_c"]): "created",
    }


def test_scenario_organization_is_isolated(call, call_c, ids, sc):
    assert call("hr_a", "GET", f"/initiatives/{sc['initiative_s1_c']}").status_code == 404
    assert call_c("hr_c", "GET", f"/initiatives/{ids['initiative_a']}").status_code == 404
    titles = {i["title"] for i in call("hr_a", "GET", "/dashboard/hr").json()["initiatives"]}
    assert titles.isdisjoint(TITLES.values())
