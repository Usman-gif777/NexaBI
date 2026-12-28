import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.sharing import DashboardAccessAudit, DashboardShare, DashboardShareLink


class SharingRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # user shares
    def shares_of(self, dashboard_id: uuid.UUID) -> Sequence[DashboardShare]:
        return self.db.scalars(select(DashboardShare).where(DashboardShare.dashboard_id == dashboard_id).order_by(DashboardShare.created_at)).all()

    def share(self, dashboard_id: uuid.UUID, user_id: uuid.UUID) -> DashboardShare | None:
        return self.db.scalars(
            select(DashboardShare).where(DashboardShare.dashboard_id == dashboard_id, DashboardShare.user_id == user_id)
        ).first()

    def add(self, obj: DashboardShare | DashboardShareLink | DashboardAccessAudit) -> None:
        self.db.add(obj)

    def delete(self, obj: DashboardShare) -> None:
        self.db.delete(obj)

    # links
    def links_of(self, dashboard_id: uuid.UUID) -> Sequence[DashboardShareLink]:
        return self.db.scalars(
            select(DashboardShareLink).where(DashboardShareLink.dashboard_id == dashboard_id).order_by(DashboardShareLink.created_at.desc())
        ).all()

    def link(self, link_id: uuid.UUID) -> DashboardShareLink | None:
        return self.db.get(DashboardShareLink, link_id)

    def link_by_hash(self, token_hash: str) -> DashboardShareLink | None:
        return self.db.scalars(select(DashboardShareLink).where(DashboardShareLink.token_hash == token_hash)).first()

    # audit
    def audit_of(self, dashboard_id: uuid.UUID, limit: int) -> Sequence[DashboardAccessAudit]:
        return self.db.scalars(
            select(DashboardAccessAudit).where(DashboardAccessAudit.dashboard_id == dashboard_id)
            .order_by(DashboardAccessAudit.created_at.desc()).limit(limit)
        ).all()

    def touch_link(self, link: DashboardShareLink, when: datetime) -> None:
        link.last_accessed_at = when
        link.access_count = (link.access_count or 0) + 1

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
