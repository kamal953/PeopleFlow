from typing import Annotated

from pydantic import BaseModel, Field

# An id given in a request body; must fit in a PostgreSQL BIGINT.
BodyId = Annotated[int, Field(ge=1, le=2**63 - 1)]


class PersonRef(BaseModel):
    id: int
    name: str


class DepartmentRef(BaseModel):
    id: int
    name: str


class InitiativeRef(BaseModel):
    id: int
    title: str
