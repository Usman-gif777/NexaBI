import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.dashboard import (
    Dashboard,
    DashboardFilterDef,
    DashboardPage,
    DashboardWidget,
)


class DashboardRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    # dashboards ------------------------------------------------------------------------
    def _filtered(
        self, stmt, *, project_id: uuid.UUID | None, status: str | None, q: str | None,
        visible: tuple[Sequence[uuid.UUID], Sequence[uuid.UUID]] | None = None,
    ):  # type: ignore[no-untyped-def]
        if visible is not None:  # (owned project ids, dashboard ids shared with the user)
            stmt = stmt.where(Dashboard.project_id.in_(visible[0]) | Dashboard.id.in_(visible[1]))
        if project_id is not None:
            stmt = stmt.where(Dashboard.project_id == project_id)
        if status:
            stmt = stmt.where(Dashboard.status == status)
        if q:
            like = f"%{q.lower()}%"
            stmt = stmt.where(
                func.lower(Dashboard.name).like(like)
                | func.lower(Dashboard.description).like(like)
            )
        return stmt

    def list(
        self,
        *,
        project_id: uuid.UUID | None,
        status: str | None,
        q: str | None,
        offset: int,
        limit: int,
        visible: tuple[Sequence[uuid.UUID], Sequence[uuid.UUID]] | None = None,
    ) -> Sequence[Dashboard]:
        stmt = self._filtered(
            select(Dashboard), project_id=project_id, status=status, q=q, visible=visible
        )
        stmt = (
            stmt.order_by(Dashboard.updated_at.desc(), Dashboard.name)
            .offset(offset)
            .limit(limit)
        )
        return self.db.scalars(stmt).all()

    def count(
        self, *, project_id: uuid.UUID | None, status: str | None, q: str | None,
        visible: tuple[Sequence[uuid.UUID], Sequence[uuid.UUID]] | None = None,
    ) -> int:
        stmt = self._filtered(
            select(func.count(Dashboard.id)), project_id=project_id, status=status, q=q, visible=visible
        )
        return int(self.db.scalar(stmt) or 0)

    def counts(
        self, dashboard_ids: Sequence[uuid.UUID]
    ) -> dict[uuid.UUID, tuple[int, int]]:
        """dashboard id -> (page count, widget count) in two grouped queries (no N+1)."""
        pages = {
            row[0]: row[1]
            for row in self.db.execute(
                select(DashboardPage.dashboard_id, func.count(DashboardPage.id))
                .where(DashboardPage.dashboard_id.in_(dashboard_ids))
                .group_by(DashboardPage.dashboard_id)
            )
        }
        widgets = {
            row[0]: row[1]
            for row in self.db.execute(
                select(DashboardPage.dashboard_id, func.count(DashboardWidget.id))
                .join(
                    DashboardWidget,
                    DashboardWidget.dashboard_page_id == DashboardPage.id,
                )
                .where(DashboardPage.dashboard_id.in_(dashboard_ids))
                .group_by(DashboardPage.dashboard_id)
            )
        }
        return {
            i: (int(pages.get(i, 0)), int(widgets.get(i, 0))) for i in dashboard_ids
        }

    def get(self, dashboard_id: uuid.UUID) -> Dashboard | None:
        stmt = (
            select(Dashboard)
            .where(Dashboard.id == dashboard_id)
            .options(
                selectinload(Dashboard.pages).selectinload(DashboardPage.widgets),
                selectinload(Dashboard.filters),
            )
        )
        return self.db.scalars(stmt).first()

    def get_basic(self, dashboard_id: uuid.UUID) -> Dashboard | None:
        return self.db.get(Dashboard, dashboard_id)

    def add(self, obj: Dashboard | DashboardPage | DashboardWidget | DashboardFilterDef) -> None:
        self.db.add(obj)

    def delete(self, obj: Dashboard | DashboardPage | DashboardWidget | DashboardFilterDef) -> None:
        self.db.delete(obj)

    def flush(self) -> None:
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def expire_all(self) -> None:
        self.db.expire_all()

    # pages / widgets --------------------------------------------------------------------
    def get_page(self, page_id: uuid.UUID) -> DashboardPage | None:
        stmt = (
            select(DashboardPage)
            .where(DashboardPage.id == page_id)
            .options(
                selectinload(DashboardPage.widgets),
                selectinload(DashboardPage.dashboard),
            )
        )
        return self.db.scalars(stmt).first()

    def pages_of(self, dashboard_id: uuid.UUID) -> Sequence[DashboardPage]:
        stmt = (
            select(DashboardPage)
            .where(DashboardPage.dashboard_id == dashboard_id)
            .options(selectinload(DashboardPage.widgets))
            .order_by(DashboardPage.position)
        )
        return self.db.scalars(stmt).all()

    def get_widget(self, widget_id: uuid.UUID) -> DashboardWidget | None:
        stmt = (
            select(DashboardWidget)
            .where(DashboardWidget.id == widget_id)
            .options(
                selectinload(DashboardWidget.page).selectinload(DashboardPage.dashboard)
            )
        )
        return self.db.scalars(stmt).first()

    # filters / id ownership --------------------------------------------------------------
    def filters_of(self, dashboard_id: uuid.UUID) -> Sequence[DashboardFilterDef]:
        stmt = (
            select(DashboardFilterDef)
            .where(DashboardFilterDef.dashboard_id == dashboard_id)
            .order_by(DashboardFilterDef.position)
        )
        return self.db.scalars(stmt).all()

    def get_filter(self, filter_id: uuid.UUID) -> DashboardFilterDef | None:
        return self.db.get(DashboardFilterDef, filter_id)

    def ids_owned_elsewhere(
        self,
        dashboard_id: uuid.UUID,
        page_ids: Sequence[uuid.UUID],
        widget_ids: Sequence[uuid.UUID],
        filter_ids: Sequence[uuid.UUID],
    ) -> set[uuid.UUID]:
        """Client-supplied ids that already belong to a different dashboard (never reused or stolen)."""
        found: set[uuid.UUID] = set()
        if page_ids:
            found.update(self.db.scalars(
                select(DashboardPage.id).where(
                    DashboardPage.id.in_(page_ids), DashboardPage.dashboard_id != dashboard_id
                )
            ))
        if widget_ids:
            found.update(self.db.scalars(
                select(DashboardWidget.id)
                .join(DashboardPage, DashboardPage.id == DashboardWidget.dashboard_page_id)
                .where(DashboardWidget.id.in_(widget_ids), DashboardPage.dashboard_id != dashboard_id)
            ))
        if filter_ids:
            found.update(self.db.scalars(
                select(DashboardFilterDef.id).where(
                    DashboardFilterDef.id.in_(filter_ids), DashboardFilterDef.dashboard_id != dashboard_id
                )
            ))
        return found
