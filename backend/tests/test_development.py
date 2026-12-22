"""Final milestone: reflections, reviews, skill evidence and their privacy."""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.models import Participation, Reflection, Review, SkillEvidence
from tests.helpers import OWNER, task_action

INITIATIVE = "initiative_a"


def pid_of(db, ids, user_key):
    return db.execute(
        select(Participation.id).where(
            Participation.initiative_id == ids[INITIATIVE], Participation.user_id == ids[user_key]
        )
    ).scalar_one()


def complete_participation(call, db, ids, user_key):
    pid = pid_of(db, ids, user_key)
    r = call(OWNER, "PATCH", f"/participations/{pid}", {"action": "complete"})
    assert r.status_code == 200, r.text
    return pid


def reflect(call, user, pid, key="random", **extra):
    body = {"learned": "Writing clear handoff criteria", "wants_to_develop": "Facilitation", **extra}
    return call(user, "POST", f"/participations/{pid}/reflection", body, key=key)


def review(call, user, pid, **extra):
    return call(user, "POST", f"/participations/{pid}/review", {"comment": "Clear, timely handoffs", **extra})


def claim(ids, skill, task):
    return {"skill_id": ids[skill], "task_id": ids[task]}


def count(db, model, **filters):
    return db.execute(
        select(func.count()).select_from(model).filter_by(**filters)
    ).scalar_one()


@pytest.fixture
def sales_pid(call, db, ids):
    """Sam (sales_employee) has a completed task, so the owner can complete them."""
    return complete_participation(call, db, ids, "sales_employee")


# ---------------------------------------------------------------- reflection

def test_participant_submits_reflection_with_self_reported_evidence(call, ids, sales_pid):
    r = reflect(call, "sales_employee", sales_pid, skills=[claim(ids, "skill_communication", "task_sales")] * 2)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["reflection"]["learned"] == "Writing clear handoff criteria"
    assert body["reflection_submitted"] is True
    assert body["review_status"] == "not reviewed"
    assert body["review"] is None
    assert [(s["skill"]["name"], s["task"]["id"], s["source"]) for s in body["skills"]] == [
        ("Stakeholder communication", ids["task_sales"], "self_reported")
    ]  # duplicate claims collapse
    assert [t["id"] for t in body["completed_tasks"]] == [ids["task_sales"]]


@pytest.mark.parametrize("user", ["presales_employee", OWNER, "hr_a", "sales_manager"])
def test_only_participant_can_reflect(call, sales_pid, user):
    assert reflect(call, user, sales_pid).status_code == 403


def test_reflection_requires_completed_participation(call, db, ids):
    pid = pid_of(db, ids, "presales_employee")  # accepted, not completed
    assert reflect(call, "presales_employee", pid).status_code == 409


def test_reflection_only_once(call, sales_pid):
    assert reflect(call, "sales_employee", sales_pid).status_code == 201
    assert reflect(call, "sales_employee", sales_pid).status_code == 409


def test_reflection_requires_text(call, sales_pid):
    assert reflect(call, "sales_employee", sales_pid, learned="   ").status_code == 422
    assert reflect(call, "sales_employee", sales_pid, wants_to_develop="").status_code == 422


def test_reflection_cross_org_is_404(call, sales_pid):
    assert reflect(call, "hr_b", sales_pid).status_code == 404


def test_reflection_replay_returns_saved_response(call, db, sales_pid):
    first = reflect(call, "sales_employee", sales_pid, key="reflect-1")
    replay = reflect(call, "sales_employee", sales_pid, key="reflect-1")
    assert first.status_code == replay.status_code == 201
    assert first.json() == replay.json()
    assert count(db, Reflection, participation_id=sales_pid) == 1
    assert reflect(call, "sales_employee", sales_pid, key="reflect-1", learned="Other").status_code == 422


# ---------------------------------------------------------------- skill evidence validation

def test_evidence_must_use_participants_own_completed_task(call, db, ids):
    # Sam gets a second task (not completed) while still an accepted participant.
    body = {"title": "Follow-up", "department_id": ids["dept_sales"], "assignee_id": ids["sales_employee"],
            "due_date": (date.today() + timedelta(days=5)).isoformat()}
    open_task = call(OWNER, "POST", f"/initiatives/{ids[INITIATIVE]}/tasks", body).json()["id"]
    sales_pid = complete_participation(call, db, ids, "sales_employee")
    # Another participant's completed task.
    assert reflect(call, "sales_employee", sales_pid,
                   skills=[claim(ids, "skill_communication", "task_presales")]).status_code == 422
    # The participant's own task that is not completed.
    assert reflect(call, "sales_employee", sales_pid,
                   skills=[{"skill_id": ids["skill_communication"], "task_id": open_task}]).status_code == 422
    # Nothing was written by the refused requests.
    assert count(db, Reflection, participation_id=sales_pid) == 0
    assert count(db, SkillEvidence, participation_id=sales_pid) == 0


