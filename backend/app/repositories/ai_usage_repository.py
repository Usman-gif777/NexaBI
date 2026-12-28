import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.ai import AIUsage

# Rows that really reached the provider. "blocked" rows were refused locally and cost nothing.
SENT_STATUSES = ("success", "error")


class AIUsageRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, row: AIUsage) -> AIUsage:
        self.db.add(row)
        self.db.flush()
        return row

    def count_sent(self, since: datetime, until: datetime, user_id: uuid.UUID | None = None) -> int:
        stmt = select(func.count(AIUsage.id)).where(
            AIUsage.status.in_(SENT_STATUSES),
            AIUsage.created_at >= since,
            AIUsage.created_at < until,
        )
        if user_id is not None:
            stmt = stmt.where(AIUsage.user_id == user_id)
        return int(self.db.scalar(stmt) or 0)

    def rows_between(
        self, since: datetime | None, until: datetime | None, user_id: uuid.UUID | None = None
    ) -> Sequence[AIUsage]:
        stmt = select(AIUsage).order_by(AIUsage.created_at)
        if user_id is not None:
            stmt = stmt.where(AIUsage.user_id == user_id)
        if since is not None:
            stmt = stmt.where(AIUsage.created_at >= since)
        if until is not None:
            stmt = stmt.where(AIUsage.created_at < until)
        return self.db.scalars(stmt).all()

    def latest(self, request_type: str, statuses: Sequence[str]) -> AIUsage | None:
        stmt = (
            select(AIUsage)
            .where(AIUsage.request_type == request_type, AIUsage.status.in_(statuses))
            .order_by(AIUsage.created_at.desc())
            .limit(1)
        )
        return self.db.scalars(stmt).first()

    def retag(self, usage_id, request_type: str) -> None:  # type: ignore[no-untyped-def]
        row = self.db.get(AIUsage, usage_id)
        if row is not None:
            row.request_type = request_type
            self.db.commit()

    def latest_error(self) -> AIUsage | None:
        stmt = (
            select(AIUsage)
            .where(AIUsage.status == "error")
            .order_by(AIUsage.created_at.desc())
            .limit(1)
        )
        return self.db.scalars(stmt).first()

    def page(
        self, page: int, page_size: int, status: str | None, user_id: uuid.UUID | None = None
    ) -> tuple[Sequence[AIUsage], int]:
        base = select(AIUsage)
        count = select(func.count(AIUsage.id))
        if user_id is not None:
            base = base.where(AIUsage.user_id == user_id)
            count = count.where(AIUsage.user_id == user_id)
        if status:
            base = base.where(AIUsage.status == status)
            count = count.where(AIUsage.status == status)
        rows = self.db.scalars(
            base.order_by(AIUsage.created_at.desc(), AIUsage.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return rows, int(self.db.scalar(count) or 0)
