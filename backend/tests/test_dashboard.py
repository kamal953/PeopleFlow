"""Final milestone: HR dashboard and initiative report, checked against the
database records they are computed from."""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import distinct, func, select, update

from app.models import Blocker, Handoff, HandoffEvent, Participation, Review, SkillEvidence, Task
from tests.helpers import OWNER

INITIATIVE = "initiative_a"
H = "handoff_product_onboarding"


def dashboard(call, user="hr_a"):
    return call(user, "GET", "/dashboard/hr")


def report(call, ids, user="hr_a"):
    return call(user, "GET", f"/initiatives/{ids[INITIATIVE]}/report")


def complete_participation(call, db, ids, user_key):
    pid = db.execute(select(Participation.id).where(
        Participation.initiative_id == ids[INITIATIVE], Participation.user_id == ids[user_key])).scalar_one()
    assert call(OWNER, "PATCH", f"/participations/{pid}", {"action": "complete"}).status_code == 200
    return pid


# ---------------------------------------------------------------- access

def test_dashboard_is_hr_only(call):
    for user in (OWNER, "sales_employee", "presales_manager"):
        assert dashboard(call, user).status_code == 403
    r = dashboard(call)
    assert r.status_code == 200
    assert r.json()["label"] == "Sample data"


def test_report_readable_by_hr_owner_and_participants(call, ids):
    for user in ("hr_a", OWNER, "product_employee"):
        r = report(call, ids, user)
        assert r.status_code == 200, user
        assert r.json()["label"] == "Sample data"
    assert report(call, ids, "product_manager").status_code == 403  # not a participant
    assert report(call, ids, "hr_b").status_code == 404
    assert call("hr_a", "GET", f"/initiatives/{ids['initiative_b']}/report").status_code == 404


# ---------------------------------------------------------------- seeded baseline

def test_dashboard_on_seeded_data(call, ids):
    d = dashboard(call).json()
    assert d["initiative_completion"] == {"numerator": 0, "denominator": 1, "rate": 0.0}
    assert [(i["title"], i["health"]["status"]) for i in d["initiatives"]] == [
        ("Improve customer onboarding coordination", "on_track")]
    assert d["tasks"]["total"] == 4 and d["tasks"]["completed"] == 2
    assert d["tasks"]["on_time_completion"] == {"numerator": 2, "denominator": 2, "rate": 1.0}
    assert d["tasks"]["delayed"] == []
    assert (d["handoffs"]["total"], d["handoffs"]["accepted"], d["handoffs"]["pending"]) == (3, 2, [])
    assert (d["handoffs"]["return_events"], d["handoffs"]["unaccepted_with_return"]) == (0, 0)
    assert d["blockers"] == {"total": 0, "resolved": 0, "open": [], "average_resolution_hours": None}
    assert d["participation"]["participating"] == 4 and d["participation"]["completed"] == 0
    assert d["participation"]["feedback_completion"]["rate"] is None  # shown as "n/a"
    assert d["skills_documented"] == {"count": 0, "skills": []}


def test_dashboard_is_org_isolated(call, ids, db):
    complete_participation(call, db, ids, "sales_employee")
    d = dashboard(call, "hr_b").json()
    assert [i["title"] for i in d["initiatives"]] == ["Streamline quarterly planning"]
    assert d["tasks"]["total"] == 0 and d["handoffs"]["total"] == 0
    assert d["participation"]["participating"] == 0 and d["participation"]["completed"] == 0


# ---------------------------------------------------------------- metrics against records

def build_scenario(call, db, ids):
    """Varied activity, partly through the API and partly by adjusting dates."""
    sales_pid = complete_participation(call, db, ids, "sales_employee")
    complete_participation(call, db, ids, "presales_employee")
    evidence = call("sales_employee", "POST", f"/participations/{sales_pid}/reflection", {
        "learned": "l", "wants_to_develop": "w",
        "skills": [{"skill_id": ids["skill_communication"], "task_id": ids["task_sales"]}]}).json()["skills"][0]["id"]
    call("sales_manager", "POST", f"/participations/{sales_pid}/review", {
        "comment": "c", "confirm_evidence_ids": [evidence],
        "skills": [{"skill_id": ids["skill_coordination"], "task_id": ids["task_sales"]}]})

    for _ in range(2):  # returned twice -> stalled
        call("product_employee", "POST", f"/handoffs/{ids[H]}/events", {"action": "submit"})
        call("onboarding_employee", "POST", f"/handoffs/{ids[H]}/events", {"action": "return", "reason": "Missing admin"})

    blocker = call("product_employee", "POST", f"/tasks/{ids['task_product']}/blockers",
                   {"resolver_department_id": ids["dept_presales"], "description": "Need specs"}).json()["id"]
    call("presales_manager", "PATCH", f"/blockers/{blocker}", {"action": "resolve", "resolution_note": "Sent"})

    yesterday = date.today() - timedelta(days=1)
    resolved_at = db.execute(select(Blocker.resolved_at).where(Blocker.id == blocker)).scalar_one()
    db.execute(update(Blocker).where(Blocker.id == blocker).values(created_at=resolved_at - timedelta(hours=3)))
    db.execute(update(Task).where(Task.id == ids["task_presales"]).values(completed_at=datetime.now(timezone.utc)))
    db.execute(update(Task).where(Task.id == ids["task_product"]).values(due_date=yesterday))
    db.execute(update(Handoff).where(Handoff.id == ids[H]).values(due_date=yesterday))
    db.commit()

    second = call("hr_a", "POST", "/initiatives", {
        "title": "Second", "objective": "o", "success_measure": "s", "owner_id": ids["sales_manager"],
        "due_date": "2099-01-01", "department_ids": [ids["dept_sales"]]}).json()["id"]
    call("sales_manager", "PATCH", f"/initiatives/{second}", {"action": "complete", "outcome_note": "Done"})


