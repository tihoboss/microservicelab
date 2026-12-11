
from pydantic import BaseModel, ConfigDict, Field


class VenueCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    address: str = Field(min_length=1, max_length=200)
    capacity: int = Field(gt=0)


class VenueResponse(VenueCreate):
    id: int

    model_config = ConfigDict(from_attributes=True)


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    specialization: str = Field(min_length=1, max_length=100)


class TeamResponse(BaseModel):
    id: int
    name: str
    specialization: str
    status: str

    model_config = ConfigDict(from_attributes=True)
