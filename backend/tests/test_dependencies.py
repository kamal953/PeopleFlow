import threading
from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app as fastapi_app
from app.models import Dependency, Handoff, Initiative, Task
from helpers import OWNER, link, new_task


def test_same_department_dependency_has_no_handoff(call, ids):
    a = new_task(call, ids, title="A")
    b = new_task(call, ids, title="B")
    r = link(call, a["id"], b["id"])
    assert r.status_code == 201, r.text
    assert r.json()["handoff"] is None


def test_cross_department_dependency_creates_draft_handoff(call, ids):
    a = new_task(call, ids, dept="dept_sales", assignee="sales_employee", title="Collect CRM data")
    b = new_task(call, ids, title="Import CRM data")
    r = link(call, a["id"], b["id"], criteria="CSV export with all contacts", due_days=5)
    assert r.status_code == 201, r.text
    h = r.json()["handoff"]
    assert h["status"] == "draft"
    assert h["giver"]["id"] == ids["sales_employee"]
    assert h["receiver"]["id"] == ids["onboarding_employee"]
    assert h["criteria"] == "CSV export with all contacts"
    assert h["events"] == []


def test_cross_department_dependency_requires_criteria_and_due_date(call, ids, db):
    a = new_task(call, ids, dept="dept_sales", assignee="sales_employee")
    b = new_task(call, ids)
    assert link(call, a["id"], b["id"], due_days=5).status_code == 422
    assert link(call, a["id"], b["id"], criteria="x").status_code == 422
    assert link(call, a["id"], b["id"], criteria="   ", due_days=5).status_code == 422
    db.expire_all()
    assert db.execute(select(func.count()).select_from(Dependency)).scalar_one() == 3  # seed only


def test_non_owner_cannot_create_dependency(call, ids):
    a = new_task(call, ids, title="A")
    b = new_task(call, ids, title="B")
    for user in ("hr_a", "product_manager", "onboarding_employee"):
        assert link(call, a["id"], b["id"], user=user).status_code == 403


def test_dependency_tasks_must_share_initiative(call, ids, db):
    other = Initiative(
        org_id=ids["org_a"], title="Other", objective="o", success_measure="s",
        owner_id=ids["onboarding_manager"], due_date=date.today() + timedelta(days=10),
    )
    db.add(other)
    db.flush()
    foreign = Task(
        org_id=ids["org_a"], initiative_id=other.id, department_id=ids["dept_onboarding"],
        assignee_id=ids["onboarding_employee"], title="Elsewhere", due_date=date.today(),
    )
    db.add(foreign)
    db.commit()
    a = new_task(call, ids)
    assert link(call, a["id"], foreign.id).status_code == 422


def test_dependency_tasks_need_assignees(call, ids):
    a = new_task(call, ids, title="A")
    b = new_task(call, ids, title="B", assignee=None)
    assert link(call, a["id"], b["id"]).status_code == 422


def test_self_dependency_refused(call, ids):
    a = new_task(call, ids)
    assert link(call, a["id"], a["id"]).status_code == 422


def test_completed_predecessor_refused(call, ids):
    b = new_task(call, ids, dept="dept_presales", assignee="presales_employee")
    r = link(call, ids["task_sales"], b["id"], criteria="c", due_days=3)
    assert r.status_code == 409


def test_started_successor_refused(call, ids):
    a = new_task(call, ids, dept="dept_sales", assignee="sales_employee")
    r = link(call, a["id"], ids["task_product"], criteria="c", due_days=3)
    assert r.status_code == 409


def test_duplicate_dependency_refused(call, ids):
    a = new_task(call, ids, title="A")
    b = new_task(call, ids, title="B")
    assert link(call, a["id"], b["id"]).status_code == 201
    assert link(call, a["id"], b["id"]).status_code == 409


def test_cycle_refused(call, ids, db):
    a = new_task(call, ids, title="A")
    b = new_task(call, ids, title="B")
    c = new_task(call, ids, title="C")
    assert link(call, a["id"], b["id"]).status_code == 201
    assert link(call, b["id"], c["id"]).status_code == 201
    r = link(call, c["id"], a["id"])
    assert r.status_code == 409
    assert "cycle" in r.json()["detail"]
    assert link(call, b["id"], a["id"]).status_code == 409  # direct 2-cycle


def test_concurrent_opposite_dependencies_only_one_succeeds(call, auth_headers, ids, db):
    """Without the initiative lock both could pass the cycle check."""
    a = new_task(call, ids, title="A")
    b = new_task(call, ids, title="B")
    barrier = threading.Barrier(2)
    results: list[int] = []
    lock = threading.Lock()

    def send(pred, succ):
        with TestClient(fastapi_app) as c:
            headers = auth_headers(OWNER)
            barrier.wait()
            r = c.post(
                "/api/v1/dependencies",
                json={"predecessor_task_id": pred, "successor_task_id": succ},
                headers=headers,
            )
            with lock:
                results.append(r.status_code)

    threads = [
        threading.Thread(target=send, args=(a["id"], b["id"])),
        threading.Thread(target=send, args=(b["id"], a["id"])),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == [201, 409]
    db.expire_all()
    count = db.execute(
        select(func.count()).select_from(Dependency).where(Dependency.predecessor_task_id.in_([a["id"], b["id"]]))
    ).scalar_one()
    assert count == 1


def test_concurrent_edges_on_disjoint_tasks_cannot_close_a_cycle(call, auth_headers, ids, db):
    """A->B and C->D exist; B->C and D->A touch four different task rows, so
    only the initiative lock serialises them."""
    a, b, c, d = (new_task(call, ids, title=n) for n in "ABCD")
    assert link(call, a["id"], b["id"]).status_code == 201
    assert link(call, c["id"], d["id"]).status_code == 201

    for attempt in range(5):  # repeat to give the race a fair chance
        barrier = threading.Barrier(2)
        results: list[int] = []
        lock = threading.Lock()

        def send(pred, succ):
            with TestClient(fastapi_app) as client:
                headers = auth_headers(OWNER)
                barrier.wait()
                r = client.post(
                    "/api/v1/dependencies",
                    json={"predecessor_task_id": pred, "successor_task_id": succ},
                    headers=headers,
                )
                with lock:
                    results.append(r.status_code)

        threads = [
            threading.Thread(target=send, args=(b["id"], c["id"])),
            threading.Thread(target=send, args=(d["id"], a["id"])),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert sorted(results) == [201, 409], f"attempt {attempt}: {results}"

        # Remove whichever edge won so the next attempt races again.
        db.expire_all()
        from sqlalchemy import delete, or_
        db.execute(delete(Dependency).where(or_(
            (Dependency.predecessor_task_id == b["id"]) & (Dependency.successor_task_id == c["id"]),
            (Dependency.predecessor_task_id == d["id"]) & (Dependency.successor_task_id == a["id"]),
        )))
        db.commit()


def test_dependency_cross_org_is_404(call, ids):
    a = new_task(call, ids, title="A")
    b = new_task(call, ids, title="B")
    assert link(call, a["id"], b["id"], user="hr_b").status_code == 404


def test_dependency_and_handoff_roll_back_together(call, ids, db):
    """A failed request leaves neither a dependency nor a handoff behind."""
    a = new_task(call, ids, dept="dept_sales", assignee="sales_employee")
    b = new_task(call, ids)
    before = db.execute(select(func.count()).select_from(Handoff)).scalar_one()
    assert link(call, a["id"], b["id"], criteria="", due_days=2).status_code == 422
    db.expire_all()
    assert db.execute(select(func.count()).select_from(Handoff)).scalar_one() == before
