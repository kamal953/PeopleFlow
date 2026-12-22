import os
from datetime import datetime, timedelta, timezone

import jwt

from app.auth import JWT_SECRET, create_token


def test_health_needs_no_auth(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_login_success_returns_working_token(client):
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "Product.Employee@org-a.example", "password": os.environ["SEED_PASSWORD"]},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"]["name"] == "Tom Becker"
    assert body["user"]["role"] == "employee"
    assert "password_hash" not in body["user"]

    me = client.get(
        "/api/v1/me/work", headers={"Authorization": f"Bearer {body['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "product.employee@org-a.example"


def test_login_wrong_password_refused(client):
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "product.employee@org-a.example", "password": "wrong-password"},
    )
    assert r.status_code == 401


def test_login_unknown_email_refused(client):
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@org-a.example", "password": os.environ["SEED_PASSWORD"]},
    )
    assert r.status_code == 401


def test_protected_endpoint_requires_token(client):
    assert client.get("/api/v1/me/work").status_code == 401


def test_garbage_token_refused(client):
    r = client.get("/api/v1/me/work", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def test_token_signed_with_another_secret_refused(client, ids):
    now = datetime.now(timezone.utc)
    forged = jwt.encode(
        {"sub": str(ids["hr_a"]), "org_id": ids["org_a"], "iat": now, "exp": now + timedelta(hours=1)},
        "x" * 48,
        algorithm="HS256",
    )
    r = client.get("/api/v1/me/work", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401


def test_expired_token_refused(client, ids):
    past = datetime.now(timezone.utc) - timedelta(hours=10)
    expired = jwt.encode(
        {"sub": str(ids["hr_a"]), "org_id": ids["org_a"], "iat": past, "exp": past + timedelta(hours=1)},
        JWT_SECRET,
        algorithm="HS256",
    )
    r = client.get("/api/v1/me/work", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401


def test_token_whose_user_is_not_in_its_org_refused(client, ids):
    # Validly signed, but the user id does not belong to the claimed org.
    token = create_token(ids["product_employee"], ids["org_b"])
    r = client.get("/api/v1/me/work", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
