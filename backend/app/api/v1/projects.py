import uuid

from fastapi import APIRouter, File, Response, UploadFile, status

from app.api.deps import DataSourceServiceDep, DbSession, ProjectServiceDep
from app.api.guard import CurrentUser
from app.repositories.organization_repository import OrganizationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.data_source import DataSourceRead
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from app.services.organization_service import OrganizationService

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectRead])
def list_projects(service: ProjectServiceDep, user: CurrentUser) -> list[ProjectRead]:
    return list(service.list_projects(user.id))


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(data: ProjectCreate, service: ProjectServiceDep, user: CurrentUser, db: DbSession) -> ProjectRead:
    if data.organization_id is not None:
        OrganizationService(OrganizationRepository(db), UserRepository(db)).require_member(user.id, data.organization_id)
    return service.create_project(data, user.id)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: uuid.UUID, service: ProjectServiceDep) -> ProjectRead:
    return service.get_project(project_id)


@router.put("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: uuid.UUID, data: ProjectUpdate, service: ProjectServiceDep
) -> ProjectRead:
    return service.update_project(project_id, data)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: uuid.UUID, service: ProjectServiceDep) -> Response:
    service.delete_project(project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/data-sources",
    response_model=DataSourceRead,
    status_code=status.HTTP_201_CREATED,
)
def upload_data_source(
    project_id: uuid.UUID,
    service: DataSourceServiceDep,
    file: UploadFile = File(...),  # noqa: B008 - FastAPI idiom
) -> DataSourceRead:
    data_source = service.upload(project_id, file.filename, file.file)
    return _to_read(data_source)


def _to_read(data_source) -> DataSourceRead:  # type: ignore[no-untyped-def]
    read = DataSourceRead.model_validate(data_source)
    return read
