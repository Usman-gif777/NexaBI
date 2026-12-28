"""Dashboard Service: persistence and management of dashboards, pages and widgets.

Widget semantics are checked by `WidgetValidator` against real worksheets and Phase 3 definitions
before anything is stored. Calculation results are never stored.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import TypeAdapter

from app.core.exceptions import ConflictError, NotFoundError
from app.models.dashboard import Dashboard, DashboardPage, DashboardWidget
from app.modules.dashboard_engine.layouts.engine import has_overlap, next_position
from app.modules.dashboard_engine.schemas.api import (
    DashboardConfiguration,
    DashboardCreate,
    DashboardList,
    DashboardRead,
    DashboardSummary,
    DashboardUpdate,
    PageBody,
    PageRead,
    PageReorder,
    WidgetRead,
)
from app.modules.dashboard_engine.schemas.config import (
    LayoutConfiguration,
    WidgetBody,
    widget_type_for,
)
from app.modules.dashboard_engine.schemas.selection import FilterDefinitionRead
from app.modules.dashboard_engine.validators.widget_validator import (
    InvalidWidgetError,
    ResolvedWidget,
    WidgetValidator,
)
from app.repositories.dashboard_repository import DashboardRepository
from app.repositories.project_repository import ProjectRepository

_LAYOUT = TypeAdapter(LayoutConfiguration)
DEFAULT_PAGE_NAME = "Overview"


def _now() -> datetime:
    return datetime.now(UTC)


class DashboardService:
    def __init__(
        self, repo: DashboardRepository, projects: ProjectRepository, validator: WidgetValidator
    ) -> None:
        self.repo, self.projects, self.validator = repo, projects, validator

    # ------------------------------------------------------------------ lookups ----------
    def _dashboard(self, dashboard_id: uuid.UUID) -> Dashboard:
        d = self.repo.get(dashboard_id)
        if d is None:
            raise NotFoundError(f"Dashboard {dashboard_id} was not found.")
        return d

    def _page(self, page_id: uuid.UUID) -> DashboardPage:
        p = self.repo.get_page(page_id)
        if p is None:
            raise NotFoundError(f"Dashboard page {page_id} was not found.")
        return p

    def widget_model(self, widget_id: uuid.UUID) -> DashboardWidget:
        w = self.repo.get_widget(widget_id)
        if w is None:
            raise NotFoundError(f"Widget {widget_id} was not found.")
        return w

    def _touch(self, dashboard: Dashboard) -> None:
        dashboard.config_version += 1
        dashboard.updated_at = _now()

    # ------------------------------------------------------------------ dashboards -------
    def _summaries(self, items: Sequence[Dashboard]) -> list[DashboardSummary]:
        ids = [d.id for d in items]
        counts = self.repo.counts(ids)
        names = self.projects.names_by_id(list({d.project_id for d in items}))
        return [
            DashboardSummary(
                id=d.id, project_id=d.project_id, project_name=names.get(d.project_id, ""), name=d.name,
                description=d.description, status=d.status,  # type: ignore[arg-type]
                page_count=counts[d.id][0], widget_count=counts[d.id][1], created_at=d.created_at,
                updated_at=d.updated_at, last_refreshed_at=d.last_refreshed_at,
            )
            for d in items
        ]

    def list_page(
        self, *, project_id: uuid.UUID | None, status: str | None, q: str | None, page: int, page_size: int,
        visible: tuple[Sequence[uuid.UUID], Sequence[uuid.UUID]] | None = None,
    ) -> DashboardList:
        q = q.strip() if q else None
        total = self.repo.count(project_id=project_id, status=status, q=q or None, visible=visible)
        items = self.repo.list(
            project_id=project_id, status=status, q=q or None, offset=(page - 1) * page_size, limit=page_size,
            visible=visible,
        )
        return DashboardList(items=self._summaries(items), total=total, page=page, page_size=page_size)

    def read(self, dashboard_id: uuid.UUID) -> DashboardRead:
        return self._read(self._dashboard(dashboard_id))

    def _read(self, d: Dashboard) -> DashboardRead:
        summary = self._summaries([d])[0]
        return DashboardRead(
            **summary.model_dump(), config_version=d.config_version, last_generated_at=d.last_generated_at,
            generation_config=d.generation_config, pages=[PageRead.model_validate(p) for p in d.pages],
            filters=[FilterDefinitionRead.model_validate(f) for f in d.filters],
        )

    # public helpers for the builder service
    def model(self, dashboard_id: uuid.UUID) -> Dashboard:
        return self._dashboard(dashboard_id)

    def to_read(self, d: Dashboard) -> DashboardRead:
        return self._read(d)

    def touch(self, d: Dashboard) -> None:
        self._touch(d)

    def configuration(self, dashboard_id: uuid.UUID) -> DashboardConfiguration:
        d = self._dashboard(dashboard_id)
        return DashboardConfiguration(
            dashboard_id=d.id, config_version=d.config_version, last_generated_at=d.last_generated_at,
            generation_config=d.generation_config, pages=[PageRead.model_validate(p) for p in d.pages],
            filters=[FilterDefinitionRead.model_validate(f) for f in d.filters],
        )

    def project_id_of(self, dashboard_id: uuid.UUID) -> uuid.UUID:
        return self._dashboard(dashboard_id).project_id

    def _require_project(self, project_id: uuid.UUID) -> None:
        if self.projects.get(project_id) is None:
            raise NotFoundError(f"Project {project_id} was not found.")

    def create(self, body: DashboardCreate) -> DashboardRead:
        self._require_project(body.project_id)
        d = Dashboard(project_id=body.project_id, name=body.name, description=body.description.strip(), status=body.status)
        d.pages.append(DashboardPage(name=DEFAULT_PAGE_NAME, position=0))
        self.repo.add(d)
        self.repo.commit()
        return self.read(d.id)

    def update(self, dashboard_id: uuid.UUID, body: DashboardUpdate) -> DashboardRead:
        d = self._dashboard(dashboard_id)
        d.name, d.description, d.status = body.name, body.description.strip(), body.status
        d.updated_at = _now()
        self.repo.commit()
        return self.read(dashboard_id)

    def delete(self, dashboard_id: uuid.UUID) -> None:
        """Removes only the dashboard, its pages and widgets. Projects, files, worksheets,
        KPI definitions and measures are untouched (widgets hold references, not ownership)."""
        d = self._dashboard(dashboard_id)
        self.repo.delete(d)
        self.repo.commit()

    # ------------------------------------------------------------------ pages ------------
    def list_pages(self, dashboard_id: uuid.UUID) -> list[PageRead]:
        self._dashboard(dashboard_id)
        return [PageRead.model_validate(p) for p in self.repo.pages_of(dashboard_id)]

    def create_page(self, dashboard_id: uuid.UUID, body: PageBody) -> PageRead:
        d = self._dashboard(dashboard_id)
        position = max((p.position for p in d.pages), default=-1) + 1
        page = DashboardPage(dashboard_id=d.id, name=body.name, description=body.description.strip(), position=position)
        self.repo.add(page)
        self._touch(d)
        self.repo.commit()
        return PageRead.model_validate(self._page(page.id))

    def update_page(self, page_id: uuid.UUID, body: PageBody) -> PageRead:
        page = self._page(page_id)
        page.name, page.description = body.name, body.description.strip()
        self._touch(page.dashboard)
        self.repo.commit()
        return PageRead.model_validate(self._page(page_id))

    def delete_page(self, page_id: uuid.UUID) -> None:
        page = self._page(page_id)
        d = self._dashboard(page.dashboard_id)
        if len(d.pages) <= 1:
            raise ConflictError("A dashboard needs at least one page. Delete the dashboard instead.")
        self.repo.delete(page)
        self.repo.flush()
        self.repo.expire_all()
        for i, p in enumerate(self.repo.pages_of(d.id)):
            p.position = i
        self._touch(self._dashboard(d.id))
        self.repo.commit()

    def reorder_pages(self, dashboard_id: uuid.UUID, body: PageReorder) -> list[PageRead]:
        d = self._dashboard(dashboard_id)
        existing = {p.id: p for p in d.pages}
        if len(body.page_ids) != len(set(body.page_ids)) or set(body.page_ids) != set(existing):
            raise InvalidWidgetError("page_ids must list every page of this dashboard exactly once.")
        for i, pid in enumerate(body.page_ids):
            existing[pid].position = i
        self._touch(d)
        self.repo.commit()
        return self.list_pages(dashboard_id)

    # ------------------------------------------------------------------ widgets ----------
    def list_widgets(self, page_id: uuid.UUID) -> list[WidgetRead]:
        return [WidgetRead.model_validate(w) for w in self._page(page_id).widgets]

    def read_widget(self, widget_id: uuid.UUID) -> WidgetRead:
        return WidgetRead.model_validate(self.widget_model(widget_id))

    @staticmethod
    def _layouts(page: DashboardPage, exclude: uuid.UUID | None = None) -> list[LayoutConfiguration]:
        return [_LAYOUT.validate_python(w.layout_configuration) for w in page.widgets if w.id != exclude]

    def _place(
        self, page: DashboardPage, body: WidgetBody, exclude: uuid.UUID | None = None
    ) -> LayoutConfiguration:
        existing = self._layouts(page, exclude)
        if body.layout_configuration is None:
            return next_position(existing, body.visualization_type)
        if has_overlap([*existing, body.layout_configuration]):
            raise InvalidWidgetError("The widget layout overlaps another widget on this page.")
        return body.layout_configuration

    def build_widget(
        self, resolved: ResolvedWidget, layout: LayoutConfiguration, position: int
    ) -> DashboardWidget:
        body = resolved.body
        return DashboardWidget(
            title=body.title, description=body.description.strip(), widget_type=widget_type_for(body.visualization_type),
            visualization_type=body.visualization_type, configuration=body.configuration.model_dump(mode="json"),
            layout_configuration=layout.model_dump(mode="json"), source_worksheet_id=resolved.worksheet.id,
            source_definition=body.source_definition.model_dump(mode="json"), position=position,
        )

    def create_widget(self, page_id: uuid.UUID, body: WidgetBody) -> WidgetRead:
        page = self._page(page_id)
        d = self._dashboard(page.dashboard_id)
        resolved = self.validator.validate(body, d.project_id)
        layout = self._place(page, body)
        position = max((w.position for w in page.widgets), default=-1) + 1
        widget = self.build_widget(resolved, layout, position)
        widget.dashboard_page_id = page.id
        self.repo.add(widget)
        self._touch(d)
        self.repo.commit()
        return self.read_widget(widget.id)

    def update_widget(self, widget_id: uuid.UUID, body: WidgetBody) -> WidgetRead:
        w = self.widget_model(widget_id)
        page = self._page(w.dashboard_page_id)
        d = self._dashboard(page.dashboard_id)
        resolved = self.validator.validate(body, d.project_id)
        layout = self._place(page, body, exclude=w.id) if body.layout_configuration else _LAYOUT.validate_python(
            w.layout_configuration
        )
        rebuilt = self.build_widget(resolved, layout, w.position)
        for attr in (
            "title", "description", "widget_type", "visualization_type", "configuration",
            "layout_configuration", "source_worksheet_id", "source_definition",
        ):
            setattr(w, attr, getattr(rebuilt, attr))
        self._touch(d)
        self.repo.commit()
        return self.read_widget(widget_id)

    def delete_widget(self, widget_id: uuid.UUID) -> None:
        w = self.widget_model(widget_id)
        d = self._dashboard(self._page(w.dashboard_page_id).dashboard_id)
        self.repo.delete(w)
        self._touch(d)
        self.repo.commit()
