import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.main import app as fastapi_app
from app.models import Dependency, Handoff, HandoffEvent, Task

H = "handoff_product_onboarding"  # draft; giver Tom (product), receiver Leo (onboarding)
GIVER = "product_employee"
RECEIVER = "onboarding_employee"


def handoff_status(db, ids, key=H):
    db.expire_all()
    return db.execute(select(Handoff.status).where(Handoff.id == ids[key])).scalar_one()


def event_actions(db, ids, key=H):
    db.expire_all()
    return list(
        db.execute(
            select(HandoffEvent.action)
            .where(HandoffEvent.handoff_id == ids[key])
            .order_by(HandoffEvent.id)
        ).scalars()
    )


def set_task_status(db, task_id, status):
    db.execute(update(Task).where(Task.id == task_id).values(status=status))
    db.commit()


def submit(post_event):
    r = post_event(GIVER, H, "submit")
    assert r.status_code == 201, r.text
    return r


# ---------------- submit ----------------

def test_giver_submits_draft(post_event, db, ids):
    r = post_event(GIVER, H, "submit")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "submitted"
    assert [e["action"] for e in body["events"]] == ["submit"]
    assert body["events"][0]["actor"]["name"] == "Tom Becker"
    assert handoff_status(db, ids) == "submitted"


def test_non_giver_cannot_submit(post_event, db, ids):
    r = post_event(RECEIVER, H, "submit")
    assert r.status_code == 403
    assert handoff_status(db, ids) == "draft"
    assert event_actions(db, ids) == []


def test_submit_refused_when_giver_task_not_in_progress(post_event, db, ids):
    set_task_status(db, ids["task_product"], "not_started")
    r = post_event(GIVER, H, "submit")
    assert r.status_code == 409
    assert handoff_status(db, ids) == "draft"
    assert event_actions(db, ids) == []


def test_submit_twice_refused(post_event):
    submit(post_event)
    assert post_event(GIVER, H, "submit").status_code == 409


# ---------------- return ----------------

def test_return_without_reason_refused(post_event, db, ids):
    submit(post_event)
    assert post_event(RECEIVER, H, "return").status_code == 422
    assert post_event(RECEIVER, H, "return", reason="   ").status_code == 422
    assert handoff_status(db, ids) == "submitted"
    assert event_actions(db, ids) == ["submit"]


def test_wrong_receiver_cannot_return(post_event, db, ids):
    submit(post_event)
    assert post_event(GIVER, H, "return", reason="no").status_code == 403
    assert post_event("sales_employee", H, "return", reason="no").status_code == 403
    assert post_event("onboarding_manager", H, "return", reason="no").status_code == 403
    assert handoff_status(db, ids) == "submitted"


def test_receiver_returns_with_reason(post_event, db, ids):
    submit(post_event)
    r = post_event(RECEIVER, H, "return", reason="  Test login fails for the admin account.  ")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "returned"
    assert body["events"][-1]["action"] == "return"
    assert body["events"][-1]["reason"] == "Test login fails for the admin account."


def test_return_from_draft_refused(post_event, db, ids):
    assert post_event(RECEIVER, H, "return", reason="too early").status_code == 409
    assert handoff_status(db, ids) == "draft"


def test_giver_resubmits_after_return(post_event, db, ids):
    submit(post_event)
    assert post_event(RECEIVER, H, "return", reason="Missing test login").status_code == 201
    r = post_event(GIVER, H, "submit")
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "submitted"
    assert event_actions(db, ids) == ["submit", "return", "submit"]


# ---------------- accept ----------------

def test_receiver_accepts_and_giver_task_completes(post_event, db, ids):
    submit(post_event)
    r = post_event(RECEIVER, H, "accept")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "accepted"
    assert body["giver_task"]["status"] == "completed"
    db.expire_all()
    task = db.get(Task, ids["task_product"])
    assert task.status == "completed"
    assert task.completed_at is not None


def test_wrong_receiver_cannot_accept(post_event, db, ids):
    submit(post_event)
    assert post_event("product_manager", H, "accept").status_code == 403
    assert post_event(GIVER, H, "accept").status_code == 403
    assert handoff_status(db, ids) == "submitted"


