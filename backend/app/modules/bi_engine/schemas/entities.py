import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.modules.bi_engine.schemas.common import FieldInfo, FormatType
from app.modules.bi_engine.schemas.requests import KPIConfig


class CatalogField(BaseModel):
    id: str
    name: str
    original_name: str | None
    column_reference: str
    position: int
    worksheet_id: str
    worksheet_name: str
    data_type: str
    physical_type: str
    semantic_type: str | None
    suggested_role: Literal["dimension", "measure", "restricted", "unusable"]
    suggestion_reasons: list[str]
    role: Literal["dimension", "measure", "restricted", "unusable"]  # effective role
    role_source: Literal["suggested", "user"]
    allowed_roles: list[str]
    usable: bool
    notes: list[str]
    missing_count: int
    null_pct: float | None
    distinct_count: int
    unique_pct: float | None
    value_unit: str | None
    filter_operators: list[str]
    aggregations: list[str]


class FieldCatalog(BaseModel):
    worksheet_id: str
    worksheet_name: str
    data_source_filename: str
    status: str
    is_truncated: bool
    total_rows: int
    warnings: list[str]
    fields: list[CatalogField]
    measures: list["MeasureRead"]


class RoleUpdate(BaseModel):
    role: Literal["dimension", "measure"] | None  # null = back to the suggestion


class MeasureRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    worksheet_id: uuid.UUID
    name: str
    description: str | None
    expression: str
    referenced_fields: list[dict[str, Any]]
    result_type: str
    format_type: FormatType
    is_active: bool
    issues: list[str] = []
    created_at: datetime
    updated_at: datetime


class MeasureList(BaseModel):
    items: list[MeasureRead]
    total: int
    page: int
    page_size: int


class KPIRead(BaseModel):
    id: uuid.UUID
    worksheet_id: uuid.UUID
    name: str
    description: str | None
    calculation_type: str
    configuration: KPIConfig
    format_type: FormatType
    issues: list[str] = []
    created_at: datetime
    updated_at: datetime


class KPIList(BaseModel):
    items: list[KPIRead]
    total: int
    page: int
    page_size: int


class KPISlot(BaseModel):
    slot: str
    label: str
    accepts: Literal["numeric", "any", "date"]
    default_aggregation: str | None = None


class KPITemplate(BaseModel):
    id: str
    name: str
    category: Literal["basic", "ratio", "comparison"]
    description: str
    calculation_type: Literal["aggregation", "ratio", "comparison"]
    format_type: FormatType
    multiplier: float | None = None
    slots: list[KPISlot]
    notes: str


FieldCatalog.model_rebuild()
__all__ = ["CatalogField", "FieldCatalog", "FieldInfo", "KPIList", "KPIRead", "KPISlot", "KPITemplate",
           "MeasureList", "MeasureRead", "RoleUpdate"]
