from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.models import Initiative, Task, User
from app.schemas.auth import UserOut
from app.schemas.handoffs import InitiativeRef
from app.schemas.work import WorkOut, WorkTaskOut
from app.services import blockers, development, handoffs, participations


def my_work(session: Session, user: CurrentUser) -> WorkOut:
    me = session.execute(
        select(User).where(User.id == user.id, User.org_id == user.org_id)
    ).scalar_one()

    task_rows = session.execute(
        select(Task, Initiative)
        .join(Initiative, and_(Initiative.id == Task.initiative_id, Initiative.org_id == Task.org_id))
        .where(Task.org_id == user.org_id, Task.assignee_id == user.id)
        .order_by(Task.due_date, Task.id)
    ).all()

    return WorkOut(
        user=UserOut(
            id=me.id, name=me.name, email=me.email, role=me.role, department_id=me.department_id
        ),
        tasks=[
            WorkTaskOut(
                id=t.id,
                title=t.title,
                status=t.status,
                due_date=t.due_date,
                initiative=InitiativeRef(id=i.id, title=i.title),
            )
            for t, i in task_rows
        ],
        handoffs=handoffs.handoffs_for_user(session, user),
        blockers_to_resolve=blockers.blockers_user_can_resolve(session, user),
        nominations=participations.nominations_for_user(session, user),
        development=development.records_for_user(session, user),
        team_development=development.records_for_team(session, user),
    )
