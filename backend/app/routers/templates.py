from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.schemas.templates import TemplateOut
from app.services import templates as template_service

router = APIRouter(prefix="/templates", tags=["templates"])


@router.get("", response_model=list[TemplateOut])
def list_templates(
    user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)
) -> list[TemplateOut]:
    return template_service.list_templates(session, user)
