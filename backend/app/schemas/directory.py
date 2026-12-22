from pydantic import BaseModel

from app.schemas.common import DepartmentRef


class DirectoryUser(BaseModel):
    id: int
    name: str
    role: str
    department_id: int | None
    manager_id: int | None


class SkillOut(BaseModel):
    id: int
    name: str


class DirectoryOut(BaseModel):
    departments: list[DepartmentRef]
    users: list[DirectoryUser]
    skills: list[SkillOut]
