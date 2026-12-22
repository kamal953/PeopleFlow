from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import create_token, hash_password, verify_password
from app.models import User
from app.schemas.auth import LoginOut, UserOut
from app.services.errors import Unauthorized

_dummy_hash: str | None = None


def _equalise_timing(password: str) -> None:
    """Run bcrypt even for unknown emails so response time does not reveal
    which emails exist."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("timing-equaliser")
    verify_password(password, _dummy_hash)


def login(session: Session, email: str, password: str) -> LoginOut:
    # The one query that cannot filter on org_id: the organization is not known
    # until the user is identified. Email is globally unique.
    user = session.execute(
        select(User).where(User.email == email.strip().lower())
    ).scalar_one_or_none()
    if user is None:
        _equalise_timing(password)
        raise Unauthorized("Invalid email or password")
    if not verify_password(password, user.password_hash):
        raise Unauthorized("Invalid email or password")
    return LoginOut(
        access_token=create_token(user.id, user.org_id),
        user=UserOut(
            id=user.id,
            name=user.name,
            email=user.email,
            role=user.role,
            department_id=user.department_id,
        ),
    )
