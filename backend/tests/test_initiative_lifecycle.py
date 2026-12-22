"""Milestone 3: create initiative (HR), complete initiative (owner), directory."""

from datetime import date, timedelta

from sqlalchemy import func, select

from app.models import Department, Initiative, InitiativeDepartment
from tests.helpers import OWNER, new_task


def create_body(ids, **overrides):
    body = {
        "title": "Shorten quote turnaround",
        "objective": "Reply to every quote request within two working days.",
        "success_measure": "90% of quotes sent within two working days for a month.",
        "owner_id": ids["sales_manager"],
        "sponsor_id": ids["hr_a"],
        "due_date": (date.today() + timedelta(days=60)).isoformat(),
        "department_ids": [ids["dept_sales"], ids["dept_presales"]],
    }
    body.update(overrides)
    return body


def initiative_count(db, org_id):
    return db.execute(
        select(func.count()).select_from(Initiative).where(Initiative.org_id == org_id)
    ).scalar_one()


def complete(call, user, initiative_id, note="Kickoff time halved."):
    return call(user, "PATCH", f"/initiatives/{initiative_id}", {"action": "complete", "outcome_note": note})


# ---------------------------------------------------------------- create

def test_hr_creates_initiative(call, ids, db):
    r = call("hr_a", "POST", "/initiatives", create_body(ids, department_ids=[ids["dept_sales"]] * 2 + [ids["dept_presales"]]))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "active"
    assert body["owner"]["id"] == ids["sales_manager"]
    assert body["sponsor"]["id"] == ids["hr_a"]
    assert {d["name"] for d in body["departments"]} == {"Sales", "Pre-sales"}  # duplicates collapsed
    assert body["participants"] == [] and body["tasks"] == []
    assert body["health"]["status"] == "on_track"
    # The new owner can read it and sees it in their list.
    assert call("sales_manager", "GET", f"/initiatives/{body['id']}").status_code == 200
    assert "Shorten quote turnaround" in [i["title"] for i in call("sales_manager", "GET", "/initiatives").json()]


def test_sponsor_is_optional(call, ids):
    body = create_body(ids)
    del body["sponsor_id"]
    r = call("hr_a", "POST", "/initiatives", body)
    assert r.status_code == 201, r.text
    assert r.json()["sponsor"] is None


def test_non_hr_cannot_create_initiative(call, ids, db):
    before = initiative_count(db, ids["org_a"])
    for user in ("onboarding_manager", "sales_employee"):
        assert call(user, "POST", "/initiatives", create_body(ids)).status_code == 403
    assert initiative_count(db, ids["org_a"]) == before


def test_create_rejects_blank_text_and_missing_departments(call, ids):
    assert call("hr_a", "POST", "/initiatives", create_body(ids, title="   ")).status_code == 422
    assert call("hr_a", "POST", "/initiatives", create_body(ids, objective="  ")).status_code == 422
    assert call("hr_a", "POST", "/initiatives", create_body(ids, department_ids=[])).status_code == 422
    body = create_body(ids)
    del body["owner_id"]
    assert call("hr_a", "POST", "/initiatives", body).status_code == 422


def test_create_rejects_references_to_another_org(call, ids, db):
    dept_b = Department(org_id=ids["org_b"], name="Operations")
    db.add(dept_b)
    db.commit()
    before_a, before_b = initiative_count(db, ids["org_a"]), initiative_count(db, ids["org_b"])
    valid_b = dict(owner_id=ids["hr_b"], sponsor_id=ids["hr_b"], department_ids=[dept_b.id])
    # Control: a fully Org B body is accepted ...
    assert call("hr_b", "POST", "/initiatives", create_body(ids, **valid_b)).status_code == 201
    # ... but each Org A reference is refused.
    for field, value in (("owner_id", ids["sales_manager"]), ("sponsor_id", ids["hr_a"]),
                         ("department_ids", [ids["dept_sales"]])):
        r = call("hr_b", "POST", "/initiatives", create_body(ids, **{**valid_b, field: value}))
        assert r.status_code == 422, field
    assert call("hr_a", "POST", "/initiatives", create_body(ids, owner_id=ids["hr_b"])).status_code == 422
    assert call("hr_a", "POST", "/initiatives", create_body(ids, sponsor_id=ids["hr_b"])).status_code == 422
    assert call("hr_a", "POST", "/initiatives", create_body(ids, department_ids=[999999])).status_code == 422
    assert (initiative_count(db, ids["org_a"]), initiative_count(db, ids["org_b"])) == (before_a, before_b + 1)


