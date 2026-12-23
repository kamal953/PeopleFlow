"""Phase 1, slice 1b: portfolio findings (claude.md B4). Organization C's
scenario seed plants the problems; the findings must match those planted
causes and independent queries, and each role must see only what B4 allows."""

import json

from sqlalchemy import func, select, update

from app.models import (
    Blocker,
    Handoff,
    HandoffEvent,
    Initiative,
    Participation,
    Task,
    TemplateDependency,
    User,
)

AM, IMP, INT, WHO, TRN = (
    "Account Management", "Implementation", "Integration", "Warehouse Operations", "Training"
)
MANAGERS = {"accountmgmt": AM, "implementation": IMP, "integration": INT, "warehouseops": WHO, "training": TRN}
TITLE = {
    "s1": "Warehouse go-live: Client Alpha",
    "s2": "Marketplace integration rollout",
    "s3": "Courier integration rollout",
    "s4": "Warehouse go-live: Client Beta",
    "s5": "Improve dispatch SLA reporting",
}


def portfolio(call_c, user="hr_c"):
    r = call_c(user, "GET", "/portfolio")
    assert r.status_code == 200, r.text
    return r.json()


def dept(sc, slug):
    return {"id": sc[f"dept_{slug}_c"], "name": MANAGERS[slug]}


def initiative(sc, key):
    return {"id": sc[f"initiative_{key}_c"], "title": TITLE[key]}


def counts(finding):
    """(links, steps) of a template-steps finding, as comparable tuples."""
    return (
        [
            (x["from_step"]["position"], x["to_step"]["position"], x["initiatives_created"],
             x["handoffs_returned"], x["return_events"], x["overdue_now"])
            for x in finding["links"]
        ],
        [(s["step"]["position"], s["tasks_overdue_now"], s["tasks_completed_late"]) for s in finding["steps"]],
    )


# ---------------------------------------------------------------- HR view

def test_hr_findings_match_the_planted_scenarios(call_c, sc):
    p = portfolio(call_c)
    assert (p["label"], p["view"]) == ("Sample data", "hr")
    # Two initiatives wait on Integration (shared).
    assert p["waiting_on_departments"] == [{
        "department": dept(sc, "integration"),
        "open_blockers": 2, "initiatives": 2, "shared": True,
        "blockers": [
            {"blocker_id": sc["blocker_s3_3_c"],
             "initiative": initiative(sc, "s3"), "task": {"id": sc["task_s3_3_c"], "title": "Test on live orders"},
             "task_department": dept(sc, "warehouseops"), "task_status": "blocked", "days_open": 4},
            {"blocker_id": sc["blocker_s4_5_c"],
             "initiative": initiative(sc, "s4"), "task": {"id": sc["task_s4_5_c"], "title": "Prepare go-live training"},
             "task_department": dept(sc, "training"), "task_status": "blocked", "days_open": 3},
        ],
    }]
    # Implementation -> Integration: two return events on one handoff (Client Alpha).
    assert p["repeated_returns"] == [{
        "giver_department": dept(sc, "implementation"), "receiver_department": dept(sc, "integration"),
        "return_events": 2, "handoffs_returned": 1, "handoffs_unaccepted": 1, "initiatives": [initiative(sc, "s1")],
    }]
    # The only overdue handoff is the marketplace rollout's, and its successor is overdue too.
    assert p["overdue_handoffs"] == [{
        "handoff_id": sc["handoff_s2_2_3_c"],
        "initiative": initiative(sc, "s2"),
        "giver_department": dept(sc, "integration"),
        "giver_task": {"id": sc["task_s2_2_c"], "title": "Build order and label sync"},
        "receiver_department": dept(sc, "warehouseops"),
        "receiver_task": {"id": sc["task_s2_3_c"], "title": "Test on live orders"},
        "days_overdue": 5, "successor_overdue": True,
    }]


def test_template_step_counts(call_c, sc):
    findings = portfolio(call_c)["template_steps"]
    # Fulfilment improvement is used by one active initiative only, so it is not listed.
    assert [(f["template"], f["version"]) for f in findings] == [
        ("Marketplace or courier integration rollout", 1), ("Warehouse onboarding and go-live", 1)]
    integration, warehouse = findings
    assert integration["initiatives"] == [initiative(sc, "s3"), initiative(sc, "s2")]  # alphabetical
    assert counts(integration) == (
        [(1, 2, 2, 0, 0, 0), (2, 3, 2, 0, 0, 1), (3, 4, 2, 0, 0, 0)],
        [(1, 0, 0), (2, 0, 0), (3, 1, 0), (4, 0, 0)],
    )
    assert warehouse["initiatives"] == [initiative(sc, "s1"), initiative(sc, "s4")]
    assert counts(warehouse) == (
        [(1, 2, 2, 0, 0, 0), (2, 3, 2, 1, 2, 0), (2, 5, 2, 0, 0, 0), (3, 4, 2, 0, 0, 0)],
        [(1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0), (5, 0, 0)],
    )


