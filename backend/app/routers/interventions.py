from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.idempotency import IdempotencyRequest, idempotency_request
from app.routers.params import Id
from app.schemas.interventions import InterventionCreate
from app.services import interventions as intervention_service

router = APIRouter(prefix="/initiatives", tags=["interventions"])


@router.post("/{initiative_id}/interventions", status_code=201)
def create_intervention(
    payload: InterventionCreate,
    initiative_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = intervention_service.create_intervention(session, user, idem, initiative_id, payload)
    return JSONResponse(status_code=status_code, content=body)
