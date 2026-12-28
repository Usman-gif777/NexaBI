import logging
import uuid
from collections.abc import Sequence

from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import NotFoundError, StorageError
from app.models.project import Project
from app.repositories.project_repository import ProjectRepository
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from app.storage.base import StorageService

logger = logging.getLogger(__name__)


def project_prefix(project_id: uuid.UUID) -> str:
    return f"projects/{project_id}"


class ProjectService:
    def __init__(self, repository: ProjectRepository, storage: StorageService) -> None:
        self.repository = repository
        self.storage = storage

    def _read(self, project: Project, stats: tuple[int, int] | None = None) -> ProjectRead:
        count, size = stats if stats is not None else self.repository.stats([project.id]).get(project.id, (0, 0))
        read = ProjectRead.model_validate(project)
        return read.model_copy(update={"data_source_count": count, "total_file_size": size})

    def list_projects(self, owner_id: uuid.UUID | None = None) -> Sequence[ProjectRead]:
        projects = self.repository.list(owner_id)
        stats = self.repository.stats()
        return [self._read(p, stats.get(p.id, (0, 0))) for p in projects]

    def _get(self, project_id: uuid.UUID) -> Project:
        project = self.repository.get(project_id)
        if project is None:
            raise NotFoundError(f"Project {project_id} was not found.")
        return project

    def get_project(self, project_id: uuid.UUID) -> ProjectRead:
        return self._read(self._get(project_id))

    def create_project(self, data: ProjectCreate, owner_id: uuid.UUID | None = None) -> ProjectRead:
        project = self.repository.add(Project(**data.model_dump(), owner_id=owner_id))
        logger.info("Project created", extra={"context": {"project_id": str(project.id)}})
        return self._read(project, (0, 0))

    def update_project(self, project_id: uuid.UUID, data: ProjectUpdate) -> ProjectRead:
        project = self._get(project_id)
        for field, value in data.model_dump().items():
            setattr(project, field, value)
        saved = self.repository.save(project)
        logger.info("Project updated", extra={"context": {"project_id": str(project_id)}})
        return self._read(saved)

    def delete_project(self, project_id: uuid.UUID) -> None:
        """Delete a project, its data source rows and its stored files.

        1. Stage the project's storage directory (atomic rename into quarantine).
        2. Delete DB rows in one transaction; on failure restore the files.
        3. Purge the quarantine. If that fails, report it instead of claiming success.
        """
        project = self._get(project_id)
        staged = self.storage.stage_delete(project_prefix(project_id))
        try:
            self.repository.delete(project)
        except SQLAlchemyError as exc:
            self.repository.rollback()
            staged.rollback()
            logger.exception("Project delete failed; files restored")
            raise StorageError("Could not delete the project; no changes were made.") from exc
        logger.info("Project deleted", extra={"context": {"project_id": str(project_id)}})
        staged.commit()
