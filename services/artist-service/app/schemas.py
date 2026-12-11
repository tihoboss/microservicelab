
from pydantic import BaseModel, ConfigDict, Field


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    genre: str = Field(min_length=1, max_length=100)
    manager_name: str = Field(min_length=1, max_length=100)


class GroupResponse(BaseModel):
    id: int
    name: str
    genre: str
    manager_name: str
    status: str

    model_config = ConfigDict(from_attributes=True)


class MemberCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    role: str = Field(min_length=1, max_length=100)


class MemberResponse(BaseModel):
    id: int
    name: str
    role: str
    group_id: int

    model_config = ConfigDict(from_attributes=True)