def test_dashboard_metrics_match_records(call, db, ids):
    build_scenario(call, db, ids)
    d = dashboard(call).json()
    org = ids["org_a"]

    assert d["initiative_completion"] == {"numerator": 1, "denominator": 2, "rate": 0.5}
    assert {i["title"]: i["health"]["status"] for i in d["initiatives"]} == {
        "Improve customer onboarding coordination": "stalled", "Second": "on_track"}

    # Tasks: Pre-sales was completed late, Product is overdue with nothing to wait for.
    assert d["tasks"]["on_time_completion"] == {"numerator": 1, "denominator": 2, "rate": 0.5}
    assert [t["id"] for t in d["tasks"]["delayed"]] == [ids["task_product"]]

    # Handoffs, compared with handoff_events rows.
    returns = db.execute(select(func.count()).select_from(HandoffEvent).where(
        HandoffEvent.org_id == org, HandoffEvent.action == "return")).scalar_one()
    assert d["handoffs"]["return_events"] == returns == 2
    assert d["handoffs"]["unaccepted_with_return"] == 1
    assert [h["id"] for h in d["handoffs"]["pending"]] == [ids[H]]
    assert [s["handoff"]["id"] for s in d["handoffs"]["stalled"]] == [ids[H]]

    # Blockers: one resolved after exactly three hours.
    assert d["blockers"]["resolved"] == 1 and d["blockers"]["open"] == []
    assert d["blockers"]["average_resolution_hours"] == 3.0

    # Participation and feedback, compared with participation and review rows.
    participating = db.execute(select(func.count()).select_from(Participation).where(
        Participation.org_id == org, Participation.status.in_(("accepted", "completed")))).scalar_one()
    completed = db.execute(select(func.count()).select_from(Participation).where(
        Participation.org_id == org, Participation.status == "completed")).scalar_one()
    reviewed = db.execute(select(func.count()).select_from(Review).where(Review.org_id == org)).scalar_one()
    assert d["participation"]["participating"] == participating == 4
    assert d["participation"]["feedback_completion"] == {
        "numerator": reviewed, "denominator": completed, "rate": 0.5}

    # Skills: distinct manager-confirmed skills.
    confirmed = db.execute(select(func.count(distinct(SkillEvidence.skill_id))).where(
        SkillEvidence.org_id == org, SkillEvidence.source == "manager_confirmed")).scalar_one()
    assert d["skills_documented"]["count"] == confirmed == 2
    assert [s["name"] for s in d["skills_documented"]["skills"]] == [
        "Cross-team coordination", "Stakeholder communication"]

    # Org B still sees none of it.
    assert dashboard(call, "hr_b").json()["skills_documented"]["count"] == 0


def test_report_combines_operational_and_development_outcomes(call, db, ids):
    build_scenario(call, db, ids)
    r = report(call, ids, OWNER).json()
    assert r["initiative"]["title"] == "Improve customer onboarding coordination"
    assert r["health"]["status"] == "stalled"
    assert r["tasks"]["on_time_completion"]["rate"] == 0.5
    assert r["handoffs"]["return_events"] == 2
    assert r["blockers"]["average_resolution_hours"] == 3.0
    assert r["participation"]["participating"] == 4
    assert r["participation"]["feedback_completion"] == {"numerator": 1, "denominator": 2, "rate": 0.5}
    assert r["skills_documented"]["count"] == 2  # only this initiative's evidence
    statuses = {rec["participation"]["user"]["id"]: rec["review_status"] for rec in r["development"]}
    assert statuses[ids["sales_employee"]] == "reviewed"
    assert statuses[ids["presales_employee"]] == "not reviewed"
    # The second initiative has no development evidence.
    second = next(i for i in dashboard(call).json()["initiatives"] if i["title"] == "Second")
    other = call("hr_a", "GET", f"/initiatives/{second['id']}/report").json()
    assert other["skills_documented"]["count"] == 0 and other["development"] == []
