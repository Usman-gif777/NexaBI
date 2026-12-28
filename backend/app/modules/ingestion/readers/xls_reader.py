"""Legacy .xls reader built on xlrd (read-only). Formulas cannot be distinguished from values."""

import datetime as dt
from pathlib import Path
from typing import Any

import xlrd

from app.modules.ingestion.exceptions import CorruptedFileError
from app.modules.ingestion.readers.base import SheetReader, check_deadline, trim_row
from app.modules.ingestion.readers.excel_reader import format_hint
from app.modules.ingestion.types import ScanMeta, SheetInfo, SheetScan

_ERROR_TEXT = xlrd.error_text_from_code


class XlsReader(SheetReader):
    format_name = "xls"
    parse_text = False

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = Path(path)
        try:
            self.book = xlrd.open_workbook(str(self.path), formatting_info=True, on_demand=True)
        except xlrd.XLRDError as exc:
            message = str(exc)
            if "encrypted" in message.lower():
                raise CorruptedFileError(
                    "The workbook is password-protected and cannot be read."
                ) from exc
            raise CorruptedFileError(
                "The workbook is corrupted or is not a valid .xls file and could not be read."
            ) from exc
        except Exception as exc:
            raise CorruptedFileError(
                "The workbook is corrupted or is not a valid .xls file and could not be read."
            ) from exc
        self.warnings.append(
            "Legacy .xls: formulas cannot be inspected, so cached values are shown as stored."
        )

    def close(self) -> None:
        try:
            self.book.release_resources()
        except Exception:  # noqa: BLE001, S110  # pragma: no cover - best-effort resource release
            pass

    def _sheet(self, name: str):
        try:
            return self.book.sheet_by_name(name)
        except Exception as exc:
            raise CorruptedFileError(f"Worksheet '{name}' could not be read.") from exc

    def list_sheets(self) -> list[SheetInfo]:
        infos = []
        for i in range(self.book.nsheets):
            sheet = self.book.sheet_by_index(i)
            infos.append(
                SheetInfo(
                    name=sheet.name,
                    position=i,
                    is_hidden=sheet.visibility != 0,
                    merged_region_count=len(getattr(sheet, "merged_cells", []) or []),
                )
            )
            self.book.unload_sheet(i)
        return infos

    def _cell_value(self, cell: Any) -> Any:
        ctype, value = cell.ctype, cell.value
        if ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
            return None
        if ctype == xlrd.XL_CELL_TEXT:
            return value if value != "" else None
        if ctype == xlrd.XL_CELL_NUMBER:
            return value
        if ctype == xlrd.XL_CELL_BOOLEAN:
            return bool(value)
        if ctype == xlrd.XL_CELL_ERROR:
            return _ERROR_TEXT.get(value, "#ERROR!")
        if ctype == xlrd.XL_CELL_DATE:
            try:
                if value < 1:  # time-of-day only
                    return xlrd.xldate_as_datetime(value, self.book.datemode).time()
                return xlrd.xldate_as_datetime(value, self.book.datemode)
            except Exception:  # noqa: BLE001
                return value  # keep the raw serial rather than guess
        return value

    def _number_format(self, cell: Any) -> str:
        try:
            xf = self.book.xf_list[cell.xf_index]
            return self.book.format_map[xf.format_key].format_str
        except Exception:  # noqa: BLE001
            return "General"

    def read_sample(self, sheet_name: str, max_rows: int) -> list[list[Any]]:
        sheet = self._sheet(sheet_name)
        rows = [
            trim_row([self._cell_value(c) for c in sheet.row(r)])
            for r in range(min(sheet.nrows, max_rows))
        ]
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
        sheet = self._sheet(sheet_name)
        meta = ScanMeta()
        rows: list[list[Any]] = []
        truncated = False
        for r in range(start_row - 1, sheet.nrows):
            if r % 2000 == 0:
                check_deadline(deadline)
            cells = sheet.row(r)
            if len(rows) >= max_rows:
                if any(self._cell_value(c) is not None for c in cells):
                    truncated = True
                    break
                continue
            gather = meta_from_row is not None and (r + 1) >= meta_from_row
            values = []
            for j, cell in enumerate(cells):
                value = self._cell_value(cell)
                values.append(value)
                if not gather:
                    continue
                if cell.ctype == xlrd.XL_CELL_ERROR:
                    meta.error_cells += 1
                elif cell.ctype == xlrd.XL_CELL_NUMBER:
                    hint = format_hint(self._number_format(cell))
                    if hint:
                        from collections import Counter

                        meta.format_hints.setdefault(j, Counter())[hint] += 1
            rows.append(trim_row(values))
        while rows and not rows[-1]:
            rows.pop()
        return SheetScan(rows=rows, first_row_number=start_row, truncated=truncated, meta=meta)


__all__ = ["XlsReader", "dt"]
