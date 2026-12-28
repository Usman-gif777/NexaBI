"""In-memory, typed view of one worksheet for calculations. Never written back anywhere."""

import time as _time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.modules.bi_engine.exceptions import (
    CalculationError,
    CalculationTimeoutError,
    InvalidExpressionError,
)
from app.modules.bi_engine.precision import CTX, to_decimal
from app.modules.bi_engine.schemas.common import FieldInfo, FieldRef, WarningItem
from app.modules.bi_engine.types import NUMERIC_TYPES
from app.modules.ingestion.services.type_inference import infer_column


@dataclass
class ColumnData:
    id: str
    name: str
    type: str  # inferred type; measures are 'decimal'
    values: list[Any]  # None = empty; numbers are Decimal; dates are date/datetime objects
    kind: str = "column"
    position: int | None = None
    unit: str | None = None  # 'percentage_points' for percentage-typed columns
    error_cells: int = 0

    def info(self) -> FieldInfo:
        return FieldInfo(id=self.id, name=self.name, kind=self.kind, type=self.type,  # type: ignore[arg-type]
                         position=self.position, unit=self.unit)


@dataclass
class MeasureDef:
    id: str
    name: str
    expression: str


@dataclass
class MeasureEval:
    column: ColumnData
    null_rows: int = 0
    division_by_zero_rows: list[int] = field(default_factory=list)  # dataset row indexes
    division_by_zero_count: int = 0


def build_column(col_id: str, name: str, position: int | None, cells: list[Any], parse_text: bool) -> ColumnData:
    """Convert raw cells (None = empty) into typed values using the Phase 2 inference rules."""
    non_empty = [v for v in cells if v is not None]
    ct = infer_column(non_empty, parse_text)
    t = ct.inferred_type
    it = iter(ct.coerced)
    out: list[Any] = []
    errors = 0
    for v in cells:
        if v is None:
            out.append(None)
            continue
        c = next(it)
        if c is None:  # an Excel error value such as #DIV/0!: never a number, never zero
            errors += 1
            out.append(None)
        elif t in NUMERIC_TYPES:
            d = to_decimal(c)
            out.append(CTX.multiply(d, Decimal(100)) if t == "percentage" else d)
        elif t == "date":
            out.append(c.date() if isinstance(c, datetime) else c)
        else:
            out.append(c)
    unit = "percentage_points" if t == "percentage" else None
    return ColumnData(col_id, name, t, out, "column", position, unit, errors)


@dataclass(frozen=True)
class ColumnSpec:
    """Column identity known before its (potentially expensive) typed values are built."""

    id: str
    name: str
    position: int | None = None


class Dataset:
    """Typed worksheet view. Columns are either supplied eagerly or built on first use."""

    def __init__(
        self,
        *,
        worksheet_id: str,
        worksheet_name: str,
        columns: list[ColumnData] | None = None,
        row_numbers: list[int],
        measures: list[MeasureDef] | None = None,
        is_truncated: bool = False,
        warnings: list[WarningItem] | None = None,
        deadline: float | None = None,
        data_source_filename: str | None = None,
        data_version: dict[str, Any] | None = None,
        lazy_specs: list[ColumnSpec] | None = None,
        builder: Callable[[ColumnSpec], ColumnData] | None = None,
    ) -> None:
        self.worksheet_id, self.worksheet_name = worksheet_id, worksheet_name
        self._built: dict[str, ColumnData] = {c.id: c for c in (columns or [])}
        self._specs: dict[str, ColumnSpec] = {s.id: s for s in (lazy_specs or [])}
        self._builder = builder
        self.row_numbers = row_numbers
        self.n_rows = len(row_numbers)
        self.measure_defs = {m.id: m for m in (measures or [])}
        self.is_truncated = is_truncated
        self.warnings = list(warnings or [])
        self.deadline = deadline
        self.data_source_filename = data_source_filename
        self.data_version = data_version or {}
        self._name_to_id: dict[str, str] = {c.name.casefold(): c.id for c in (columns or [])}
        self._name_to_id.update({s.name.casefold(): s.id for s in self._specs.values()})
        self._measures_by_name = {m.name.casefold(): m for m in self.measure_defs.values()}
        self._evaluated: dict[str, MeasureEval] = {}
        self._in_progress: list[str] = []

    def replace_measure(self, mdef: MeasureDef) -> None:
        """Add or replace a measure definition (used to preview an unsaved expression)."""
        old = self.measure_defs.get(mdef.id)
        if old is not None:
            self._measures_by_name.pop(old.name.casefold(), None)
        self.measure_defs[mdef.id] = mdef
        self._measures_by_name[mdef.name.casefold()] = mdef
        self._evaluated.pop(mdef.id, None)

    def remove_measure(self, measure_id: str) -> None:
        old = self.measure_defs.pop(measure_id, None)
        if old is not None:
            self._measures_by_name.pop(old.name.casefold(), None)
        self._evaluated.pop(measure_id, None)

    def column(self, column_id: str) -> ColumnData | None:
        col = self._built.get(column_id)
        if col is None:
            spec = self._specs.get(column_id)
            if spec is None or self._builder is None:
                return None
            col = self._built[column_id] = self._builder(spec)
        return col

    @property
    def columns(self) -> dict[str, ColumnData]:
        """All columns (builds any that are still lazy)."""
        for cid in list(self._specs):
            self.column(cid)
        return self._built

    def check_deadline(self) -> None:
        if self.deadline is not None and _time.monotonic() > self.deadline:
            raise CalculationTimeoutError("The calculation exceeded the configured time limit.")

    # -- name/id resolution ----------------------------------------------------------
    def resolve_name(self, name: str) -> tuple[str, str]:
        """Expression reference -> ('column'|'measure', id). Ambiguous or unknown names raise."""
        key = name.strip().casefold()
        col_id, meas = self._name_to_id.get(key), self._measures_by_name.get(key)
        if col_id and meas:
            raise InvalidExpressionError(f"[{name}] is ambiguous: it names both a column and a measure.")
        if col_id:
            return "column", col_id
        if meas:
            return "measure", meas.id
        raise InvalidExpressionError(f"Unknown field or measure [{name}].")

    def field(self, ref: FieldRef) -> ColumnData:
        if ref.kind == "column":
            col = self.column(ref.id)
            if col is None:
                raise CalculationError(f"Column {ref.id} does not exist in this worksheet.")
            return col
        return self.measure_eval(ref.id).column

    def measure_eval(self, measure_id: str) -> MeasureEval:
        cached = self._evaluated.get(measure_id)
        if cached is not None:
            return cached
        mdef = self.measure_defs.get(measure_id)
        if mdef is None:
            raise CalculationError(f"Measure {measure_id} does not exist in this worksheet.")
        if measure_id in self._in_progress:
            raise InvalidExpressionError(f"Circular reference involving measure [{mdef.name}].")
        from app.modules.bi_engine.expressions.evaluator import evaluate_measure

        self._in_progress.append(measure_id)
        try:
            result = evaluate_measure(self, mdef)
        finally:
            self._in_progress.pop()
        self._evaluated[measure_id] = result
        return result
