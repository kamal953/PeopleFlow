from datetime import date, datetime, timedelta, timezone

from sqlalchemy import update

from app.models import Handoff, Participation, Task
from app.schemas.blockers import BlockerOut, BlockerTaskRef
from app.schemas.common import DepartmentRef, InitiativeRef, PersonRef
from app.schemas.handoffs import HandoffEventOut, HandoffOut, TaskRef
from app.schemas.tasks import TaskOut
from app.services.health import compute_health


# ---------------------------------------------------------------- access

def test_initiative_readable_by_hr_owner_and_participant(call, ids):
    for user in ("hr_a", "onboarding_manager", "product_employee"):
        r = call(user, "GET", f"/initiatives/{ids['initiative_a']}")
        assert r.status_code == 200, (user, r.text)
    body = r.json()
    assert body["title"] == "Improve customer onboarding coordination"
    assert [t["title"] for t in body["tasks"]][:2] == ["Share signed deal summary", "Confirm technical requirements"]
    assert len(body["handoffs"]) == 3
    assert len(body["dependencies"]) == 3
    assert {d["name"] for d in body["departments"]} == {"Sales", "Pre-sales", "Product", "Onboarding"}
    assert len(body["participants"]) == 4
    assert body["health"] == {"status": "on_track", "reasons": []}


def test_initiative_not_readable_by_non_participant(call, ids):
    assert call("product_manager", "GET", f"/initiatives/{ids['initiative_a']}").status_code == 403


def test_declined_participant_cannot_read(call, ids, db):
    db.execute(
        update(Participation)
        .where(Participation.user_id == ids["sales_employee"])
        .values(status="declined")
    )
    db.commit()
    assert call("sales_employee", "GET", f"/initiatives/{ids['initiative_a']}").status_code == 403


def test_initiative_cross_org_is_404(call, ids):
    assert call("hr_b", "GET", f"/initiatives/{ids['initiative_a']}").status_code == 404
    assert call("hr_a", "GET", f"/initiatives/{ids['initiative_b']}").status_code == 404


def test_initiative_list_is_scoped(call, ids):
    titles = lambda user: [i["title"] for i in call(user, "GET", "/initiatives").json()]  # noqa: E731
    assert titles("hr_a") == ["Improve customer onboarding coordination"]
    assert titles("onboarding_manager") == ["Improve customer onboarding coordination"]
    assert titles("product_employee") == ["Improve customer onboarding coordination"]
    assert titles("product_manager") == []
    assert titles("hr_b") == ["Streamline quarterly planning"]


# ---------------------------------------------------------------- health via API

def test_open_blocker_makes_initiative_at_risk(call, ids):
    call("product_employee", "POST", f"/tasks/{ids['task_product']}/blockers",
         {"resolver_department_id": ids["dept_presales"], "description": "Waiting"})
    health = call("hr_a", "GET", f"/initiatives/{ids['initiative_a']}").json()["health"]
    assert health["status"] == "at_risk"
    assert any("open blocker" in r for r in health["reasons"])


def test_overdue_handoff_with_overdue_successor_is_stalled(call, ids, db):
    past = date.today() - timedelta(days=2)
    db.execute(update(Handoff).where(Handoff.id == ids["handoff_product_onboarding"]).values(due_date=past))
    db.execute(update(Task).where(Task.id == ids["task_onboarding"]).values(due_date=past))
    db.commit()
    health = call("hr_a", "GET", f"/initiatives/{ids['initiative_a']}").json()["health"]
    assert health["status"] == "stalled"


def test_handoff_returned_twice_is_stalled(call, post_event, ids):
    h = "handoff_product_onboarding"
    for _ in range(2):
        assert post_event("product_employee", h, "submit").status_code == 201
        assert post_event("onboarding_employee", h, "return", reason="Not ready").status_code == 201
    health = call("hr_a", "GET", f"/initiatives/{ids['initiative_a']}").json()["health"]
    assert health["status"] == "stalled"
    assert any("returned 2 times" in r for r in health["reasons"])


# ---------------------------------------------------------------- health rules (unit)

TODAY = date(2026, 6, 15)
D = DepartmentRef(id=1, name="D")


def task(id, due_offset, status="in_progress"):
    return TaskOut(id=id, initiative_id=1, title=f"T{id}", status=status,
                   due_date=TODAY + timedelta(days=due_offset), completed_at=None,
                   department=D, assignee=None)


def handoff(id, giver: TaskOut, receiver: TaskOut, due_offset, status="submitted", returns=0):
    events = [
        HandoffEventOut(id=i, action="return", reason="r", actor=PersonRef(id=1, name="a"),
                        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc))
        for i in range(returns)
    ]
    ref = lambda t: TaskRef(id=t.id, title=t.title, status=t.status, due_date=t.due_date)  # noqa: E731
    return HandoffOut(id=id, status=status, criteria="c", due_date=TODAY + timedelta(days=due_offset),
                      initiative=InitiativeRef(id=1, title="I"), giver=PersonRef(id=1, name="g"),
                      receiver=PersonRef(id=2, name="r"), giver_task=ref(giver), receiver_task=ref(receiver),
                      events=events)


def blocker(t: TaskOut, resolved=False):
    return BlockerOut(id=1, task=BlockerTaskRef(id=t.id, title=t.title, status=t.status),
                      initiative=InitiativeRef(id=1, title="I"), raised_by=PersonRef(id=1, name="a"),
                      resolver_department=D, description="d",
                      created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
                      resolved_at=datetime(2026, 6, 2, tzinfo=timezone.utc) if resolved else None,
                      resolution_note="n" if resolved else None)


def test_health_on_track_when_nothing_overdue():
    a, b = task(1, 3), task(2, 5, "not_started")
    assert compute_health([a, b], [handoff(1, a, b, 2)], [], TODAY).status == "on_track"


def test_overdue_completed_task_is_not_delayed():
    assert compute_health([task(1, -3, "completed")], [], [], TODAY).status == "on_track"


def test_due_today_is_not_overdue():
    assert compute_health([task(1, 0)], [], [], TODAY).status == "on_track"


def test_delayed_task_is_at_risk():
    h = compute_health([task(1, -1)], [], [], TODAY)
    assert h.status == "at_risk" and h.reasons == ["Task 'T1' is delayed"]


def test_overdue_task_waiting_on_unaccepted_handoff_is_not_delayed():
    a, b = task(1, 3), task(2, -1, "not_started")
    assert compute_health([a, b], [handoff(1, a, b, 2)], [], TODAY).status == "on_track"


def test_overdue_task_with_open_blocker_is_at_risk_for_blocker_not_delay():
    t = task(1, -1, "blocked")
    h = compute_health([t], [], [blocker(t)], TODAY)
    assert h.status == "at_risk"
    assert h.reasons == ["Task 'T1' has an open blocker"]


def test_resolved_blocker_does_not_count():
    t = task(1, 3)
    assert compute_health([t], [], [blocker(t, resolved=True)], TODAY).status == "on_track"


def test_overdue_handoff_alone_is_at_risk():
    a, b = task(1, 3), task(2, 5, "not_started")
    assert compute_health([a, b], [handoff(1, a, b, -1)], [], TODAY).status == "at_risk"


def test_overdue_handoff_with_overdue_successor_is_stalled_unit():
    a, b = task(1, 3), task(2, -1, "not_started")
    assert compute_health([a, b], [handoff(1, a, b, -1)], [], TODAY).status == "stalled"


def test_accepted_handoff_returned_twice_is_not_stalled():
    a, b = task(1, 3, "completed"), task(2, 5, "not_started")
    h = handoff(1, a, b, 2, status="accepted", returns=2)
    assert compute_health([a, b], [h], [], TODAY).status == "on_track"


def test_unaccepted_handoff_returned_twice_is_stalled():
    a, b = task(1, 3), task(2, 5, "not_started")
    h = handoff(1, a, b, 2, status="returned", returns=2)
    assert compute_health([a, b], [h], [], TODAY).status == "stalled"