def test_step_counts_follow_the_records(call_c, sc, db):
    # The marketplace "Test on live orders" task (due two days ago) is completed today.
    db.execute(update(Task).where(Task.id == sc["task_s2_3_c"]).values(status="completed", completed_at=func.now()))
    db.commit()
    integration = portfolio(call_c)["template_steps"][0]
    assert counts(integration)[1][2] == (3, 0, 1)  # no longer overdue; completed after its due date


def test_committed_hours_match_an_independent_sum(call_c, sc, db):
    rows = portfolio(call_c)["committed_hours"]
    # Sorted by name, never by hours.
    assert [r["person"]["name"] for r in rows] == ["Arjun Mehta", "Ishita Rao", "Meera Joshi", "Rohan Das", "Vikram Nair"]
    expected = dict(db.execute(
        select(Participation.user_id, func.sum(Participation.hours_per_week))
        .join(Initiative, Initiative.id == Participation.initiative_id)
        .where(Participation.org_id == sc["org_c"], Participation.status == "accepted", Initiative.status == "active")
        .group_by(Participation.user_id)
    ).all())
    assert {r["person"]["id"]: r["hours_per_week"] for r in rows} == {k: float(v) for k, v in expected.items()}
    vikram = rows[-1]
    assert (vikram["hours_per_week"], vikram["department"]["name"]) == (30.0, INT)
    assert [i["initiative"]["title"] for i in vikram["initiatives"]] == sorted(TITLE.values())
    assert all(i["hours_per_week"] == 6.0 for i in vikram["initiatives"])


def test_only_accepted_participations_count(call_c, sc, db):
    db.execute(
        update(Participation)
        .where(Participation.user_id == sc["integration_employee_c"], Participation.initiative_id == sc["initiative_s5_c"])
        .values(status="completed")
    )
    db.commit()
    hours = {r["person"]["name"]: r["hours_per_week"] for r in portfolio(call_c)["committed_hours"]}
    assert hours["Vikram Nair"] == 24.0


def test_completed_initiatives_are_excluded(call_c, sc):
    r = call_c("implementation_manager_c", "PATCH", f"/initiatives/{sc['initiative_s4_c']}",
               {"action": "complete", "outcome_note": "The client paused the go-live."})
    assert r.status_code == 200, r.text
    p = portfolio(call_c)
    [integration] = p["waiting_on_departments"]
    assert (integration["open_blockers"], integration["initiatives"], integration["shared"]) == (1, 1, False)
    assert [f["template"] for f in p["template_steps"]] == ["Marketplace or courier integration rollout"]
    hours = {x["person"]["name"]: x["hours_per_week"] for x in p["committed_hours"]}
    assert (hours["Vikram Nair"], hours["Arjun Mehta"]) == (24.0, 3.0)
    assert TITLE["s4"] not in json.dumps(p)


def test_findings_are_alphabetical_never_ranked_by_size(call_c, sc):
    # A new open blocker for Account Management: one blocker against Integration's two.
    r = call_c("implementation_employee_c", "POST", f"/tasks/{sc['task_s1_2_c']}/blockers",
               {"resolver_department_id": sc["dept_accountmgmt_c"], "description": "Need the signed site list."})
    assert r.status_code == 201, r.text
    waiting = portfolio(call_c)["waiting_on_departments"]
    assert [(w["department"]["name"], w["open_blockers"], w["shared"]) for w in waiting] == [(AM, 1, False), (INT, 2, True)]


# ---------------------------------------------------------------- manager view

def test_integration_manager_sees_integration_items(call_c, sc):
    p = portfolio(call_c, "integration_manager_c")
    assert (p["label"], p["view"], p["department"]) == ("Sample data", "manager", dept(sc, "integration"))
    assert p["waiting_on_you_summary"] == {"open_blockers": 2, "initiatives": 2, "shared": True}
    # The department only resolves these blockers: no task titles.
    assert p["waiting_on_you"] == [
        {"blocker_id": sc["blocker_s3_3_c"], "initiative": initiative(sc, "s3"), "task_department": dept(sc, "warehouseops"),
         "task_status": "blocked", "days_open": 4},
        {"blocker_id": sc["blocker_s4_5_c"], "initiative": initiative(sc, "s4"), "task_department": dept(sc, "training"),
         "task_status": "blocked", "days_open": 3},
    ]
    assert p["your_tasks_waiting"] == []
    assert p["return_pairs"] == [{
        "giver_department": dept(sc, "implementation"), "receiver_department": dept(sc, "integration"),
        "return_events": 2, "handoffs_returned": 1, "handoffs_unaccepted": 1,
    }]
    assert p["overdue_handoffs"] == [{
        "handoff_id": sc["handoff_s2_2_3_c"], "initiative": initiative(sc, "s2"), "side": "giver",
        "your_task": {"id": sc["task_s2_2_c"], "title": "Build order and label sync"},
        "other_department": dept(sc, "warehouseops"), "days_overdue": 5, "successor_overdue": True,
    }]
    assert [x["person"]["name"] for x in p["committed_hours"]] == ["Vikram Nair"]  # direct reports only
    assert "template_steps" not in p  # HR only