def test_create_is_idempotent(call, ids, db):
    before = initiative_count(db, ids["org_a"])
    first = call("hr_a", "POST", "/initiatives", create_body(ids), key="create-1")
    replay = call("hr_a", "POST", "/initiatives", create_body(ids), key="create-1")
    assert first.status_code == replay.status_code == 201
    assert first.json() == replay.json()
    assert initiative_count(db, ids["org_a"]) == before + 1
    changed = call("hr_a", "POST", "/initiatives", create_body(ids, title="Other"), key="create-1")
    assert changed.status_code == 422


def test_create_requires_idempotency_key(call, ids):
    assert call("hr_a", "POST", "/initiatives", create_body(ids), key=None).status_code == 400


def test_created_initiative_departments_are_org_scoped(call, ids, db):
    r = call("hr_a", "POST", "/initiatives", create_body(ids))
    rows = db.execute(
        select(InitiativeDepartment.org_id).where(InitiativeDepartment.initiative_id == r.json()["id"])
    ).scalars().all()
    assert rows == [ids["org_a"], ids["org_a"]]


# ---------------------------------------------------------------- complete

def test_owner_completes_initiative(call, ids):
    r = complete(call, OWNER, ids["initiative_a"], note="  Kickoff time halved.  ")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "completed"
    assert body["completed_at"] is not None
    assert body["outcome_note"] == "Kickoff time halved."


def test_only_owner_can_complete_initiative(call, ids):
    for user in ("hr_a", "product_employee", "sales_manager"):
        assert complete(call, user, ids["initiative_a"]).status_code == 403
    assert call("hr_a", "GET", f"/initiatives/{ids['initiative_a']}").json()["status"] == "active"


def test_complete_requires_outcome_note(call, ids):
    assert complete(call, OWNER, ids["initiative_a"], note="   ").status_code == 422
    r = call(OWNER, "PATCH", f"/initiatives/{ids['initiative_a']}", {"action": "complete"})
    assert r.status_code == 422


def test_complete_twice_is_409(call, ids):
    assert complete(call, OWNER, ids["initiative_a"]).status_code == 200
    assert complete(call, OWNER, ids["initiative_a"], note="Again").status_code == 409


def test_complete_cross_org_is_404(call, ids):
    assert complete(call, "hr_b", ids["initiative_a"]).status_code == 404
    assert complete(call, OWNER, ids["initiative_b"]).status_code == 404


def test_completed_initiative_refuses_task_writes(call, ids):
    task = new_task(call, ids, title="Before completion")
    assert complete(call, OWNER, ids["initiative_a"]).status_code == 200
    body = {"title": "Late", "department_id": ids["dept_onboarding"],
            "due_date": (date.today() + timedelta(days=3)).isoformat()}
    assert call(OWNER, "POST", f"/initiatives/{ids['initiative_a']}/tasks", body).status_code == 409
    r = call(OWNER, "PATCH", f"/tasks/{task['id']}", {"action": "assign", "assignee_id": ids["sales_employee"]})
    assert r.status_code == 409


# ---------------------------------------------------------------- directory

def test_directory_lists_own_org_without_emails(call, ids):
    r = call("sales_employee", "GET", "/directory")
    assert r.status_code == 200
    body = r.json()
    assert {d["name"] for d in body["departments"]} == {"Sales", "Pre-sales", "Product", "Onboarding"}
    assert len(body["users"]) == 9
    assert all("email" not in u for u in body["users"])
    sam = next(u for u in body["users"] if u["id"] == ids["sales_employee"])
    assert sam["manager_id"] == ids["sales_manager"] and sam["role"] == "employee"


def test_directory_is_org_scoped(call, ids):
    body = call("hr_b", "GET", "/directory").json()
    assert body["departments"] == []
    assert [u["id"] for u in body["users"]] == [ids["hr_b"]]


def test_directory_requires_auth(client):
    assert client.get("/api/v1/directory").status_code == 401
