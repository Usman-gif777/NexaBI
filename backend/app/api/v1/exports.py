import uuid

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.api.deps import ExportServiceDep, SharingServiceDep
from app.api.guard import CurrentUser
from app.exports.schemas import ExportRead, ExportRequest

router = APIRouter(tags=["exports"])


@router.post("/dashboards/{dashboard_id}/export", response_model=ExportRead, status_code=201)
def create_export(
    dashboard_id: uuid.UUID, body: ExportRequest, svc: ExportServiceDep, user: CurrentUser, sharing: SharingServiceDep
) -> ExportRead:
    """Render the SAVED dashboard to a file. A failed render is returned as a failed export (with its reason) so the
    client can offer a retry; a wrong request (stale version, foreign page) is a 4xx."""
    result = svc.create(dashboard_id, body)
    sharing.audit(dashboard_id, "export_requested", user.id, detail=f"{body.format}, {body.scope}, {result.status}")
    sharing.repo.commit()
    return result


@router.get("/exports/{export_id}", response_model=ExportRead)
def get_export(export_id: uuid.UUID, svc: ExportServiceDep) -> ExportRead:
    return svc.get(export_id)


@router.get("/exports/{export_id}/download")
def download_export(export_id: uuid.UUID, svc: ExportServiceDep) -> FileResponse:
    path, filename, ctype = svc.file_of(export_id)
    return FileResponse(path, media_type=ctype, filename=filename, headers={"Cache-Control": "private, no-store"})