def test_evidence_task_must_belong_to_same_initiative(call, ids, sales_pid):
    # A completed task of Sam's in a second initiative.
    other = call("hr_a", "POST", "/initiatives", {
        "title": "Second", "objective": "o", "success_measure": "s", "owner_id": ids["sales_manager"],
        "due_date": "2099-01-01", "department_ids": [ids["dept_sales"]]}).json()["id"]
    pid = call("sales_manager", "POST", f"/initiatives/{other}/participations",
               {"user_id": ids["sales_employee"], "role_title": "Member", "hours_per_week": 1}).json()["id"]
    assert call("sales_employee", "PATCH", f"/participations/{pid}", {"action": "accept"}).status_code == 200
    task = call("sales_manager", "POST", f"/initiatives/{other}/tasks", {
        "title": "Elsewhere", "department_id": ids["dept_sales"], "assignee_id": ids["sales_employee"],
        "due_date": "2099-01-01"}).json()["id"]
    assert task_action(call, "sales_employee", task, "start").status_code == 200
    assert task_action(call, "sales_employee", task, "complete").status_code == 200
    r = reflect(call, "sales_employee", sales_pid, skills=[{"skill_id": ids["skill_communication"], "task_id": task}])
    assert r.status_code == 422


def test_evidence_skill_must_exist_in_org(call, ids, sales_pid):
    assert reflect(call, "sales_employee", sales_pid,
                   skills=[claim(ids, "skill_planning_b", "task_sales")]).status_code == 422
    assert reflect(call, "sales_employee", sales_pid,
                   skills=[{"skill_id": 999999, "task_id": ids["task_sales"]}]).status_code == 422


# ---------------------------------------------------------------- review

def test_manager_reviews_and_confirms_evidence(call, db, ids, sales_pid):
    r = reflect(call, "sales_employee", sales_pid, skills=[claim(ids, "skill_communication", "task_sales")])
    evidence_id = r.json()["skills"][0]["id"]
    r = review(call, "sales_manager", sales_pid, confirm_evidence_ids=[evidence_id],
               skills=[claim(ids, "skill_coordination", "task_sales")])
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["review_status"] == "reviewed"
    assert body["review"]["comment"] == "Clear, timely handoffs"
    assert body["review"]["reviewer"]["id"] == ids["sales_manager"]
    skills = {s["skill"]["name"]: s for s in body["skills"]}
    assert set(skills) == {"Stakeholder communication", "Cross-team coordination"}
    for s in skills.values():
        assert s["source"] == "manager_confirmed"
        assert s["confirmed_by"]["id"] == ids["sales_manager"]


def test_review_claim_matching_self_report_confirms_it_without_duplicate(call, db, ids, sales_pid):
    reflect(call, "sales_employee", sales_pid, skills=[claim(ids, "skill_communication", "task_sales")])
    assert review(call, "sales_manager", sales_pid,
                  skills=[claim(ids, "skill_communication", "task_sales")]).status_code == 201
    rows = db.execute(select(SkillEvidence.source).where(SkillEvidence.participation_id == sales_pid)).scalars().all()
    assert rows == ["manager_confirmed"]


@pytest.mark.parametrize("user", ["presales_manager", "sales_employee", "presales_employee", "hr_a", OWNER])
def test_only_employees_manager_can_review(call, db, sales_pid, user):
    # Includes another employee trying to review a colleague's contribution.
    assert review(call, user, sales_pid).status_code == 403
    assert count(db, Review, participation_id=sales_pid) == 0


def test_review_requires_completed_participation(call, db, ids):
    pid = pid_of(db, ids, "presales_employee")
    assert review(call, "presales_manager", pid).status_code == 409


def test_review_only_once_and_needs_comment(call, sales_pid):
    assert review(call, "sales_manager", sales_pid, comment="  ").status_code == 422
    assert review(call, "sales_manager", sales_pid).status_code == 201
    assert review(call, "sales_manager", sales_pid).status_code == 409


