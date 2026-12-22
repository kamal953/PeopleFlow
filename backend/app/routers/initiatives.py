from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.idempotency import IdempotencyRequest, idempotency_request
from app.routers.params import Id
from app.schemas.initiatives import (
    InitiativeCreate,
    InitiativeDetail,
    InitiativePatch,
    InitiativeSummary,
)
from app.schemas.metrics import InitiativeReport
from app.schemas.participations import ParticipationCreate, ParticipationOut
from app.schemas.tasks import TaskCreate, TaskOut
from app.services import initiatives as initiative_service
from app.services import metrics as metrics_service
from app.services import participations as participation_service
from app.services import tasks as task_service

router = APIRouter(prefix="/initiatives", tags=["initiatives"])


@router.get("", response_model=list[InitiativeSummary])
def list_initiatives(
    user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)
) -> list[InitiativeSummary]:
    return initiative_service.list_initiatives(session, user)


@router.post("", status_code=201, response_model=InitiativeDetail)
def create_initiative(
    payload: InitiativeCreate,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = initiative_service.create_initiative(session, user, idem, payload)
    return JSONResponse(status_code=status_code, content=body)


@router.patch("/{initiative_id}", response_model=InitiativeDetail)
def complete_initiative(
    payload: InitiativePatch,
    initiative_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = initiative_service.complete_initiative(
        session, user, idem, initiative_id, payload.outcome_note
    )
    return JSONResponse(status_code=status_code, content=body)


@router.post("/{initiative_id}/participations", status_code=201, response_model=ParticipationOut)
def nominate(
    payload: ParticipationCreate,
    initiative_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = participation_service.nominate(session, user, idem, initiative_id, payload)
    return JSONResponse(status_code=status_code, content=body)


@router.get("/{initiative_id}", response_model=InitiativeDetail)
def get_initiative(
    initiative_id: Id,
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
) -> InitiativeDetail:
    return initiative_service.get_initiative_detail(session, user, initiative_id)


@router.get("/{initiative_id}/report", response_model=InitiativeReport)
def initiative_report(
    initiative_id: Id,
    user: CurrentUser = Depends(current_user),
    session: Session = Depends(get_session),
) -> InitiativeReport:
    return metrics_service.initiative_report(session, user, initiative_id)


@router.post("/{initiative_id}/tasks", status_code=201, response_model=TaskOut)
def create_task(
    payload: TaskCreate,
    initiative_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = task_service.create_task(session, user, idem, initiative_id, payload)
    return JSONResponse(status_code=status_code, content=body)
