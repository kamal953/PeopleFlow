from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.schemas.portfolio import HrPortfolio, ManagerPortfolio, Portfolio
from app.services import portfolio as portfolio_service

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


@router.get("", response_model=Portfolio)
def get_portfolio(
    user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)
) -> HrPortfolio | ManagerPortfolio:
    return portfolio_service.get_portfolio(session, user)
