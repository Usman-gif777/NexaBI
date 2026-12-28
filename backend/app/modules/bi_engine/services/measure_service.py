import uuid
from datetime import UTC, datetime

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.bi import MeasureDefinition
from app.models.worksheet import Worksheet
from app.modules.bi_engine.dataset import Dataset, MeasureDef
from app.modules.bi_engine.exceptions import CircularReferenceError
from app.modules.bi_engine.expressions.evaluator import (
    check_static,
    evaluate_expression,
    resolve_reference,
)
from app.modules.bi_engine.expressions.parser import collect_refs, parse
from app.modules.bi_engine.schemas.common import FieldInfo, WarningItem
from app.modules.bi_engine.schemas.entities import MeasureList, MeasureRead
from app.modules.bi_engine.schemas.requests import MeasureBody
from app.modules.bi_engine.schemas.results import MeasurePreview, MeasureValidation
from app.modules.bi_engine.services.context import BIContext
from app.modules.bi_engine.validators.graph import find_cycle

PREVIEW_ROWS = 10


class MeasureService:
    def __init__(self, ctx: BIContext) -> None:
        self.ctx = ctx

    # -- validation ---------------------------------------------------------------------
    def _graph(self, ds: Dataset, candidate_name: str, candidate_refs: set[str], exclude_id: str | None) -> dict[str, set[str]]:
        graph: dict[str, set[str]] = {}
        names = {m.name.casefold() for m in ds.measure_defs.values() if m.id != exclude_id} | {candidate_name.casefold()}
        for m in ds.measure_defs.values():
            if m.id == exclude_id:
                continue
            try:
                refs = {r.casefold() for r in collect_refs(parse(m.expression))}
            except AppError:
                refs = set()
            graph[m.name.casefold()] = refs & names
        graph[candidate_name.casefold()] = candidate_refs & names
        return graph

    def validate_expression(self, ws: Worksheet, expression: str, *, exclude_id: str | None = None,
                            name: str | None = None) -> MeasureValidation:
        ds = self.ctx.loader.schema_only(ws)
        if exclude_id:
            ds.remove_measure(exclude_id)
        errors: list[str] = []
        try:
            node = parse(expression)
            check_static(node)
        except AppError as exc:
            return MeasureValidation(valid=False, errors=[exc.message])
        refs = collect_refs(node)
        cand = name
        if not cand and exclude_id:
            existing = self.ctx.bi.get_measure(uuid.UUID(exclude_id))
            cand = existing.name if existing else None
        cycle = find_cycle(self._graph(ds, cand or "(this measure)", {r.casefold() for r in refs}, exclude_id))
        if cycle:
            return MeasureValidation(valid=False, errors=[
                CircularReferenceError(f"Circular reference: {' → '.join(cycle)}.").message])
        fields: list[FieldInfo] = []
        for ref in refs:
            try:
                col = resolve_reference(ds, ref)
                fields.append(col.info())
            except AppError as exc:
                errors.append(exc.message)
        if name:
            key = name.strip().casefold()
            if any(c.name.casefold() == key for c in ds.columns.values()):
                errors.append(f"A column is already named '{name}'. Choose a different measure name.")
            if any(m.name.casefold() == key for m in ds.measure_defs.values()):
                errors.append(f"A measure named '{name}' already exists in this worksheet.")
        return MeasureValidation(valid=not errors, errors=errors, referenced_fields=fields)

    # -- CRUD ---------------------------------------------------------------------------
    def _read(self, ws: Worksheet, m: MeasureDefinition) -> MeasureRead:
        v = self.validate_expression(ws, m.expression, exclude_id=str(m.id), name=None)
        read = MeasureRead.model_validate(m)
        read.issues = v.errors
        return read

    def list_page(self, ws: Worksheet, page: int, page_size: int) -> MeasureList:
        total = self.ctx.bi.count_measures(ws.id)
        items = self.ctx.bi.list_measures(ws.id, offset=(page - 1) * page_size, limit=page_size)
        return MeasureList(items=[self._read(ws, m) for m in items], total=total, page=page, page_size=page_size)

    def get(self, measure_id: uuid.UUID) -> tuple[Worksheet, MeasureDefinition]:
        m = self.ctx.bi.get_measure(measure_id)
        if m is None:
            raise NotFoundError(f"Measure {measure_id} was not found.")
        return self.ctx.worksheet(m.worksheet_id), m

    def read(self, measure_id: uuid.UUID) -> MeasureRead:
        ws, m = self.get(measure_id)
        return self._read(ws, m)

    def _checked(self, ws: Worksheet, body: MeasureBody, exclude_id: str | None) -> MeasureValidation:
        v = self.validate_expression(ws, body.expression, exclude_id=exclude_id, name=body.name)
        if not v.valid:
            raise _Invalid(v.errors)
        return v

    def create(self, ws: Worksheet, body: MeasureBody) -> MeasureRead:
        v = self._checked(ws, body, None)
        m = MeasureDefinition(
            worksheet_id=ws.id, name=body.name, description=body.description, expression=body.expression.strip(),
            referenced_fields=[{"kind": f.kind, "id": f.id, "name": f.name} for f in v.referenced_fields],
            result_type="decimal", format_type=body.format_type, is_active=True)
        self.ctx.bi.add(m)
        self.ctx.bi.commit()
        return self._read(ws, m)

    def update(self, measure_id: uuid.UUID, body: MeasureBody) -> MeasureRead:
        ws, m = self.get(measure_id)
        mid = str(m.id)
        if body.name.casefold() != m.name.casefold() or body.name != m.name:
            dependents = [o.name for o in self.ctx.bi.list_measures(ws.id)
                          if o.id != m.id and any(f.get("id") == mid for f in o.referenced_fields)]
            dependents += self._dependent_kpis(ws, mid)
            if dependents and body.name != m.name:
                raise ConflictError(f"'{m.name}' is used by {', '.join(sorted(dependents))}; it cannot be renamed.")
        v = self.validate_expression(ws, body.expression, exclude_id=mid, name=None)
        key = body.name.casefold()
        errors = list(v.errors)
        if any(c.display_name.casefold() == key for c in ws.columns):
            errors.append(f"A column is already named '{body.name}'. Choose a different measure name.")
        if any(o.name.casefold() == key and o.id != m.id for o in self.ctx.bi.list_measures(ws.id)):
            errors.append(f"A measure named '{body.name}' already exists in this worksheet.")
        if errors:
            raise _Invalid(errors)
        m.name, m.description, m.expression = body.name, body.description, body.expression.strip()
        m.format_type = body.format_type
        m.referenced_fields = [{"kind": f.kind, "id": f.id, "name": f.name} for f in v.referenced_fields]
        m.updated_at = datetime.now(UTC)
        self.ctx.bi.commit()
        return self._read(ws, m)

    def _dependent_kpis(self, ws: Worksheet, measure_id: str) -> list[str]:
        return [k.name for k in self.ctx.bi.list_kpis(ws.id) if _mentions_measure(k.configuration, measure_id)]

    def delete(self, measure_id: uuid.UUID) -> None:
        ws, m = self.get(measure_id)
        mid = str(m.id)
        users = [o.name for o in self.ctx.bi.list_measures(ws.id)
                 if o.id != m.id and any(f.get("id") == mid for f in o.referenced_fields)]
        users += [f"KPI '{n}'" for n in self._dependent_kpis(ws, mid)]
        if users:
            raise ConflictError(f"'{m.name}' is used by {', '.join(sorted(users))} and cannot be deleted.")
        self.ctx.bi.delete(m)
        self.ctx.bi.commit()

    # -- preview ------------------------------------------------------------------------
    def preview(self, ws: Worksheet, expression: str, *, exclude_id: str | None, name: str | None) -> MeasurePreview:
        v = self.validate_expression(ws, expression, exclude_id=exclude_id, name=None)
        if not v.valid:
            return MeasurePreview(validation=v, status="ok")
        ds = self.ctx.loader.load(ws)
        if exclude_id:
            ds.remove_measure(exclude_id)
        ev = evaluate_expression(ds, expression)
        result = ev.column.values
        inputs = [resolve_reference(ds, f.name) for f in v.referenced_fields]
        sample = []
        dz = set(ev.division_by_zero_rows)
        for i in range(min(PREVIEW_ROWS, ds.n_rows)):
            note = "division by zero" if i in dz else ("an input is empty" if result[i] is None else None)
            sample.append({
                "row_number": ds.row_numbers[i],
                "inputs": {c.name: None if c.values[i] is None else str(c.values[i]) for c in inputs},
                "result": None if result[i] is None else _fmt(result[i]),
                "note": note,
            })
        warnings: list[WarningItem] = list(ds.warnings)
        if ev.division_by_zero_count:
            warnings.append(WarningItem(code="division_by_zero", message=(
                f"{ev.division_by_zero_count} row(s) divide by zero; their result is empty, not zero.")))
        if ev.null_rows:
            warnings.append(WarningItem(code="empty_inputs", message=(
                f"{ev.null_rows} row(s) have an empty input; their result is empty, not zero.")))
        with_result = sum(1 for x in result if x is not None)
        return MeasurePreview(
            validation=v, sample_rows=sample, rows_evaluated=ds.n_rows, rows_with_result=with_result,
            rows_null_result=ev.null_rows, rows_division_by_zero=ev.division_by_zero_count,
            division_by_zero_rows=[ds.row_numbers[i] for i in ev.division_by_zero_rows], warnings=warnings,
            status="warning" if warnings else "ok")


def _fmt(d) -> str:
    from app.modules.bi_engine.precision import dec_str

    return dec_str(d)


def _mentions_measure(config: object, measure_id: str) -> bool:
    if isinstance(config, dict):
        if config.get("kind") == "measure" and config.get("id") == measure_id:
            return True
        return any(_mentions_measure(v, measure_id) for v in config.values())
    if isinstance(config, list):
        return any(_mentions_measure(v, measure_id) for v in config)
    return False


class _Invalid(AppError):
    status_code = 422
    code = "invalid_measure"

    def __init__(self, errors: list[str]) -> None:
        super().__init__(" ".join(errors))
        self.errors = errors


__all__ = ["MeasureDef", "MeasureService"]
