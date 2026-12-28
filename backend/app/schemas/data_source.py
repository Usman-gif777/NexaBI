import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class DataSourceRead(BaseModel):
    """Public representation. Deliberately omits stored_filename, storage_key and content_hash."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    project_name: str
    original_filename: str
    file_extension: Literal["xlsx", "xls", "csv"]
    mime_type: str
    file_size: int
    status: Literal["uploaded", "pending", "processing", "processed", "partially_processed", "failed"]
    worksheet_count: int = 0
    processing_started_at: datetime | None = None
    processing_completed_at: datetime | None = None
    processing_error: str | None = None
    created_at: datetime
    updated_at: datetime
