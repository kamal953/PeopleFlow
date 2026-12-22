"""Read-only directory of the caller's organization, for form pickers.

Any signed-in user may read it. Emails and other personal fields are left out.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.models import Department, Skill, User
from app.schemas.common import DepartmentRef
from app.schemas.directory import DirectoryOut, DirectoryUser, SkillOut


def get_directory(session: Session, user: CurrentUser) -> DirectoryOut:
    departments = session.execute(
        select(Department).where(Department.org_id == user.org_id).order_by(Department.name, Department.id)
    ).scalars()
    users = session.execute(
        select(User).where(User.org_id == user.org_id).order_by(User.name, User.id)
    ).scalars()
    return DirectoryOut(
        departments=[DepartmentRef(id=d.id, name=d.name) for d in departments],
        users=[
            DirectoryUser(
                id=u.id, name=u.name, role=u.role, department_id=u.department_id, manager_id=u.manager_id
            )
            for u in users
        ],
        skills=[
            SkillOut(id=s.id, name=s.name)
            for s in session.execute(
                select(Skill).where(Skill.org_id == user.org_id).order_by(Skill.name, Skill.id)
            ).scalars()
        ],
    )