def test_a_department_sees_its_own_task_titles_only(call_c, sc):
    p = portfolio(call_c, "warehouseops_manager_c")
    assert p["your_tasks_waiting"] == [{
        "blocker_id": sc["blocker_s3_3_c"],
        "initiative": initiative(sc, "s3"), "task": {"id": sc["task_s3_3_c"], "title": "Test on live orders"},
        "task_status": "blocked", "resolver_department": dept(sc, "integration"), "days_open": 4,
    }]
    assert p["waiting_on_you"] == []
    assert p["waiting_on_you_summary"] == {"open_blockers": 0, "initiatives": 0, "shared": False}
    assert p["overdue_handoffs"] == [{
        "handoff_id": sc["handoff_s2_2_3_c"], "initiative": initiative(sc, "s2"), "side": "receiver",
        "your_task": {"id": sc["task_s2_3_c"], "title": "Test on live orders"},
        "other_department": dept(sc, "integration"), "days_overdue": 5, "successor_overdue": True,
    }]
    assert p["return_pairs"] == []
    assert "Build order and label sync" not in json.dumps(p)  # the other side's task


def test_training_manager_does_not_see_the_implementation_integration_pair(call_c, sc):
    p = portfolio(call_c, "training_manager_c")
    assert (p["return_pairs"], p["overdue_handoffs"], p["waiting_on_you"]) == ([], [], [])
    assert [(y["task"]["title"], y["resolver_department"]["name"]) for y in p["your_tasks_waiting"]] == [
        ("Prepare go-live training", INT)]
    assert [x["person"]["name"] for x in p["committed_hours"]] == ["Rohan Das"]


def test_manager_sees_nothing_that_does_not_involve_their_department(call_c, sc):
    p = portfolio(call_c, "accountmgmt_manager_c")
    assert (p["waiting_on_you"], p["your_tasks_waiting"], p["return_pairs"], p["overdue_handoffs"]) == ([], [], [], [])
    assert p["waiting_on_you_summary"] == {"open_blockers": 0, "initiatives": 0, "shared": False}
    assert [(x["person"]["name"], x["hours_per_week"]) for x in p["committed_hours"]] == [("Arjun Mehta", 6.0)]


def test_manager_responses_carry_no_other_side_titles_people_or_free_text(call_c, sc, db):
    org = sc["org_c"]
    task_rows = db.execute(select(Task.title, Task.department_id).where(Task.org_id == org)).all()
    free_text = [
        *db.execute(select(Handoff.criteria).where(Handoff.org_id == org)).scalars(),
        *db.execute(select(HandoffEvent.reason).where(HandoffEvent.org_id == org, HandoffEvent.reason.is_not(None))).scalars(),
        *db.execute(select(Blocker.description).where(Blocker.org_id == org)).scalars(),
        *db.execute(select(Blocker.resolution_note).where(Blocker.org_id == org, Blocker.resolution_note.is_not(None))).scalars(),
        *db.execute(select(TemplateDependency.criteria).where(TemplateDependency.org_id == org)).scalars(),
        *db.execute(select(Initiative.objective).where(Initiative.org_id == org)).scalars(),
    ]
    people = db.execute(select(User.name, User.manager_id).where(User.org_id == org)).all()
    assert len(free_text) > 10 and len(people) == 11
    for slug in MANAGERS:
        manager_id, dept_id = sc[f"{slug}_manager_c"], sc[f"dept_{slug}_c"]
        text = json.dumps(portfolio(call_c, f"{slug}_manager_c"))
        own_titles = {t for t, d in task_rows if d == dept_id}
        for title in {t for t, d in task_rows if d != dept_id} - own_titles:
            assert title not in text, (slug, title)
        for value in free_text:
            assert value not in text, (slug, value)
        for name, their_manager in people:
            if their_manager != manager_id:
                assert name not in text, (slug, name)
        for key in ("criteria", "reason", "description", "resolution_note", "events", "template_steps",
                    "giver_task", "receiver_task", "task_title"):
            assert f'"{key}"' not in text, (slug, key)


# ---------------------------------------------------------------- access

def test_employees_cannot_view_the_portfolio(call, call_c, sc):
    assert call_c("integration_employee_c", "GET", "/portfolio").status_code == 403
    assert call("sales_employee", "GET", "/portfolio").status_code == 403


def test_portfolio_never_crosses_organizations(call, call_c, sc):
    r = call("hr_a", "GET", "/portfolio")
    assert r.status_code == 200, r.text
    text_a = json.dumps(r.json())
    for value in [*TITLE.values(), "Vikram Nair", "Riley Shah", INT]:
        assert value not in text_a
    # Organization A's own facts are there: its four employees' committed hours.
    assert [x["person"]["name"] for x in r.json()["committed_hours"]] == [
        "Leo Martin", "Priya Shah", "Sam Patel", "Tom Becker"]
    text_c = json.dumps(portfolio(call_c))
    for value in ("Improve customer onboarding coordination", "Sam Patel", "Pre-sales"):
        assert value not in text_c
