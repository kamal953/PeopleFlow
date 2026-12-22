"""Password hashing, JWT handling and the current-user dependency.

org_id for every request comes from the verified token, never from the request
body, path or query.
"""

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import User
from app.services.errors import Unauthorized

JWT_ALGORITHM = "HS256"
TOKEN_TTL = timedelta(hours=8)
BCRYPT_MAX_BYTES = 72


def _jwt_secret() -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret or len(secret) < 32:
        raise RuntimeError("JWT_SECRET must be set and at least 32 characters long")
    return secret


JWT_SECRET = _jwt_secret()


@dataclass(frozen=True)
class CurrentUser:
    id: int
    org_id: int
    role: str
    name: str
    department_id: int | None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    raw = password.encode("utf-8")
    if len(raw) > BCRYPT_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("ascii"))
    except ValueError:
        return False


def create_token(user_id: int, org_id: int) -> str:
    now = datetime.now(timezone.utc)
    claims = {"sub": str(user_id), "org_id": org_id, "iat": now, "exp": now + TOKEN_TTL}
    return jwt.encode(claims, JWT_SECRET, algorithm=JWT_ALGORITHM)


def current_user(request: Request, session: Session = Depends(get_session)) -> CurrentUser:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Unauthorized("Missing bearer token")
    try:
        claims = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "org_id", "exp"]},
        )
        user_id = int(claims["sub"])
        org_id = int(claims["org_id"])
    except (jwt.PyJWTError, ValueError, TypeError):
        raise Unauthorized("Invalid or expired token")

    user = session.execute(
        select(User).where(User.id == user_id, User.org_id == org_id)
    ).scalar_one_or_none()
    if user is None:
        raise Unauthorized("Invalid or expired token")
    return CurrentUser(
        id=user.id,
        org_id=user.org_id,
        role=user.role,
        name=user.name,
        department_id=user.department_id,
    )