def test_accept_from_draft_refused(post_event, db, ids):
    assert post_event(RECEIVER, H, "accept").status_code == 409
    assert handoff_status(db, ids) == "draft"


def test_accept_refused_while_giver_task_blocked(post_event, db, ids):
    submit(post_event)
    set_task_status(db, ids["task_product"], "blocked")
    assert post_event(RECEIVER, H, "accept").status_code == 409
    assert handoff_status(db, ids) == "submitted"
    assert event_actions(db, ids) == ["submit"]


def test_accepted_is_final(post_event, db, ids):
    submit(post_event)
    assert post_event(RECEIVER, H, "accept").status_code == 201
    assert post_event(RECEIVER, H, "return", reason="changed my mind").status_code == 409
    assert post_event(GIVER, H, "submit").status_code == 409
    assert post_event(RECEIVER, H, "accept").status_code == 409
    assert handoff_status(db, ids) == "accepted"
    assert event_actions(db, ids) == ["submit", "accept"]


def test_giver_task_completes_only_when_last_outgoing_handoff_accepted(post_event, db, ids):
    # Second outgoing handoff from the Product task to a Sales task.
    product_task = db.get(Task, ids["task_product"])
    extra = Task(
        org_id=ids["org_a"],
        initiative_id=product_task.initiative_id,
        department_id=ids["dept_sales"],
        assignee_id=ids["sales_employee"],
        title="Update CRM with workspace details",
        status="not_started",
        due_date=product_task.due_date,
    )
    db.add(extra)
    db.flush()
    dep = Dependency(org_id=ids["org_a"], predecessor_task_id=product_task.id, successor_task_id=extra.id)
    db.add(dep)
    db.flush()
    second = Handoff(
        org_id=ids["org_a"],
        dependency_id=dep.id,
        giver_id=ids["product_employee"],
        receiver_id=ids["sales_employee"],
        criteria="CRM fields listed",
        due_date=product_task.due_date,
        status="draft",
    )
    db.add(second)
    db.commit()

    submit(post_event)
    assert post_event(GIVER, second.id, "submit").status_code == 201

    assert post_event(RECEIVER, H, "accept").status_code == 201
    db.expire_all()
    assert db.get(Task, ids["task_product"]).status == "in_progress"

    assert post_event("sales_employee", second.id, "accept").status_code == 201
    db.expire_all()
    assert db.get(Task, ids["task_product"]).status == "completed"


def test_failed_auto_completion_rolls_back_accept_and_event(post_event, db, ids):
    """State change, history record and giver task completion are one transaction."""
    submit(post_event)
    set_task_status(db, ids["task_product"], "not_started")  # completion will conflict
    assert post_event(RECEIVER, H, "accept").status_code == 409
    assert handoff_status(db, ids) == "submitted"
    assert event_actions(db, ids) == ["submit"]


def test_two_simultaneous_accepts_only_one_succeeds(post_event, auth_headers, db, ids):
    submit(post_event)
    barrier = threading.Barrier(2)
    results: list[int] = []
    lock = threading.Lock()

    def accept():
        with TestClient(fastapi_app) as c:
            headers = auth_headers(RECEIVER)  # different idempotency keys
            barrier.wait()
            r = c.post(f"/api/v1/handoffs/{ids[H]}/events", json={"action": "accept"}, headers=headers)
            with lock:
                results.append(r.status_code)

    threads = [threading.Thread(target=accept) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == [201, 409]
    assert event_actions(db, ids) == ["submit", "accept"]


# ---------------- validation and lookup ----------------

def test_unknown_action_refused(post_event):
    assert post_event(GIVER, H, "approve").status_code == 422


def test_unknown_handoff_returns_404(post_event):
    assert post_event(GIVER, 999999, "submit").status_code == 404


# ---------------- append-only history ----------------

def test_handoff_events_cannot_be_updated_or_deleted(post_event, db, ids):
    submit(post_event)
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("UPDATE handoff_events SET reason = 'edited'"))
    db.rollback()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text("DELETE FROM handoff_events"))
    db.rollback()
    assert event_actions(db, ids) == ["submit"]
