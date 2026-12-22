from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.schemas.metrics import HrDashboard
from app.services import metrics as metrics_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/hr", response_model=HrDashboard)
def hr_dashboard(
    user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)
) -> HrDashboard:
    return metrics_service.hr_dashboard(session, user)
