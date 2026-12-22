from fastapi import APIRouter, Depends, Path
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.idempotency import IdempotencyRequest, idempotency_request
from app.schemas.handoffs import HandoffEventIn, HandoffOut
from app.services import handoffs as handoff_service

router = APIRouter(prefix="/handoffs", tags=["handoffs"])

MAX_ID = 2**63 - 1


@router.post("/{handoff_id}/events", status_code=201, response_model=HandoffOut)
def create_event(
    payload: HandoffEventIn,
    handoff_id: int = Path(ge=1, le=MAX_ID),
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = handoff_service.record_event(
        session, user, idem, handoff_id, payload.action, payload.reason
    )
    return JSONResponse(status_code=status_code, content=body)
