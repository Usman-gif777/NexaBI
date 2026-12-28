"""Read-only lookups the access layer needs: which project/dashboard/worksheet an id belongs to, who owns it, who it is shared with."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ai import AIConversation
from app.models.bi import KPIDefinition, MeasureDefinition
from app.models.dashboard import (
    Dashboard,
    DashboardFilterDef,
    DashboardPage,
    DashboardWidget,
)
from app.models.data_source import DataSource
from app.models.export import Export
from app.models.project import Project
from app.models.sharing import DashboardShare
from app.models.worksheet import Worksheet


@dataclass(frozen=True)
class Resolved:
    project_id: uuid.UUID
    dashboard_id: uuid.UUID | None = None
    worksheet_id: uuid.UUID | None = None


class AccessRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _ws_project(self, worksheet_id: uuid.UUID) -> uuid.UUID | None:
        return self.db.scalar(
            select(DataSource.project_id).join(Worksheet, Worksheet.data_source_id == DataSource.id).where(Worksheet.id == worksheet_id)
        )

    def _dash_project(self, dashboard_id: uuid.UUID) -> uuid.UUID | None:
        return self.db.scalar(select(Dashboard.project_id).where(Dashboard.id == dashboard_id))

    def resolve(self, kind: str, rid: uuid.UUID) -> Resolved | None:
        """Where an id lives. None when it does not exist."""
        db = self.db
        if kind == "project":
            return Resolved(rid) if db.scalar(select(Project.id).where(Project.id == rid)) else None
        if kind == "data_source":
            p = db.scalar(select(DataSource.project_id).where(DataSource.id == rid))
            return Resolved(p) if p else None
        if kind == "worksheet":
            p = self._ws_project(rid)
            return Resolved(p, worksheet_id=rid) if p else None
        if kind in ("kpi", "measure"):
            model = KPIDefinition if kind == "kpi" else MeasureDefinition
            ws = db.scalar(select(model.worksheet_id).where(model.id == rid))
            p = self._ws_project(ws) if ws else None
            return Resolved(p, worksheet_id=ws) if p else None
        if kind == "dashboard":
            p = self._dash_project(rid)
            return Resolved(p, dashboard_id=rid) if p else None
        if kind in ("page", "widget", "filter", "export"):
            if kind == "page":
                d = db.scalar(select(DashboardPage.dashboard_id).where(DashboardPage.id == rid))
            elif kind == "widget":
                d = db.scalar(
                    select(DashboardPage.dashboard_id).join(DashboardWidget, DashboardWidget.dashboard_page_id == DashboardPage.id).where(DashboardWidget.id == rid)
                )
            elif kind == "filter":
                d = db.scalar(select(DashboardFilterDef.dashboard_id).where(DashboardFilterDef.id == rid))
            else:
                d = db.scalar(select(Export.dashboard_id).where(Export.id == rid))
            p = self._dash_project(d) if d else None
            return Resolved(p, dashboard_id=d) if p and d else None
        if kind == "conversation":
            row = db.execute(select(AIConversation.project_id, AIConversation.dashboard_id).where(AIConversation.id == rid)).first()
            return Resolved(row[0], dashboard_id=row[1]) if row else None
        return None

    def project_owner(self, project_id: uuid.UUID) -> uuid.UUID | None:
        return self.db.scalar(select(Project.owner_id).where(Project.id == project_id))

    def owned_project_ids(self, user_id: uuid.UUID) -> Sequence[uuid.UUID]:
        return self.db.scalars(select(Project.id).where(Project.owner_id == user_id)).all()

    def share_role(self, user_id: uuid.UUID, dashboard_id: uuid.UUID) -> str | None:
        return self.db.scalar(
            select(DashboardShare.role).where(DashboardShare.user_id == user_id, DashboardShare.dashboard_id == dashboard_id)
        )

    def shared_dashboard_ids(self, user_id: uuid.UUID) -> Sequence[uuid.UUID]:
        return self.db.scalars(select(DashboardShare.dashboard_id).where(DashboardShare.user_id == user_id)).all()

    def shared_project_ids(self, user_id: uuid.UUID) -> set[uuid.UUID]:
        rows = self.db.scalars(
            select(Dashboard.project_id).join(DashboardShare, DashboardShare.dashboard_id == Dashboard.id).where(DashboardShare.user_id == user_id)
        ).all()
        return set(rows)

    def shared_worksheet_ids(self, user_id: uuid.UUID) -> set[uuid.UUID]:
        """Worksheets used by dashboards shared with this user (widgets and filters): all a shared user may read data from."""
        dash = select(DashboardShare.dashboard_id).where(DashboardShare.user_id == user_id)
        from_widgets = self.db.scalars(
            select(DashboardWidget.source_worksheet_id)
            .join(DashboardPage, DashboardWidget.dashboard_page_id == DashboardPage.id)
            .where(DashboardPage.dashboard_id.in_(dash), DashboardWidget.source_worksheet_id.is_not(None))
        ).all()
        from_filters = self.db.scalars(
            select(DashboardFilterDef.worksheet_id).where(DashboardFilterDef.dashboard_id.in_(dash), DashboardFilterDef.worksheet_id.is_not(None))
        ).all()
        return {*from_widgets, *from_filters}
