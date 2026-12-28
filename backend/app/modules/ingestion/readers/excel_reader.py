"""XLSX reader built on OpenPyXL in read-only streaming mode. Formulas are never evaluated."""

import math
import re
import zipfile
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any
from xml.etree.ElementTree import ParseError

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from app.modules.ingestion.exceptions import CorruptedFileError
from app.modules.ingestion.readers.base import SheetReader, check_deadline, trim_row
from app.modules.ingestion.types import ScanMeta, SheetInfo, SheetScan

_CURRENCY_FORMAT = re.compile(r"[$€£¥]|\[\$|PKR|Rs", re.IGNORECASE)


def normalize_cell(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        return value if value != "" else None
    if isinstance(value, timedelta):  # durations such as [h]:mm — keep as text, never guess
        total = int(value.total_seconds())
        return f"{total // 3600}:{(total % 3600) // 60:02d}:{total % 60:02d}"
    return value


def format_hint(number_format: str) -> str | None:
    fmt = number_format or "General"
    if "%" in fmt:
        return "percentage"
    if _CURRENCY_FORMAT.search(fmt):
        return "currency"
    return None


class ExcelReader(SheetReader):
    format_name = "xlsx"
    parse_text = False

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = Path(path)
        self._values_wb = None
        self._formula_wb = None
        self._formula_warned = False
        self._open_values()

    # -- opening --------------------------------------------------------------
    def _load(self, data_only: bool):
        try:
            return openpyxl.load_workbook(
                self.path, read_only=True, data_only=data_only, keep_links=False
            )
        except (zipfile.BadZipFile, InvalidFileException, ParseError, KeyError, OSError, ValueError, TypeError) as exc:
            raise CorruptedFileError(
                "The workbook is corrupted or is not a valid .xlsx file and could not be read."
            ) from exc
        except Exception as exc:  # openpyxl surfaces many unrelated errors for damaged files
            raise CorruptedFileError(
                "The workbook is corrupted or is not a valid .xlsx file and could not be read."
            ) from exc

    def _open_values(self) -> None:
        self._values_wb = self._load(data_only=True)

    def _formula_sheet(self, name: str):
        if self._formula_wb is None:
            try:
                self._formula_wb = self._load(data_only=False)
            except CorruptedFileError:
                self._formula_wb = False
        if self._formula_wb is False:
            if not self._formula_warned:
                self.warnings.append("Formula cells could not be inspected for this workbook.")
                self._formula_warned = True
            return None
        return self._formula_wb[name]

    def close(self) -> None:
        for wb in (self._values_wb, self._formula_wb):
            if wb:
                wb.close()
        self._values_wb = self._formula_wb = None

    # -- interface ------------------------------------------------------------
    def list_sheets(self) -> list[SheetInfo]:
        try:
            return [
                SheetInfo(name=ws.title, position=i, is_hidden=ws.sheet_state != "visible")
                for i, ws in enumerate(self._values_wb.worksheets)
            ]
        except Exception as exc:
            raise CorruptedFileError("The workbook structure could not be read.") from exc

    def read_sample(self, sheet_name: str, max_rows: int) -> list[list[Any]]:
        ws = self._values_wb[sheet_name]
        rows: list[list[Any]] = []
        try:
            for row in ws.iter_rows(values_only=True):
                rows.append(trim_row([normalize_cell(v) for v in row]))
                if len(rows) >= max_rows:
                    break
        except (zipfile.BadZipFile, ParseError, KeyError, ValueError) as exc:
            raise CorruptedFileError(f"Worksheet '{sheet_name}' could not be read.") from exc
        return rows

    def scan(
        self,
        sheet_name: str,
        *,
        start_row: int = 1,
        max_rows: int,
        meta_from_row: int | None = None,
        deadline: float | None = None,
    ) -> SheetScan:
        ws = self._values_wb[sheet_name]
        collect = meta_from_row is not None
        fws = self._formula_sheet(sheet_name) if collect else None
        formula_rows = fws.iter_rows(min_row=start_row) if fws is not None else None
        meta = ScanMeta()
        rows: list[list[Any]] = []
        truncated = False
        try:
            for idx, row in enumerate(ws.iter_rows(min_row=start_row)):
                if idx % 2000 == 0:
                    check_deadline(deadline)
                frow = next(formula_rows, None) if formula_rows is not None else None
                if len(rows) >= max_rows:
                    # Only report truncation if real content remains (ignore formatted-but-empty rows).
                    if any(c.value not in (None, "") for c in row):
                        truncated = True
                        break
                    continue
                row_number = start_row + idx
                gather = collect and row_number >= (meta_from_row or 0)
                values: list[Any] = []
                for j, cell in enumerate(row):
                    value = normalize_cell(cell.value)
                    values.append(value)
                    if not gather:
                        continue
                    if cell.data_type == "e" and value is not None:
                        meta.error_cells += 1
                    if (
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                    ):
                        hint = format_hint(getattr(cell, "number_format", "General"))
                        if hint:
                            meta.format_hints.setdefault(j, _counter())[hint] += 1
                    if frow is not None and j < len(frow) and frow[j].data_type == "f":
                        meta.formula_cells += 1
                        if value is None:
                            meta.uncached_formula_cells += 1
                rows.append(trim_row(values))
        except (zipfile.BadZipFile, ParseError, KeyError, ValueError) as exc:
            raise CorruptedFileError(f"Worksheet '{sheet_name}' could not be read.") from exc
        while rows and not rows[-1]:
            rows.pop()
        return SheetScan(rows=rows, first_row_number=start_row, truncated=truncated, meta=meta)


def _counter():
    from collections import Counter

    return Counter()


__all__ = ["ExcelReader", "datetime", "time"]
