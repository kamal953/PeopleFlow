from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    department_id: int | None


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
