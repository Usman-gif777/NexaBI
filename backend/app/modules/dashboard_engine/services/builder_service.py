"""Dashboard builder service (Phase 5): atomic document save, page layouts, filter definitions,
validation and publishing.

Calculations never happen here and nothing is silently repaired: an invalid change is rejected with a
clear error, and a stored widget whose dependency disappeared stays in the dashboard (reported by
validation) so the user can fix it instead of losing it.
"""

import uuid
from typing import Any

from pydantic import ValidationError

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.dashboard import (
    Dashboard,
    DashboardFilterDef,
    DashboardPage,
    DashboardWidget,
)
from app.modules.dashboard_engine.filters import (
    FILTER_TYPE_KIND,
    IncompatibleFilterError,
    allowed_kinds,
    validate_value,
)
from app.modules.dashboard_engine.layouts.engine import has_overlap
from app.modules.dashboard_engine.schemas.api import DashboardRead, PageRead
from app.modules.dashboard_engine.schemas.builder import (
    DocFilter,
    DocumentSave,
    FilterDefinitionBody,
    PageLayoutUpdate,
    ValidationIssue,
    ValidationReport,
)
from app.modules.dashboard_engine.schemas.config import (
    KPISource,
    LayoutConfiguration,
    WidgetBody,
    widget_type_for,
)
from app.modules.dashboard_engine.schemas.selection import (
    FilterDefinitionRead,
    FilterValue,
)
from app.modules.dashboard_engine.services.dashboard_service import DashboardService
from app.modules.dashboard_engine.validators.widget_validator import (
    InvalidWidgetError,
    WidgetValidator,
    column_of,
)
from app.repositories.dashboard_repository import DashboardRepository


class VersionConflictError(ConflictError):
    code = "version_conflict"


class DashboardInvalidError(AppError):
    status_code = 422
    code = "dashboard_invalid"


def _body_of(w: DashboardWidget) -> WidgetBody:
    return WidgetBody(
        title=w.title, description=w.description, visualization_type=w.visualization_type,  # type: ignore[arg-type]
        source_worksheet_id=w.source_worksheet_id, source_definition=w.source_definition,  # type: ignore[arg-type]
        configuration=w.configuration, layout_configuration=w.layout_configuration,  # type: ignore[arg-type]
    )


