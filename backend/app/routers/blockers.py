from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.idempotency import IdempotencyRequest, idempotency_request
from app.routers.params import Id
from app.schemas.blockers import BlockerOut, BlockerPatch
from app.services import blockers as blocker_service

router = APIRouter(prefix="/blockers", tags=["blockers"])


@router.patch("/{blocker_id}", response_model=BlockerOut)
def resolve_blocker(
    payload: BlockerPatch,
    blocker_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = blocker_service.resolve_blocker(
        session, user, idem, blocker_id, payload.resolution_note
    )
    return JSONResponse(status_code=status_code, content=body)
