from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.idempotency import IdempotencyRequest, idempotency_request
from app.routers.params import Id
from app.schemas.development import DevelopmentRecord, ReflectionIn, ReviewIn
from app.schemas.participations import ParticipationOut, ParticipationPatch
from app.services import development as development_service
from app.services import participations as participation_service

router = APIRouter(prefix="/participations", tags=["participations"])


@router.patch("/{participation_id}", response_model=ParticipationOut)
def patch_participation(
    payload: ParticipationPatch,
    participation_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = participation_service.patch_participation(
        session, user, idem, participation_id, payload.action, payload.decline_reason
    )
    return JSONResponse(status_code=status_code, content=body)


@router.post("/{participation_id}/reflection", status_code=201, response_model=DevelopmentRecord)
def submit_reflection(
    payload: ReflectionIn,
    participation_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = development_service.submit_reflection(session, user, idem, participation_id, payload)
    return JSONResponse(status_code=status_code, content=body)


@router.post("/{participation_id}/review", status_code=201, response_model=DevelopmentRecord)
def submit_review(
    payload: ReviewIn,
    participation_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = development_service.submit_review(session, user, idem, participation_id, payload)
    return JSONResponse(status_code=status_code, content=body)
