import uuid

from fastapi import APIRouter, Response, status
from fastapi.responses import FileResponse

from app.api.deps import DataSourceServiceDep, WorksheetServiceDep
from app.api.guard import AccessServiceDep, CurrentUser
from app.core.exceptions import NotFoundError
from app.schemas.data_source import DataSourceRead
from app.schemas.worksheet import ProcessResponse, WorksheetRead
from app.services.access_service import NOT_FOUND

router = APIRouter(prefix="/data-sources", tags=["data-sources"])


@router.get("", response_model=list[DataSourceRead])
def list_data_sources(
    service: DataSourceServiceDep, user: CurrentUser, access: AccessServiceDep, project_id: uuid.UUID | None = None
) -> list[DataSourceRead]:
    if project_id is not None and not access.owns_project(user.id, project_id):
        raise NotFoundError(NOT_FOUND)  # same answer whether it does not exist or is someone else's
    owned = access.visible_project_ids(user.id)  # only your own projects' files, never someone else's
    return [DataSourceRead.model_validate(d) for d in service.list(project_id, owned)]


@router.get("/{data_source_id}", response_model=DataSourceRead)
def get_data_source(data_source_id: uuid.UUID, service: DataSourceServiceDep) -> DataSourceRead:
    return DataSourceRead.model_validate(service.get(data_source_id))


@router.delete("/{data_source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_data_source(data_source_id: uuid.UUID, service: DataSourceServiceDep) -> Response:
    service.delete(data_source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{data_source_id}/download")
def download_data_source(data_source_id: uuid.UUID, service: DataSourceServiceDep) -> FileResponse:
    data_source, path = service.download_path(data_source_id)
    return FileResponse(
        path,
        media_type=data_source.mime_type,
        filename=data_source.original_filename,  # sent as an attachment, never rendered inline
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.post("/{data_source_id}/process", response_model=ProcessResponse)
def process_data_source(data_source_id: uuid.UUID, service: WorksheetServiceDep) -> ProcessResponse:
    """Synchronous for now; the outcome is reported in data_source.status (failed files return 200)."""
    ds = service.process(data_source_id)
    return ProcessResponse(
        data_source=DataSourceRead.model_validate(ds),
        worksheets=[WorksheetRead.model_validate(w) for w in service.list_for_source(data_source_id)],
    )


@router.get("/{data_source_id}/worksheets", response_model=list[WorksheetRead])
def list_worksheets(data_source_id: uuid.UUID, service: WorksheetServiceDep) -> list[WorksheetRead]:
    return [WorksheetRead.model_validate(w) for w in service.list_for_source(data_source_id)]
