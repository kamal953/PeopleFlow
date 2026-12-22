from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.schemas.work import WorkOut
from app.services import work as work_service

router = APIRouter(prefix="/me", tags=["me"])


@router.get("/work", response_model=WorkOut)
def my_work(
    user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)
) -> WorkOut:
    return work_service.my_work(session, user)
