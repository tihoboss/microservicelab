
from pydantic import BaseModel, ConfigDict, Field


class AssignmentCreate(BaseModel):
    event_id: int = Field(gt=0)
    team_id: int = Field(gt=0)


class AssignmentResponse(BaseModel):
    id: int
    event_id: int
    team_id: int
    status: str

    model_config = ConfigDict(from_attributes=True)
