from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.idempotency import IdempotencyRequest, idempotency_request
from app.schemas.dependencies import DependencyCreate, DependencyOut
from app.services import dependencies as dependency_service

router = APIRouter(prefix="/dependencies", tags=["dependencies"])


@router.post("", status_code=201, response_model=DependencyOut)
def create_dependency(
    payload: DependencyCreate,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = dependency_service.create_dependency(session, user, idem, payload)
    return JSONResponse(status_code=status_code, content=body)
