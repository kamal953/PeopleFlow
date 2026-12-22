from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_session
from app.schemas.auth import LoginIn, LoginOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=LoginOut)
def login(payload: LoginIn, session: Session = Depends(get_session)) -> LoginOut:
    return auth_service.login(session, payload.email, payload.password)
