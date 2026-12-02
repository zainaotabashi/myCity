
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    user_id: int = Field(alias="userID")
    name: str
    email: EmailStr

    model_config = ConfigDict(populate_by_name=True)

