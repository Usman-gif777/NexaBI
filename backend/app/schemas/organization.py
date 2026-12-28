import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

OrgRole = Literal["admin", "member"]


class OrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    first_admin_user_id: uuid.UUID | None = None


class OrganizationRead(BaseModel):
    id: uuid.UUID
    name: str
    role: OrgRole | None = None  # your role (None in the system administrator's list)
    members: int | None = None
    projects: int | None = None


class MemberAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    role: OrgRole = "member"


class MemberRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: OrgRole


class MemberRead(BaseModel):
    user_id: uuid.UUID
    display_name: str
    email: str
    role: OrgRole


class ProjectMove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: uuid.UUID | None  # None = make it a personal project


class ProjectMoved(BaseModel):
    organization_id: uuid.UUID | None
    shares_removed: int
