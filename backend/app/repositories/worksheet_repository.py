import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.worksheet import Worksheet, WorksheetColumn


class WorksheetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_for_source(self, data_source_id: uuid.UUID) -> Sequence[Worksheet]:
        stmt = select(Worksheet).where(Worksheet.data_source_id == data_source_id).order_by(Worksheet.position)
        return self.db.scalars(stmt).all()

    def get(self, worksheet_id: uuid.UUID) -> Worksheet | None:
        stmt = (
            select(Worksheet)
            .options(
                selectinload(Worksheet.columns).selectinload(WorksheetColumn.profile),
                selectinload(Worksheet.profile),
            )
            .where(Worksheet.id == worksheet_id)
        )
        return self.db.scalars(stmt).first()

    def add(self, worksheet: Worksheet) -> None:
        self.db.add(worksheet)

    def delete(self, worksheet: Worksheet) -> None:
        self.db.delete(worksheet)

    def flush(self) -> None:
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
