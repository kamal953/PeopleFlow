from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import CurrentUser, current_user
from app.db import get_session
from app.idempotency import IdempotencyRequest, idempotency_request
from app.routers.params import Id
from app.schemas.blockers import BlockerCreate, BlockerOut
from app.schemas.tasks import TaskOut, TaskPatch
from app.services import blockers as blocker_service
from app.services import tasks as task_service

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.patch("/{task_id}", response_model=TaskOut)
def patch_task(
    payload: TaskPatch,
    task_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = task_service.patch_task(
        session, user, idem, task_id, payload.action, payload.assignee_id
    )
    return JSONResponse(status_code=status_code, content=body)


@router.post("/{task_id}/blockers", status_code=201, response_model=BlockerOut)
def report_blocker(
    payload: BlockerCreate,
    task_id: Id,
    user: CurrentUser = Depends(current_user),
    idem: IdempotencyRequest = Depends(idempotency_request),
    session: Session = Depends(get_session),
) -> JSONResponse:
    status_code, body = blocker_service.report_blocker(
        session, user, idem, task_id, payload.resolver_department_id, payload.description
    )
    return JSONResponse(status_code=status_code, content=body)
