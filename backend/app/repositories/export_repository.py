import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.export import Export


class ExportRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, export_id: uuid.UUID) -> Export | None:
        return self.db.get(Export, export_id)

    def add(self, e: Export) -> Export:
        self.db.add(e)
        self.db.commit()
        self.db.refresh(e)
        return e

    def expired(self, now: datetime) -> Sequence[Export]:
        return self.db.scalars(select(Export).where(Export.expires_at <= now)).all()

    def delete(self, e: Export) -> None:
        self.db.delete(e)
        self.db.commit()
