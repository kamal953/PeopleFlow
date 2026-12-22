from datetime import date

from sqlalchemy import func, select, update

from app.models import Handoff, Initiative, Task
from helpers import OWNER, link, new_task, task_action

H = "handoff_product_onboarding"


def path(ids):
    return f"/initiatives/{ids['initiative_a']}/tasks"


def body(ids, **overrides):
    data = {"title": "Send welcome pack", "department_id": ids["dept_onboarding"], "due_date": date.today().isoformat()}
    data.update(overrides)
    return data


# ---------------------------------------------------------------- create

def test_owner_creates_task(call, ids):
    r = call(OWNER, "POST", path(ids), body(ids, assignee_id=ids["onboarding_employee"]))
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["status"] == "not_started"
    assert t["department"]["name"] == "Onboarding"
    assert t["assignee"]["name"] == "Leo Martin"


def test_non_owner_cannot_create_task(call, ids):
    for user in ("hr_a", "product_manager", "onboarding_employee"):
        assert call(user, "POST", path(ids), body(ids)).status_code == 403


def test_create_task_department_must_be_in_initiative(call, ids, db):
    from app.models import Department

    other = Department(org_id=ids["org_a"], name="Finance")
    db.add(other)
    db.commit()
    assert call(OWNER, "POST", path(ids), body(ids, department_id=other.id)).status_code == 422


def test_create_task_assignee_needs_accepted_participation(call, ids):
    r = call(OWNER, "POST", path(ids), body(ids, assignee_id=ids["product_manager"]))
    assert r.status_code == 422


def test_create_task_refused_on_completed_initiative(call, ids, db):
    db.execute(update(Initiative).where(Initiative.id == ids["initiative_a"]).values(status="completed"))
    db.commit()
    assert call(OWNER, "POST", path(ids), body(ids)).status_code == 409


def test_create_task_cross_org_is_404(call, ids):
    assert call("hr_b", "POST", path(ids), body(ids)).status_code == 404


def test_create_task_replay_creates_one_task(call, ids, db):
    first = call(OWNER, "POST", path(ids), body(ids), key="same-key")
    second = call(OWNER, "POST", path(ids), body(ids), key="same-key")
    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert db.execute(select(func.count()).select_from(Task).where(Task.title == "Send welcome pack")).scalar_one() == 1


# ---------------------------------------------------------------- assign

def test_owner_assigns_unassigned_task(call, ids):
    t = new_task(call, ids, assignee=None)
    r = task_action(call, OWNER, t["id"], "assign", assignee_id=ids["onboarding_employee"])
    assert r.status_code == 200, r.text
    assert r.json()["assignee"]["id"] == ids["onboarding_employee"]


def test_non_owner_cannot_assign(call, ids):
    t = new_task(call, ids, assignee=None)
    r = task_action(call, "hr_a", t["id"], "assign", assignee_id=ids["onboarding_employee"])
    assert r.status_code == 403


def test_assign_requires_accepted_participation(call, ids):
    t = new_task(call, ids, assignee=None)
    r = task_action(call, OWNER, t["id"], "assign", assignee_id=ids["sales_manager"])
    assert r.status_code == 422


def test_assign_refused_once_task_started(call, ids):
    r = task_action(call, OWNER, ids["task_product"], "assign", assignee_id=ids["sales_employee"])
    assert r.status_code == 409


def test_reassign_updates_draft_handoff_receiver(call, ids, db):
    r = task_action(call, OWNER, ids["task_onboarding"], "assign", assignee_id=ids["sales_employee"])
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(Handoff, ids[H]).receiver_id == ids["sales_employee"]


def test_reassign_refused_when_handoff_past_draft(call, post_event, ids, db):
    assert post_event("product_employee", H, "submit").status_code == 201
    r = task_action(call, OWNER, ids["task_onboarding"], "assign", assignee_id=ids["sales_employee"])
    assert r.status_code == 409
    db.expire_all()
    assert db.get(Task, ids["task_onboarding"]).assignee_id == ids["onboarding_employee"]


def test_assign_without_assignee_id_is_422(call, ids):
    assert task_action(call, OWNER, ids["task_onboarding"], "assign").status_code == 422


# ---------------------------------------------------------------- start

def test_assignee_starts_task_without_dependencies(call, ids):
    t = new_task(call, ids)
    r = task_action(call, "onboarding_employee", t["id"], "start")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "in_progress"


def test_non_assignee_cannot_start(call, ids):
    t = new_task(call, ids)
    assert task_action(call, OWNER, t["id"], "start").status_code == 403


def test_early_start_refused_until_incoming_handoff_accepted(call, post_event, ids):
    r = task_action(call, "onboarding_employee", ids["task_onboarding"], "start")
    assert r.status_code == 409
    assert "not accepted" in r.json()["detail"]

    assert post_event("product_employee", H, "submit").status_code == 201
    assert task_action(call, "onboarding_employee", ids["task_onboarding"], "start").status_code == 409

    assert post_event("onboarding_employee", H, "accept").status_code == 201
    r = task_action(call, "onboarding_employee", ids["task_onboarding"], "start")
    assert r.status_code == 200, r.text


def test_start_waits_for_same_department_predecessor(call, ids):
    first = new_task(call, ids, title="Prepare agenda")
    second = new_task(call, ids, title="Hold kickoff")
    assert link(call, first["id"], second["id"]).status_code == 201

    r = task_action(call, "onboarding_employee", second["id"], "start")
    assert r.status_code == 409
    assert "not completed" in r.json()["detail"]

    assert task_action(call, "onboarding_employee", first["id"], "start").status_code == 200
    assert task_action(call, "onboarding_employee", first["id"], "complete").status_code == 200
    assert task_action(call, "onboarding_employee", second["id"], "start").status_code == 200


def test_start_twice_refused(call, ids):
    t = new_task(call, ids)
    assert task_action(call, "onboarding_employee", t["id"], "start").status_code == 200
    assert task_action(call, "onboarding_employee", t["id"], "start").status_code == 409


# ---------------------------------------------------------------- complete

def test_assignee_completes_task_without_outgoing_handoffs(call, ids):
    t = new_task(call, ids)
    task_action(call, "onboarding_employee", t["id"], "start")
    r = task_action(call, "onboarding_employee", t["id"], "complete")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed"
    assert r.json()["completed_at"] is not None


def test_task_with_outgoing_handoff_cannot_be_completed_manually(call, ids, db):
    r = task_action(call, "product_employee", ids["task_product"], "complete")
    assert r.status_code == 409
    db.expire_all()
    assert db.get(Task, ids["task_product"]).status == "in_progress"


def test_non_assignee_cannot_complete(call, ids):
    t = new_task(call, ids)
    task_action(call, "onboarding_employee", t["id"], "start")
    assert task_action(call, OWNER, t["id"], "complete").status_code == 403


def test_complete_not_started_task_refused(call, ids):
    t = new_task(call, ids)
    assert task_action(call, "onboarding_employee", t["id"], "complete").status_code == 409


def test_patch_task_cross_org_is_404(call, ids):
    assert task_action(call, "hr_b", ids["task_product"], "complete").status_code == 404


def test_patch_task_requires_idempotency_key(call, ids):
    r = call("product_employee", "PATCH", f"/tasks/{ids['task_product']}", {"action": "complete"}, key=None)
    assert r.status_code == 400