class DashboardBuilderService:
    def __init__(
        self, repo: DashboardRepository, dashboards: DashboardService, validator: WidgetValidator
    ) -> None:
        self.repo, self.dashboards, self.validator = repo, dashboards, validator

    # ------------------------------------------------------------------ filter checks ----
    def _check_filter(
        self, body: FilterDefinitionBody, project_id: uuid.UUID, page_ids: set[uuid.UUID], widget_ids: set[uuid.UUID]
    ) -> None:
        if body.page_id is not None and body.page_id not in page_ids:
            raise IncompatibleFilterError(f"Filter '{body.title}' targets a page that is not on this dashboard.")
        if body.widget_id is not None and body.widget_id not in widget_ids:
            raise IncompatibleFilterError(f"Filter '{body.title}' targets a widget that is not on this dashboard.")
        try:
            ws = self.validator.worksheet_for_project(body.worksheet_id, project_id)
        except InvalidWidgetError as exc:
            raise IncompatibleFilterError(f"Filter '{body.title}': {exc.message}") from exc
        col = column_of(ws, _ref(body.column_id))
        if col is None:
            raise IncompatibleFilterError(f"Filter '{body.title}': the column is not part of the worksheet.")
        kind = FILTER_TYPE_KIND[body.filter_type]
        if kind not in allowed_kinds(col.inferred_type):
            raise IncompatibleFilterError(
                f"Filter '{body.title}': '{col.display_name}' is a {col.inferred_type} field; "
                f"a {body.filter_type.replace('_', ' ')} filter does not fit it."
            )
        if body.default_value is not None:
            if body.filter_type == "select" and len(body.default_value.values or []) > 1:
                raise IncompatibleFilterError(f"Filter '{body.title}': a single-select filter takes one value.")
            validate_value(col.display_name, col.inferred_type, kind, body.default_value)

    @staticmethod
    def _filter_fields(body: FilterDefinitionBody) -> dict[str, Any]:
        return {
            "title": body.title, "scope": body.scope, "page_id": body.page_id, "widget_id": body.widget_id,
            "worksheet_id": body.worksheet_id, "column_id": body.column_id, "filter_type": body.filter_type,
            "default_value": body.default_value.model_dump(mode="json", exclude_none=True)
            if body.default_value else None,
        }

    # ------------------------------------------------------------------ filter CRUD -------
    def list_filters(self, dashboard_id: uuid.UUID) -> list[FilterDefinitionRead]:
        self.dashboards.model(dashboard_id)
        return [FilterDefinitionRead.model_validate(f) for f in self.repo.filters_of(dashboard_id)]

    def _ids(self, d: Dashboard) -> tuple[set[uuid.UUID], set[uuid.UUID]]:
        return {p.id for p in d.pages}, {w.id for p in d.pages for w in p.widgets}

    def create_filter(self, dashboard_id: uuid.UUID, body: FilterDefinitionBody) -> FilterDefinitionRead:
        d = self.dashboards.model(dashboard_id)
        self._check_filter(body, d.project_id, *self._ids(d))
        f = DashboardFilterDef(
            dashboard_id=d.id, position=max((x.position for x in d.filters), default=-1) + 1,
            **self._filter_fields(body),
        )
        self.repo.add(f)
        self.dashboards.touch(d)
        self.repo.commit()
        return FilterDefinitionRead.model_validate(f)

    def _filter(self, filter_id: uuid.UUID) -> DashboardFilterDef:
        f = self.repo.get_filter(filter_id)
        if f is None:
            raise NotFoundError(f"Dashboard filter {filter_id} was not found.")
        return f

    def update_filter(self, filter_id: uuid.UUID, body: FilterDefinitionBody) -> FilterDefinitionRead:
        f = self._filter(filter_id)
        d = self.dashboards.model(f.dashboard_id)
        self._check_filter(body, d.project_id, *self._ids(d))
        for k, v in self._filter_fields(body).items():
            setattr(f, k, v)
        self.dashboards.touch(d)
        self.repo.commit()
        return FilterDefinitionRead.model_validate(f)

    def delete_filter(self, filter_id: uuid.UUID) -> None:
        f = self._filter(filter_id)
        d = self.dashboards.model(f.dashboard_id)
        self.repo.delete(f)
        self.dashboards.touch(d)
        self.repo.commit()

    # ------------------------------------------------------------------ page layout -------
    def update_page_layout(self, page_id: uuid.UUID, body: PageLayoutUpdate) -> PageRead:
        page = self.repo.get_page(page_id)
        if page is None:
            raise NotFoundError(f"Dashboard page {page_id} was not found.")
        by_id = {w.id: w for w in page.widgets}
        wanted: dict[uuid.UUID, LayoutConfiguration] = {}
        for item in body.items:
            if item.widget_id not in by_id:
                raise InvalidWidgetError("A layout item refers to a widget that is not on this page.")
            if item.widget_id in wanted:
                raise InvalidWidgetError("A widget appears twice in the layout update.")
            wanted[item.widget_id] = item.layout
        final = [wanted.get(w.id) or LayoutConfiguration.model_validate(w.layout_configuration) for w in page.widgets]
        if has_overlap(final):
            raise InvalidWidgetError("The layout overlaps widgets on this page.")
        for wid, layout in wanted.items():
            by_id[wid].layout_configuration = layout.model_dump(mode="json")
        self.dashboards.touch(self.dashboards.model(page.dashboard_id))
        self.repo.commit()
        return PageRead.model_validate(self.repo.get_page(page_id))

    # ------------------------------------------------------------------ document save -----
    def save_document(self, dashboard_id: uuid.UUID, body: DocumentSave) -> DashboardRead:
        d = self.dashboards.model(dashboard_id)
        if body.base_version != d.config_version:
            raise VersionConflictError(
                "This dashboard was changed since you opened it. Reload to get the latest version "
                "before saving again.",
                details={"current_version": d.config_version, "base_version": body.base_version},
            )
        page_ids = [p.id for p in body.pages]
        widget_ids = [w.id for p in body.pages for w in p.widgets]
        filter_ids = [f.id for f in body.filters]
        for label, ids in (("page", page_ids), ("widget", widget_ids), ("filter", filter_ids)):
            if len(ids) != len(set(ids)):
                raise InvalidWidgetError(f"Duplicate {label} ids in the document.")
        if self.repo.ids_owned_elsewhere(d.id, page_ids, widget_ids, filter_ids):
            raise InvalidWidgetError("Some ids already belong to a different dashboard.")
        for p in body.pages:
            if has_overlap([w.body.layout_configuration for w in p.widgets if w.body.layout_configuration]):
                raise InvalidWidgetError(f"The layout of page '{p.name}' overlaps widgets.")

        existing_widgets = {w.id: w for pg in d.pages for w in pg.widgets}
        resolved: dict[uuid.UUID, Any] = {}
        for p in body.pages:
            for dw in p.widgets:
                ex = existing_widgets.get(dw.id)
                if ex is not None and self._same_semantics(ex, dw.body):
                    continue  # unchanged definition: kept even if its dependency has since disappeared
                try:
                    resolved[dw.id] = self.validator.validate(dw.body, d.project_id)
                except InvalidWidgetError as exc:
                    raise InvalidWidgetError(f"Widget '{dw.body.title}': {exc.message}") from exc
                except AppError as exc:
                    raise InvalidWidgetError(f"Widget '{dw.body.title}': {exc.message}") from exc
        existing_filters = {f.id: f for f in d.filters}
        page_set, widget_set = set(page_ids), set(widget_ids)
        for f in body.filters:
            ex_f = existing_filters.get(f.id)
            if ex_f is not None and self._same_filter(ex_f, f):
                continue
            self._check_filter(f, d.project_id, page_set, widget_set)

        try:
            for f_old in list(d.filters):
                if f_old.id not in set(filter_ids):
                    self.repo.delete(f_old)
            for w_old in existing_widgets.values():
                if w_old.id not in set(widget_ids):
                    self.repo.delete(w_old)
            for p_old in list(d.pages):
                if p_old.id not in page_set:
                    self.repo.delete(p_old)
            self.repo.flush()
            self.repo.expire_all()
            d = self.dashboards.model(dashboard_id)
            pages = {p.id: p for p in d.pages}
            widgets = {w.id: w for p in d.pages for w in p.widgets}
            d.name, d.description = body.name, body.description.strip()
            for i, pb in enumerate(body.pages):
                page = pages.get(pb.id)
                if page is None:
                    page = DashboardPage(id=pb.id, name=pb.name, description=pb.description.strip(), position=i)
                    page.dashboard = d
                    self.repo.add(page)
                    pages[pb.id] = page
                else:
                    page.name, page.description, page.position = pb.name, pb.description.strip(), i
            self.repo.flush()
            for pb in body.pages:
                for j, dw in enumerate(pb.widgets):
                    self._write_widget(widgets.get(dw.id), pages[pb.id], dw.id, dw.body, resolved.get(dw.id), j)
            self.repo.flush()
            for i, f in enumerate(body.filters):
                row = existing_filters.get(f.id) if f.id in existing_filters else None
                fields = self._filter_fields(f)
                if row is None or row not in d.filters:
                    row = DashboardFilterDef(id=f.id, dashboard_id=d.id, position=i, **fields)
                    self.repo.add(row)
                else:
                    for k, v in fields.items():
                        setattr(row, k, v)
                    row.position = i
            self.dashboards.touch(d)
            self.repo.commit()
        except Exception:
            self.repo.rollback()
            raise
        self.repo.expire_all()
        return self.dashboards.read(dashboard_id)

    @staticmethod
    def _same_semantics(w: DashboardWidget, body: WidgetBody) -> bool:
        return (
            w.visualization_type == body.visualization_type
            and w.source_definition == body.source_definition.model_dump(mode="json")
            and (body.source_worksheet_id is None or body.source_worksheet_id == w.source_worksheet_id)
        )

    @staticmethod
    def _same_filter(f: DashboardFilterDef, body: DocFilter) -> bool:
        stored = FilterValue.model_validate(f.default_value) if f.default_value else None
        return (
            f.scope == body.scope and f.page_id == body.page_id and f.widget_id == body.widget_id
            and f.worksheet_id == body.worksheet_id and f.column_id == body.column_id
            and f.filter_type == body.filter_type and stored == body.default_value
        )

    def _write_widget(
        self, existing: DashboardWidget | None, page: DashboardPage, widget_id: uuid.UUID, body: WidgetBody,
        resolved: Any, position: int,
    ) -> None:
        assert body.layout_configuration is not None
        common = {
            "title": body.title, "description": body.description.strip(),
            "configuration": body.configuration.model_dump(mode="json"),
            "layout_configuration": body.layout_configuration.model_dump(mode="json"),
            "position": position,
        }
        if resolved is not None:
            r = resolved.body
            semantic = {
                "widget_type": widget_type_for(r.visualization_type), "visualization_type": r.visualization_type,
                "source_worksheet_id": resolved.worksheet.id,
                "source_definition": r.source_definition.model_dump(mode="json"),
            }
        else:
            semantic = {}
        if existing is None:
            assert resolved is not None
            w = DashboardWidget(id=widget_id, **common, **semantic)
            w.page = page
            self.repo.add(w)
        else:
            for k, v in {**common, **semantic}.items():
                setattr(existing, k, v)
            if existing.page is not page:
                existing.page = page

    # ------------------------------------------------------------------ validation --------
    def validate(self, dashboard_id: uuid.UUID) -> ValidationReport:
        d = self.dashboards.model(dashboard_id)
        issues: list[ValidationIssue] = []
        widgets = [(p, w) for p in d.pages for w in p.widgets]
        if not widgets:
            issues.append(ValidationIssue(severity="warning", code="empty_dashboard",
                                          message="This dashboard has no widgets yet."))
        for page, w in widgets:
            issues.extend(self._widget_issues(d, page, w))
        for f in d.filters:
            issues.extend(self._filter_issues(d, f))
        return ValidationReport(
            dashboard_id=d.id, valid=not any(i.severity == "error" for i in issues),
            status=d.status, issues=issues,  # type: ignore[arg-type]
        )

    def _widget_issues(self, d: Dashboard, page: DashboardPage, w: DashboardWidget) -> list[ValidationIssue]:
        def err(code: str, message: str) -> list[ValidationIssue]:
            return [ValidationIssue(severity="error", code=code, message=f"Widget '{w.title}': {message}",
                                    widget_id=w.id, page_id=page.id)]

        try:
            body = _body_of(w)
        except ValidationError:
            return err("invalid_config", "its stored configuration is no longer valid.")
        if isinstance(body.source_definition, KPISource):
            kpi = self.validator.ctx.bi.get_kpi(body.source_definition.kpi_id)
            if kpi is None:
                return err("missing_kpi", "the saved KPI it shows no longer exists. Pick a replacement KPI or remove the widget.")
        elif w.source_worksheet_id is None:
            return err("missing_worksheet", "its source worksheet no longer exists.")
        try:
            self.validator.validate(body, d.project_id)
        except InvalidWidgetError as exc:
            code = "source_unavailable" if "worksheet" in exc.message.lower() else "invalid_widget"
            return err(code, exc.message)
        except AppError as exc:
            return err("source_unavailable", exc.message)
        return []

    def _filter_issues(self, d: Dashboard, f: DashboardFilterDef) -> list[ValidationIssue]:
        def err(message: str) -> list[ValidationIssue]:
            return [ValidationIssue(severity="error", code="invalid_filter",
                                    message=f"Filter '{f.title}': {message}", filter_id=f.id)]

        if f.worksheet_id is None:
            return err("its worksheet no longer exists.")
        try:
            body = FilterDefinitionBody(
                title=f.title, scope=f.scope, page_id=f.page_id, widget_id=f.widget_id,  # type: ignore[arg-type]
                worksheet_id=f.worksheet_id, column_id=f.column_id, filter_type=f.filter_type,  # type: ignore[arg-type]
                default_value=FilterValue.model_validate(f.default_value) if f.default_value else None,
            )
            self._check_filter(body, d.project_id, *self._ids(d))
        except (IncompatibleFilterError, ValidationError) as exc:
            return err(exc.message if isinstance(exc, AppError) else "its stored definition is invalid.")
        return []

    def publish(self, dashboard_id: uuid.UUID) -> DashboardRead:
        report = self.validate(dashboard_id)
        errors = [i for i in report.issues if i.severity == "error"]
        if errors:
            raise DashboardInvalidError(
                f"{len(errors)} problem{'s' if len(errors) != 1 else ''} must be fixed before publishing.",
                details=[i.model_dump(mode="json") for i in report.issues],
            )
        d = self.dashboards.model(dashboard_id)
        d.status = "published"
        self.dashboards.touch(d)
        self.repo.commit()
        return self.dashboards.read(dashboard_id)

    def unpublish(self, dashboard_id: uuid.UUID) -> DashboardRead:
        d = self.dashboards.model(dashboard_id)
        d.status = "draft"
        self.dashboards.touch(d)
        self.repo.commit()
        return self.dashboards.read(dashboard_id)


def _ref(column_id: str):  # type: ignore[no-untyped-def]
    from app.modules.bi_engine.schemas.common import FieldRef

    return FieldRef(kind="column", id=column_id)
