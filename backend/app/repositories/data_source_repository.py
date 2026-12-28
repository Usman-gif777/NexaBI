import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models.data_source import DataSource


class DataSourceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self, project_id: uuid.UUID | None = None, project_ids: Sequence[uuid.UUID] | None = None) -> Sequence[DataSource]:
        stmt = select(DataSource).options(joinedload(DataSource.project), selectinload(DataSource.worksheets))
        if project_id is not None:
            stmt = stmt.where(DataSource.project_id == project_id)
        if project_ids is not None:
            stmt = stmt.where(DataSource.project_id.in_(project_ids))
        stmt = stmt.order_by(DataSource.created_at.desc())
        return self.db.scalars(stmt).unique().all()

    def get(self, data_source_id: uuid.UUID) -> DataSource | None:
        stmt = (
            select(DataSource)
            .options(joinedload(DataSource.project), selectinload(DataSource.worksheets))
            .where(DataSource.id == data_source_id)
        )
        return self.db.scalars(stmt).first()

    def find_by_hash(self, project_id: uuid.UUID, content_hash: str) -> DataSource | None:
        stmt = select(DataSource).where(
            DataSource.project_id == project_id, DataSource.content_hash == content_hash
        )
        return self.db.scalars(stmt).first()

    def add(self, data_source: DataSource) -> DataSource:
        self.db.add(data_source)
        self.db.commit()
        return self.get(data_source.id) or data_source

    def delete(self, data_source: DataSource, *, commit: bool = True) -> None:
        self.db.delete(data_source)
        if commit:
            self.db.commit()

    def expire_all(self) -> None:
        self.db.expire_all()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
