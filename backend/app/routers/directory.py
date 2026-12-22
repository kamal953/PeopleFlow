from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.schemas.directory import DirectoryOut
from app.services import directory as directory_service

router = APIRouter(prefix="/directory", tags=["directory"])


@router.get("", response_model=DirectoryOut)
def get_directory(
    user: CurrentUser = Depends(current_user), session: Session = Depends(get_session)
) -> DirectoryOut:
    return directory_service.get_directory(session, user)
