import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProjectStatusLiteral = Literal["active", "archived"]


def _clean_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Name must not be blank.")
    return cleaned


class ProjectBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)
    status: ProjectStatusLiteral = "active"

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _clean_name(value)

    @field_validator("description")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip()


class ProjectCreate(ProjectBase):
    organization_id: uuid.UUID | None = None  # set only at creation; membership is verified by the route


class ProjectUpdate(ProjectBase):
    pass


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID | None = None
    name: str
    description: str
    status: ProjectStatusLiteral
    created_at: datetime
    updated_at: datetime
    data_source_count: int = 0
    total_file_size: int = 0
