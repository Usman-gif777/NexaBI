from datetime import UTC, datetime

from app.core.exceptions import ConflictError, NotFoundError
from app.models.bi import FieldRoleOverride
from app.models.worksheet import Worksheet
from app.modules.bi_engine.schemas.entities import CatalogField, FieldCatalog
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.services.field_catalog import allowed_roles, build_entry
from app.modules.bi_engine.services.measure_service import MeasureService


class CatalogService:
    def __init__(self, ctx: BIContext) -> None:
        self.ctx = ctx

    def catalog(self, ws: Worksheet) -> FieldCatalog:
        overrides = self.ctx.bi.roles_for([c.id for c in ws.columns])
        fields = [build_entry(ws, c, overrides.get(c.id)) for c in ws.columns]
        warnings = [w.message for w in self.ctx.loader.warnings_for(ws)]
        measures = MeasureService(self.ctx).list_page(ws, 1, 200).items
        return FieldCatalog(
            worksheet_id=str(ws.id), worksheet_name=ws.name, data_source_filename=ws.data_source.original_filename,
            status=ws.status, is_truncated=ws.is_truncated, total_rows=ws.total_rows, warnings=warnings,
            fields=fields, measures=measures)

    def set_role(self, ws: Worksheet, column_id, role: str | None) -> CatalogField:
        col = next((c for c in ws.columns if c.id == column_id), None)
        if col is None:
            raise NotFoundError("Column was not found in this worksheet.")
        if role is not None and role not in allowed_roles(col.inferred_type):
            raise ConflictError(f"A '{col.inferred_type}' column cannot be used as a {role}.")
        row = self.ctx.bi.get_role(col.id)
        if role is None:
            if row:
                self.ctx.bi.delete(row)
        elif row:
            row.role, row.updated_at = role, datetime.now(UTC)
        else:
            self.ctx.bi.add(FieldRoleOverride(column_id=col.id, role=role))
        self.ctx.bi.commit()
        return build_entry(ws, col, role)
