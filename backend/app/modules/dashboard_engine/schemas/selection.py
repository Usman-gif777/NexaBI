"""Shared runtime/saved filter shapes (kept dependency-light so `api.py` can import them)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.bi_engine.schemas.common import FieldRef

FilterType = Literal["select", "multi_select", "text", "date_range", "numeric_range"]
FilterScope = Literal["dashboard", "page", "widget"]
SelectionKind = Literal["values", "text", "date_range", "numeric_range"]
MAX_SELECTED_VALUES = 100


class FilterValue(BaseModel):
    """The (optional) preset or runtime value of a filter. Ranges are decimal/ISO-date strings."""

    model_config = ConfigDict(extra="forbid")

    values: list[str | None] | None = Field(default=None, max_length=MAX_SELECTED_VALUES)  # None item = empty
    text: str | None = Field(default=None, max_length=500)
    start: str | None = Field(default=None, max_length=32)
    end: str | None = Field(default=None, max_length=32)
    min: str | None = Field(default=None, max_length=40)
    max: str | None = Field(default=None, max_length=40)


class FilterSelection(BaseModel):
    """An active filter at runtime: a dashboard filter control or a cross-filter click."""

    model_config = ConfigDict(extra="forbid")

    filter_id: uuid.UUID | None = None
    origin: Literal["filter", "cross"] = "filter"
    scope: FilterScope = "dashboard"
    page_id: uuid.UUID | None = None
    widget_id: uuid.UUID | None = None
    worksheet_id: uuid.UUID
    field: FieldRef
    kind: SelectionKind
    value: FilterValue
    source_widget_id: uuid.UUID | None = None  # a cross-filter's source widget is not filtered by it


class DrillState(BaseModel):
    """Where a widget currently is in its configured drill hierarchy (values of the levels above)."""

    model_config = ConfigDict(extra="forbid")

    widget_id: uuid.UUID
    values: list[str | None] = Field(default_factory=list, max_length=4)


class DrillInfo(BaseModel):
    levels: list[str]  # level names, top first
    level: int  # current level index
    level_name: str
    values: list[str | None]  # selected value per level above the current one
    can_drill_down: bool
    next_level: str | None = None


class AppliedFilterInfo(BaseModel):
    filter_id: uuid.UUID | None = None
    origin: Literal["filter", "cross"]
    description: str
    applied: bool
    reason: str | None = None


class FilterDefinitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dashboard_id: uuid.UUID
    page_id: uuid.UUID | None
    widget_id: uuid.UUID | None
    scope: FilterScope
    title: str
    worksheet_id: uuid.UUID | None
    column_id: str
    filter_type: FilterType
    default_value: FilterValue | None
    position: int
    created_at: datetime
    updated_at: datetime


