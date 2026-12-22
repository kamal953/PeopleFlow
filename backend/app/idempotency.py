"""Idempotency for every POST, PATCH and PUT except login.

Flow, all inside the caller's business transaction:
1. INSERT the (org_id, actor_id, key) row with ON CONFLICT DO NOTHING.
2. Inserted -> run the work, store status and body on that row, commit.
3. Exists, same hash -> return the stored response (nothing re-executed).
4. Exists, different hash -> 422.
Any error rolls the whole transaction back, including the key row, so the key
can be reused. A concurrent request with the same key blocks on the unique
index until the first commits or rolls back.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.models import IdempotencyRecord
from app.services.errors import BadRequest, Unprocessable

HEADER = "Idempotency-Key"
MAX_KEY_LENGTH = 200


@dataclass(frozen=True)
class IdempotencyRequest:
    key: str
    request_hash: str


def request_hash(method: str, path: str, body: bytes) -> str:
    """Hash method, path and body. JSON bodies are canonicalised so that
    whitespace or key order differences do not count as a different body."""
    try:
        canonical = json.dumps(
            json.loads(body), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    except (ValueError, UnicodeDecodeError):
        canonical = body
    digest = hashlib.sha256()
    digest.update(method.upper().encode("ascii") + b"\n" + path.encode("utf-8") + b"\n")
    digest.update(canonical)
    return digest.hexdigest()


async def idempotency_request(request: Request) -> IdempotencyRequest:
    """FastAPI dependency: requires the header and hashes the request."""
    key = (request.headers.get(HEADER) or "").strip()
    if not key:
        raise BadRequest(f"{HEADER} header is required")
    if len(key) > MAX_KEY_LENGTH:
        raise BadRequest(f"{HEADER} must be at most {MAX_KEY_LENGTH} characters")
    body = await request.body()
    return IdempotencyRequest(key=key, request_hash=request_hash(request.method, request.url.path, body))


def execute(
    session: Session,
    user: CurrentUser,
    idem: IdempotencyRequest,
    work: Callable[[], tuple[int, Any]],
) -> tuple[int, Any]:
    """Run `work` exactly once per (org, actor, key). `work` returns
    (status_code, json-serialisable body) and must not commit."""
    try:
        record_id = session.execute(
            pg_insert(IdempotencyRecord)
            .values(
                org_id=user.org_id,
                actor_id=user.id,
                key=idem.key,
                request_hash=idem.request_hash,
            )
            .on_conflict_do_nothing(index_elements=["org_id", "actor_id", "key"])
            .returning(IdempotencyRecord.id)
        ).scalar_one_or_none()

        if record_id is None:
            existing = session.execute(
                select(
                    IdempotencyRecord.request_hash,
                    IdempotencyRecord.response_status,
                    IdempotencyRecord.response_body,
                ).where(
                    IdempotencyRecord.org_id == user.org_id,
                    IdempotencyRecord.actor_id == user.id,
                    IdempotencyRecord.key == idem.key,
                )
            ).one()
            session.rollback()
            if existing.request_hash != idem.request_hash:
                raise Unprocessable(f"{HEADER} was already used with a different request")
            return existing.response_status, existing.response_body

        status_code, body = work()
        session.execute(
            update(IdempotencyRecord)
            .where(IdempotencyRecord.id == record_id, IdempotencyRecord.org_id == user.org_id)
            .values(response_status=status_code, response_body=body)
        )
        session.commit()
        return status_code, body
    except Exception:
        session.rollback()
        raise
