"""Tests run against a real PostgreSQL database given by TEST_DATABASE_URL.

The test database is migrated once per session and re-seeded before every test.
"""

import os
import uuid
from pathlib import Path

import pytest

import app  # noqa: F401  (loads .env)

_test_url = os.environ.get("TEST_DATABASE_URL")
if not _test_url:
    pytest.exit("TEST_DATABASE_URL is not set", returncode=2)
if _test_url == os.environ.get("DATABASE_URL"):
    pytest.exit("TEST_DATABASE_URL must differ from DATABASE_URL", returncode=2)
os.environ["DATABASE_URL"] = _test_url
# Throwaway credential for the ephemeral test database only.
os.environ.setdefault("SEED_PASSWORD", "pytest-only-password")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth import create_token  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.seed import seed  # noqa: E402
from app.seed_scenarios import seed_scenarios  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def ids(migrated_db) -> dict[str, int]:
    with SessionLocal() as session:
        result = seed(session)
        session.commit()
    return result


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(fastapi_app) as c:
        yield c


@pytest.fixture
def auth_headers(ids):
    """auth_headers(user_key, key=...) -> headers with a bearer token and,
    unless key=None, an Idempotency-Key (random by default)."""

    def make(user_key: str, key: str | None = "random") -> dict[str, str]:
        org = "org_b" if user_key.endswith("_b") else "org_a"
        headers = {"Authorization": f"Bearer {create_token(ids[user_key], ids[org])}"}
        if key is not None:
            headers["Idempotency-Key"] = uuid.uuid4().hex if key == "random" else key
        return headers

    return make


@pytest.fixture
def call(client, auth_headers):
    """call(user_key, method, path, json=None, key='random') against /api/v1.
    GET requests are sent without an Idempotency-Key."""

    def make(user_key, method, path, json=None, key="random"):
        if method.upper() == "GET":
            key = None
        return client.request(
            method, f"/api/v1{path}", json=json, headers=auth_headers(user_key, key=key)
        )

    return make


@pytest.fixture
def sc(ids) -> dict[str, int]:
    """Organization C (the scenario organization: templates and planted
    problems), added after the normal per-test seed. Returns its named ids."""
    with SessionLocal() as session:
        result = seed_scenarios(session)
        session.commit()
    return result


@pytest.fixture
def call_c(client, sc):
    """call_c(user_key, method, path, json=None, key='random') for Organization C
    users (keys from `sc`). GET requests are sent without an Idempotency-Key."""

    def make(user_key, method, path, json=None, key="random"):
        headers = {"Authorization": f"Bearer {create_token(sc[user_key], sc['org_c'])}"}
        if method.upper() != "GET" and key is not None:
            headers["Idempotency-Key"] = uuid.uuid4().hex if key == "random" else key
        return client.request(method, f"/api/v1{path}", json=json, headers=headers)

    return make


@pytest.fixture
def post_event(client, auth_headers, ids):
    """post_event(user_key, handoff_key_or_id, action, reason=None, key='random')"""

    def call(user_key, handoff, action, reason=None, key="random", headers=None):
        handoff_id = ids[handoff] if isinstance(handoff, str) else handoff
        body = {"action": action}
        if reason is not None:
            body["reason"] = reason
        return client.post(
            f"/api/v1/handoffs/{handoff_id}/events",
            json=body,
            headers=headers if headers is not None else auth_headers(user_key, key=key),
        )

    return call


@pytest.fixture
def study(ids):
    """Two study organizations, "Study S01" and "Study S02" (claude.md B5a),
    added after the normal per-test seed. Returns their named ids."""
    from app.study_seed import seed_study

    with SessionLocal() as session:
        result = seed_study(session, 2)
        session.commit()
    return result


@pytest.fixture
def call_s(client, study):
    """call_s(user_key, method, path, json=None, org='s01') for study users,
    with keys such as 'hr' or 'implementation_manager'."""

    def make(user_key, method, path, json=None, org="s01"):
        headers = {"Authorization": f"Bearer {create_token(study[f'{user_key}_{org}'], study[f'org_{org}'])}"}
        if method.upper() != "GET":
            headers["Idempotency-Key"] = uuid.uuid4().hex
        return client.request(method, f"/api/v1{path}", json=json, headers=headers)

    return make
