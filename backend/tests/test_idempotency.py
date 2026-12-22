import threading
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app as fastapi_app
from app.models import HandoffEvent, IdempotencyRecord

H = "handoff_product_onboarding"
GIVER = "product_employee"
RECEIVER = "onboarding_employee"


def event_count(db, ids):
    db.expire_all()
    return db.execute(
        select(func.count()).select_from(HandoffEvent).where(HandoffEvent.handoff_id == ids[H])
    ).scalar_one()


def test_missing_key_refused(post_event, db, ids):
    r = post_event(GIVER, H, "submit", key=None)
    assert r.status_code == 400
    assert "Idempotency-Key" in r.json()["detail"]
    assert event_count(db, ids) == 0


def test_blank_key_refused(post_event, db, ids):
    assert post_event(GIVER, H, "submit", key="   ").status_code == 400
    assert event_count(db, ids) == 0


def test_replayed_key_returns_saved_response_without_new_event(post_event, db, ids):
    key = uuid.uuid4().hex
    first = post_event(GIVER, H, "submit", key=key)
    second = post_event(GIVER, H, "submit", key=key)
    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json() == first.json()
    assert event_count(db, ids) == 1


def test_reused_key_with_different_body_refused(post_event, db, ids):
    key = uuid.uuid4().hex
    assert post_event(GIVER, H, "submit", key=key).status_code == 201
    r = post_event(GIVER, H, "submit", reason="different body", key=key)
    assert r.status_code == 422
    assert event_count(db, ids) == 1


def test_reused_key_on_different_path_refused(post_event, db, ids):
    key = uuid.uuid4().hex
    assert post_event(GIVER, H, "submit", key=key).status_code == 201
    assert post_event(GIVER, "handoff_presales_product", "submit", key=key).status_code == 422


def test_failed_request_releases_key(post_event, db, ids):
    assert post_event(GIVER, H, "submit").status_code == 201
    key = uuid.uuid4().hex
    assert post_event(RECEIVER, H, "return", key=key).status_code == 422  # no reason
    db.expire_all()
    assert db.execute(
        select(func.count()).select_from(IdempotencyRecord).where(IdempotencyRecord.key == key)
    ).scalar_one() == 0
    r = post_event(RECEIVER, H, "return", reason="Admin login fails", key=key)
    assert r.status_code == 201, r.text


def test_keys_are_scoped_per_actor(post_event):
    key = uuid.uuid4().hex
    assert post_event(GIVER, H, "submit", key=key).status_code == 201
    # Same key string from a different user is an independent request.
    assert post_event(RECEIVER, H, "accept", key=key).status_code == 201


def test_concurrent_requests_with_same_key_execute_once(auth_headers, db, ids):
    headers = auth_headers(GIVER)  # one key shared by both requests
    barrier = threading.Barrier(2)
    responses = []
    lock = threading.Lock()

    def send():
        with TestClient(fastapi_app) as c:
            barrier.wait()
            r = c.post(f"/api/v1/handoffs/{ids[H]}/events", json={"action": "submit"}, headers=headers)
            with lock:
                responses.append((r.status_code, r.json()))

    threads = [threading.Thread(target=send) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert [s for s, _ in responses] == [201, 201]
    assert responses[0][1] == responses[1][1]
    assert event_count(db, ids) == 1


def test_login_does_not_require_key(client):
    r = client.post(
        "/api/v1/auth/login", json={"email": "hr@org-a.example", "password": "wrong"}
    )
    assert r.status_code == 401  # rejected for credentials, not for a missing key
