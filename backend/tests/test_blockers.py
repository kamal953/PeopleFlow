from sqlalchemy import select

from app.models import Blocker, Handoff, Task
from helpers import OWNER, new_task, task_action

TASK = "task_product"  # in_progress, assignee Tom (product_employee)
H = "handoff_product_onboarding"


def report(call, ids, user="product_employee", task=TASK, dept="dept_presales", description="Waiting on API keys"):
    task_id = ids[task] if isinstance(task, str) else task
    return call(user, "POST", f"/tasks/{task_id}/blockers",
                {"resolver_department_id": ids[dept], "description": description})


def resolve(call, blocker_id, user=OWNER, note="Keys sent"):
    body = {"action": "resolve"}
    if note is not None:
        body["resolution_note"] = note
    return call(user, "PATCH", f"/blockers/{blocker_id}", body)


def task_status(db, ids, key=TASK):
    db.expire_all()
    return db.get(Task, ids[key]).status


# ---------------------------------------------------------------- report

def test_assignee_reports_blocker_and_task_becomes_blocked(call, ids, db):
    r = report(call, ids)
    assert r.status_code == 201, r.text
    b = r.json()
    assert b["resolved_at"] is None
    assert b["resolver_department"]["name"] == "Pre-sales"
    assert b["task"]["status"] == "blocked"
    assert task_status(db, ids) == "blocked"


def test_non_assignee_cannot_report_blocker(call, ids, db):
    assert report(call, ids, user=OWNER).status_code == 403
    assert report(call, ids, user="onboarding_employee").status_code == 403
    assert task_status(db, ids) == "in_progress"


def test_blocker_refused_on_not_started_task(call, ids):
    t = new_task(call, ids)
    assert report(call, ids, user="onboarding_employee", task=t["id"]).status_code == 409


def test_blocker_refused_on_completed_task(call, ids):
    assert report(call, ids, user="sales_employee", task="task_sales").status_code == 409


def test_blocker_requires_description(call, ids):
    assert report(call, ids, description="   ").status_code == 422


def test_blocker_unknown_department_refused(call, ids):
    r = call("product_employee", "POST", f"/tasks/{ids[TASK]}/blockers",
             {"resolver_department_id": 999999, "description": "x"})
    assert r.status_code == 422


def test_second_blocker_on_blocked_task_allowed(call, ids):
    assert report(call, ids).status_code == 201
    assert report(call, ids, description="Also waiting on legal").status_code == 201


def test_report_blocker_cross_org_is_404(call, ids):
    assert report(call, ids, user="hr_b").status_code == 404


# ---------------------------------------------------------------- resolve

def test_owner_resolves_and_task_returns_to_in_progress(call, ids, db):
    blocker_id = report(call, ids).json()["id"]
    r = resolve(call, blocker_id)
    assert r.status_code == 200, r.text
    assert r.json()["resolved_at"] is not None
    assert r.json()["resolution_note"] == "Keys sent"
    assert task_status(db, ids) == "in_progress"


def test_resolver_department_manager_can_resolve(call, ids, db):
    blocker_id = report(call, ids, dept="dept_presales").json()["id"]
    assert resolve(call, blocker_id, user="presales_manager").status_code == 200
    assert task_status(db, ids) == "in_progress"


def test_other_managers_and_employees_cannot_resolve(call, ids, db):
    blocker_id = report(call, ids, dept="dept_presales").json()["id"]
    for user in ("product_manager", "sales_manager", "presales_employee", "product_employee", "hr_a"):
        assert resolve(call, blocker_id, user=user).status_code == 403
    assert task_status(db, ids) == "blocked"


def test_resolve_requires_note(call, ids, db):
    blocker_id = report(call, ids).json()["id"]
    assert resolve(call, blocker_id, note=None).status_code == 422
    assert resolve(call, blocker_id, note="  ").status_code == 422
    assert task_status(db, ids) == "blocked"


def test_resolve_twice_refused(call, ids):
    blocker_id = report(call, ids).json()["id"]
    assert resolve(call, blocker_id).status_code == 200
    assert resolve(call, blocker_id, note="again").status_code == 409


def test_task_stays_blocked_until_last_blocker_resolved(call, ids, db):
    first = report(call, ids).json()["id"]
    second = report(call, ids, description="Legal review").json()["id"]
    assert resolve(call, first).status_code == 200
    assert task_status(db, ids) == "blocked"
    assert resolve(call, second, note="Legal approved").status_code == 200
    assert task_status(db, ids) == "in_progress"


def test_resolve_cross_org_is_404(call, ids):
    blocker_id = report(call, ids).json()["id"]
    assert resolve(call, blocker_id, user="hr_b").status_code == 404


def test_blocked_task_cannot_complete_or_have_handoff_accepted(call, post_event, ids, db):
    assert post_event("product_employee", H, "submit").status_code == 201
    blocker_id = report(call, ids).json()["id"]
    assert post_event("onboarding_employee", H, "accept").status_code == 409
    assert resolve(call, blocker_id).status_code == 200
    assert post_event("onboarding_employee", H, "accept").status_code == 201
    assert task_status(db, ids) == "completed"


def test_blocked_giver_cannot_submit(call, post_event, ids):
    report(call, ids)
    assert post_event("product_employee", H, "submit").status_code == 409


def test_manager_sees_blockers_to_resolve_in_work(call, ids):
    blocker_id = report(call, ids, dept="dept_presales").json()["id"]
    mine = call("presales_manager", "GET", "/me/work").json()["blockers_to_resolve"]
    assert [b["id"] for b in mine] == [blocker_id]
    assert call("sales_manager", "GET", "/me/work").json()["blockers_to_resolve"] == []
    owner_view = call(OWNER, "GET", "/me/work").json()["blockers_to_resolve"]
    assert [b["id"] for b in owner_view] == [blocker_id]
    resolve(call, blocker_id)
    assert call("presales_manager", "GET", "/me/work").json()["blockers_to_resolve"] == []
