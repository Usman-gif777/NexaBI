import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.data_source import DataSource
from app.models.project import Project


class ProjectRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self, owner_id: uuid.UUID | None = None) -> Sequence[Project]:
        stmt = select(Project).order_by(Project.updated_at.desc(), Project.created_at.desc())
        if owner_id is not None:
            stmt = stmt.where(Project.owner_id == owner_id)
        return self.db.scalars(stmt).all()

    def stats(self, project_ids: Sequence[uuid.UUID] | None = None) -> dict[uuid.UUID, tuple[int, int]]:
        """Map project id -> (data source count, total file bytes)."""
        stmt = select(
            DataSource.project_id, func.count(DataSource.id), func.coalesce(func.sum(DataSource.file_size), 0)
        ).group_by(DataSource.project_id)
        if project_ids is not None:
            stmt = stmt.where(DataSource.project_id.in_(project_ids))
        return {pid: (int(count), int(size)) for pid, count, size in self.db.execute(stmt)}

    def names_by_id(self, project_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not project_ids:
            return {}
        stmt = select(Project.id, Project.name).where(Project.id.in_(project_ids))
        return {pid: name for pid, name in self.db.execute(stmt)}

    def get(self, project_id: uuid.UUID) -> Project | None:
        return self.db.get(Project, project_id)

    def add(self, project: Project) -> Project:
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def save(self, project: Project) -> Project:
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete(self, project: Project, *, commit: bool = True) -> None:
        self.db.delete(project)
        if commit:
            self.db.commit()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
