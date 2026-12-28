import logging
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import BinaryIO

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, StorageError
from app.models.data_source import DataSource, DataSourceStatus
from app.repositories.data_source_repository import DataSourceRepository
from app.repositories.project_repository import ProjectRepository
from app.services.file_validation import (
    ALLOWED_TYPES,
    detect_extension,
    sanitize_filename,
    validate_content,
)
from app.services.project_service import project_prefix
from app.storage.base import StorageService

logger = logging.getLogger(__name__)


class DataSourceService:
    def __init__(
        self,
        repository: DataSourceRepository,
        projects: ProjectRepository,
        storage: StorageService,
    ) -> None:
        self.repository = repository
        self.projects = projects
        self.storage = storage

    def list(self, project_id: uuid.UUID | None = None, project_ids: Sequence[uuid.UUID] | None = None) -> Sequence[DataSource]:
        if project_id is not None and self.projects.get(project_id) is None:
            raise NotFoundError(f"Project {project_id} was not found.")
        return self.repository.list(project_id, project_ids)

    def get(self, data_source_id: uuid.UUID) -> DataSource:
        data_source = self.repository.get(data_source_id)
        if data_source is None:
            raise NotFoundError(f"Data source {data_source_id} was not found.")
        return data_source

    def upload(self, project_id: uuid.UUID, filename: str | None, stream: BinaryIO) -> DataSource:
        if self.projects.get(project_id) is None:
            raise NotFoundError(f"Project {project_id} was not found.")

        original = sanitize_filename(filename)
        extension = detect_extension(original)
        file_id = uuid.uuid4()
        stored_filename = f"{file_id}.{extension}"  # generated; client input never reaches the path
        key = f"{project_prefix(project_id)}/{stored_filename}"

        stored = self.storage.save(key, stream, get_settings().max_upload_size_bytes)
        try:
            validate_content(self.storage, key, extension)
            if self.repository.find_by_hash(project_id, stored.sha256) is not None:
                raise ConflictError("This exact file has already been uploaded to the project.")
            data_source = DataSource(
                id=file_id,
                project_id=project_id,
                original_filename=original,
                stored_filename=stored_filename,
                file_extension=extension,
                mime_type=ALLOWED_TYPES[extension].mime_type,
                file_size=stored.size,
                content_hash=stored.sha256,
                storage_key=key,
                status=DataSourceStatus.UPLOADED.value,
            )
            saved = self.repository.add(data_source)
        except IntegrityError as exc:
            self.repository.rollback()
            self._discard(key)
            raise ConflictError("This exact file has already been uploaded to the project.") from exc
        except Exception:
            self.repository.rollback()
            self._discard(key)  # never leave an orphan file behind a failed upload
            raise
        logger.info("Data source uploaded", extra={"context": {"data_source_id": str(saved.id)}})
        return saved

    def _discard(self, key: str) -> None:
        try:
            self.storage.delete(key)
        except StorageError:
            logger.exception("Could not remove file after failed upload")

    def delete(self, data_source_id: uuid.UUID) -> None:
        data_source = self.get(data_source_id)
        staged = self.storage.stage_delete(data_source.storage_key)
        try:
            self.repository.delete(data_source)
        except SQLAlchemyError as exc:
            self.repository.rollback()
            staged.rollback()
            logger.exception("Data source delete failed; file restored")
            raise StorageError("Could not delete the data source; no changes were made.") from exc
        logger.info("Data source deleted", extra={"context": {"data_source_id": str(data_source_id)}})
        staged.commit()

    def download_path(self, data_source_id: uuid.UUID) -> tuple[DataSource, Path]:
        data_source = self.get(data_source_id)
        if not self.storage.exists(data_source.storage_key):
            raise NotFoundError("The stored file is missing from storage.")
        return data_source, self.storage.resolve_local_path(data_source.storage_key)
