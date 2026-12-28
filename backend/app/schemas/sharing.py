import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.security import MAX_PASSWORD, MIN_PASSWORD
from app.modules.dashboard_engine.schemas.config import (
    LayoutConfiguration,
    WidgetConfiguration,
)
from app.modules.dashboard_engine.schemas.selection import (
    FilterScope,
    FilterType,
    FilterValue,
)

ShareRole = Literal["viewer", "editor"]
LinkStatus = Literal["active", "expired", "revoked", "disabled"]


class ShareUserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    role: ShareRole


class ShareUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: ShareRole


class ShareUserRead(BaseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: ShareRole
    shared_by_name: str | None
    created_at: datetime
    updated_at: datetime


class LinkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expires_in_days: int | None = Field(default=None, ge=1, le=365)
    password: str | None = Field(default=None, min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)


class LinkUpdate(BaseModel):
    """Only the fields present are changed. `clear_expiry` / `clear_password` remove them; `enabled` pauses the link."""

    model_config = ConfigDict(extra="forbid")

    expires_in_days: int | None = Field(default=None, ge=1, le=365)
    clear_expiry: bool = False
    password: str | None = Field(default=None, min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)
    clear_password: bool = False
    enabled: bool | None = None


class LinkRead(BaseModel):
    """A link as the owner sees it. There is deliberately NO token or hash here: the raw token exists only in `LinkCreated`."""

    id: uuid.UUID
    status: LinkStatus
    enabled: bool
    has_password: bool
    expires_at: datetime | None
    created_at: datetime
    created_by_name: str | None
    last_accessed_at: datetime | None
    access_count: int


class LinkCreated(LinkRead):
    token: str  # shown exactly once; only its hash is stored


class AuditRead(BaseModel):
    id: uuid.UUID
    action: str
    actor_name: str | None
    target_name: str | None
    detail: str
    created_at: datetime


class SharesRead(BaseModel):
    owner_name: str | None
    users: list[ShareUserRead]
    links: list[LinkRead]


# ------------------------------------------------------------------ public (token) viewer
class PublicWidget(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    visualization_type: str
    configuration: WidgetConfiguration
    layout_configuration: LayoutConfiguration
    position: int


class PublicPage(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    position: int
    widgets: list[PublicWidget]


class PublicFilter(BaseModel):
    id: uuid.UUID
    title: str
    filter_type: FilterType
    scope: FilterScope
    page_id: uuid.UUID | None
    widget_id: uuid.UUID | None
    default_value: FilterValue | None


class PublicDashboard(BaseModel):
    """Everything the public viewer needs and nothing internal: no project, worksheet, column or KPI ids, no file names."""

    name: str
    description: str
    last_refreshed_at: datetime | None
    pages: list[PublicPage]
    filters: list[PublicFilter]
    link_expires_at: datetime | None
    read_only: bool = True


class PublicFilterValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filter_id: uuid.UUID
    value: FilterValue


class PublicResultsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_id: uuid.UUID | None = None
    filters: list[PublicFilterValue] = Field(default_factory=list, max_length=40)


class PublicWidgetResultsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filters: list[PublicFilterValue] = Field(default_factory=list, max_length=40)
    table_page: int = Field(default=1, ge=1)
    table_page_size: int | None = Field(default=None, ge=5, le=100)
    table_sort: str | None = Field(default=None, max_length=64)
    table_sort_dir: Literal["asc", "desc"] = "asc"