def test_review_cannot_confirm_another_participations_evidence(call, db, ids, sales_pid):
    presales_pid = complete_participation(call, db, ids, "presales_employee")
    other = reflect(call, "presales_employee", presales_pid,
                    skills=[claim(ids, "skill_requirements", "task_presales")]).json()["skills"][0]["id"]
    assert review(call, "sales_manager", sales_pid, confirm_evidence_ids=[other]).status_code == 422
    assert count(db, Review, participation_id=sales_pid) == 0


def test_review_cross_org_is_404(call, sales_pid):
    assert review(call, "hr_b", sales_pid).status_code == 404


# ---------------------------------------------------------------- privacy

def _record(records, user_id):
    return next(r for r in records if r["participation"]["user"]["id"] == user_id)


def test_report_shows_text_only_to_employee_manager_and_hr(call, db, ids, sales_pid):
    reflect(call, "sales_employee", sales_pid, skills=[claim(ids, "skill_communication", "task_sales")])
    review(call, "sales_manager", sales_pid)
    report = lambda user: call(user, "GET", f"/initiatives/{ids[INITIATIVE]}/report")  # noqa: E731

    for user in ("hr_a", "sales_employee"):
        rec = _record(report(user).json()["development"], ids["sales_employee"])
        assert rec["text_visible"] is True
        assert rec["reflection"]["learned"] and rec["review"]["comment"]

    for user in (OWNER, "presales_employee"):  # may read the report, but not the text
        rec = _record(report(user).json()["development"], ids["sales_employee"])
        assert rec["text_visible"] is False
        assert rec["reflection"] is None and rec["review"] is None
        assert rec["reflection_submitted"] is True and rec["review_status"] == "reviewed"
        assert [s["skill"]["name"] for s in rec["skills"]] == ["Stakeholder communication"]

    # The employee does not see a colleague's text either.
    presales_pid = complete_participation(call, db, ids, "presales_employee")
    reflect(call, "presales_employee", presales_pid)
    rec = _record(report("sales_employee").json()["development"], ids["presales_employee"])
    assert rec["reflection"] is None and rec["text_visible"] is False


def test_my_work_development_and_team_development(call, ids, sales_pid):
    reflect(call, "sales_employee", sales_pid)
    mine = call("sales_employee", "GET", "/me/work").json()
    assert [r["participation"]["id"] for r in mine["development"]] == [sales_pid]
    assert mine["development"][0]["reflection"]["learned"]
    assert call("presales_employee", "GET", "/me/work").json()["development"] == []

    team = call("sales_manager", "GET", "/me/work").json()["team_development"]
    assert [r["participation"]["id"] for r in team] == [sales_pid]
    assert team[0]["reflection"]["wants_to_develop"] == "Facilitation"  # manager may read it
    assert team[0]["review_status"] == "not reviewed"
    assert call("presales_manager", "GET", "/me/work").json()["team_development"] == []
    assert call("hr_b", "GET", "/me/work").json()["team_development"] == []


def test_declined_and_nominated_never_appear_in_development_records(call, ids):
    declined = call("hr_a", "POST", f"/initiatives/{ids[INITIATIVE]}/participations",
                    {"user_id": ids["product_manager"], "role_title": "Advisor", "hours_per_week": 1}).json()["id"]
    call("product_manager", "PATCH", f"/participations/{declined}", {"action": "decline", "decline_reason": "Busy"})
    call("hr_a", "POST", f"/initiatives/{ids[INITIATIVE]}/participations",
         {"user_id": ids["sales_manager"], "role_title": "Advisor", "hours_per_week": 1})
    records = call("hr_a", "GET", f"/initiatives/{ids[INITIATIVE]}/report").json()["development"]
    assert {r["participation"]["status"] for r in records} == {"accepted"}
    assert ids["product_manager"] not in {r["participation"]["user"]["id"] for r in records}
    assert ids["sales_manager"] not in {r["participation"]["user"]["id"] for r in records}


def test_records_carry_no_scores_or_ratings(call, ids, sales_pid):
    reflect(call, "sales_employee", sales_pid)
    review(call, "sales_manager", sales_pid)
    rec = call("hr_a", "GET", "/me/work").json()  # HR's own work has no records
    assert rec["development"] == []
    report = call("hr_a", "GET", f"/initiatives/{ids[INITIATIVE]}/report").json()
    text = str(report).lower()
    assert not any(word in text for word in ("score", "rating", "rank"))
