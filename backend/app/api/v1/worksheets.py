import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import WorksheetServiceDep
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.schemas.worksheet import (
    ColumnProfileRead,
    ColumnRead,
    HeaderDetectionRead,
    HeaderUpdate,
    PreviewRead,
    SelectionUpdate,
    WorksheetProfileRead,
    WorksheetRead,
)

router = APIRouter(prefix="/worksheets", tags=["worksheets"])


class PaginationError(AppError):
    status_code = 422
    code = "invalid_pagination"


@router.get("/{worksheet_id}", response_model=WorksheetRead)
def get_worksheet(worksheet_id: uuid.UUID, service: WorksheetServiceDep) -> WorksheetRead:
    return WorksheetRead.model_validate(service.get(worksheet_id))


@router.patch("/{worksheet_id}/selection", response_model=WorksheetRead)
def update_selection(worksheet_id: uuid.UUID, body: SelectionUpdate, service: WorksheetServiceDep) -> WorksheetRead:
    return WorksheetRead.model_validate(service.set_selection(worksheet_id, body.is_selected))


@router.get("/{worksheet_id}/preview", response_model=PreviewRead)
def preview(
    worksheet_id: uuid.UUID,
    service: WorksheetServiceDep,
    page: Annotated[int, Query()] = 1,
    page_size: Annotated[int | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> PreviewRead:
    s = get_settings()
    size = page_size if page_size is not None else s.default_preview_page_size
    if page < 1:
        raise PaginationError("page must be 1 or greater.")
    if size < 1 or size > s.max_preview_page_size:
        raise PaginationError(f"page_size must be between 1 and {s.max_preview_page_size}.")
    return service.preview(worksheet_id, page, size, search)


@router.get("/{worksheet_id}/header-detection", response_model=HeaderDetectionRead)
def header_detection(worksheet_id: uuid.UUID, service: WorksheetServiceDep) -> HeaderDetectionRead:
    return service.header_detection(worksheet_id)


@router.patch("/{worksheet_id}/header", response_model=WorksheetRead)
def update_header(worksheet_id: uuid.UUID, body: HeaderUpdate, service: WorksheetServiceDep) -> WorksheetRead:
    return WorksheetRead.model_validate(service.set_header(worksheet_id, body.header_row))


@router.get("/{worksheet_id}/profile", response_model=WorksheetProfileRead)
def profile(worksheet_id: uuid.UUID, service: WorksheetServiceDep) -> WorksheetProfileRead:
    return service.profile(worksheet_id)


@router.get("/{worksheet_id}/columns", response_model=list[ColumnRead])
def columns(worksheet_id: uuid.UUID, service: WorksheetServiceDep) -> list[ColumnRead]:
    return [ColumnRead.model_validate(c) for c in service.columns(worksheet_id)]


@router.get("/{worksheet_id}/columns/{column_id}/profile", response_model=ColumnProfileRead)
def column_profile(worksheet_id: uuid.UUID, column_id: uuid.UUID, service: WorksheetServiceDep) -> ColumnProfileRead:
    return service.column_profile(worksheet_id, column_id)


@router.post("/{worksheet_id}/reprocess", response_model=WorksheetRead)
def reprocess(worksheet_id: uuid.UUID, service: WorksheetServiceDep) -> WorksheetRead:
    return WorksheetRead.model_validate(service.reprocess_worksheet(worksheet_id))
