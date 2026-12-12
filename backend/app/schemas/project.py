from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ProjectStatus


class ProjectCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = ""
    domain: str = Field(default="software", max_length=120)
    target_deadline: date | None = None


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    domain: str | None = Field(default=None, max_length=120)
    target_deadline: date | None = None
    status: ProjectStatus | None = None


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    title: str
    description: str
    domain: str
    target_deadline: date | None
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime
