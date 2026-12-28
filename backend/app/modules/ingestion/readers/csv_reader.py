"""CSV reader using the standard csv module for tokenising.

The csv module (rather than pandas.read_csv) is used on purpose: real business CSVs often have
title rows and ragged records that make pandas guess or fail. Pandas is used afterwards for
profiling. Encoding and delimiter detection report uncertainty instead of guessing silently.
"""

import codecs
import csv
import io
from pathlib import Path
from typing import Any

from app.modules.ingestion.exceptions import CorruptedFileError
from app.modules.ingestion.readers.base import SheetReader, check_deadline, trim_row
from app.modules.ingestion.types import ScanMeta, SheetInfo, SheetScan

CANDIDATE_DELIMITERS = [",", ";", "\t", "|"]
_FIELD_LIMIT = 1024 * 1024


def detect_encoding(path: Path) -> tuple[str, str | None]:
    """Return (encoding, warning). Decodes the whole file incrementally to validate the choice."""
    with open(path, "rb") as handle:
        head = handle.read(4)
    if head.startswith(codecs.BOM_UTF8):
        return "utf-8-sig", None
    if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16", None
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        with open(path, "rb") as handle:
            while chunk := handle.read(1024 * 1024):
                decoder.decode(chunk)
            decoder.decode(b"", final=True)
        return "utf-8", None
    except UnicodeDecodeError:
        pass
    for fallback in ("cp1252", "latin-1"):
        try:
            with open(path, "rb") as handle:
                handle.read().decode(fallback)
            return fallback, (
                f"The file is not valid UTF-8; it was decoded as {fallback}. "
                "Non-ASCII characters may be displayed incorrectly."
            )
        except UnicodeDecodeError:
            continue
    raise CorruptedFileError("The file's text encoding could not be determined.")  # pragma: no cover


def detect_delimiter(path: Path, encoding: str) -> tuple[str, str | None]:
    sample_lines: list[str] = []
    with open(path, encoding=encoding, newline="") as handle:
        for _ in range(100):
            line = handle.readline()
            if not line:
                break
            sample_lines.append(line)
    best, best_share, best_count = ",", 0.0, 1
    for delimiter in CANDIDATE_DELIMITERS:
        counts = [len(r) for r in csv.reader(sample_lines, delimiter=delimiter) if r]
        if not counts:
            continue
        common, freq = max(
            ((c, counts.count(c)) for c in set(counts)), key=lambda t: (t[1], t[0])
        )
        if common < 2:
            continue
        share = freq / len(counts)
        if share > best_share or (share == best_share and common > best_count):
            best, best_share, best_count = delimiter, share, common
    if best_count < 2:
        return ",", "No delimiter was detected; the file is treated as a single column."
    if best_share < 0.6:
        names = {",": "comma", ";": "semicolon", "\t": "tab", "|": "pipe"}
        return best, (
            f"The delimiter is uncertain; a {names[best]} was assumed "
            f"({best_share:.0%} of sampled records match)."
        )
    return best, None


class CsvReader(SheetReader):
    format_name = "csv"
    parse_text = True

    def __init__(self, path: Path, sheet_name: str = "Sheet1") -> None:
        super().__init__()
        self.path = Path(path)
        self.sheet_name = sheet_name or "Sheet1"
        try:
            self.encoding, enc_warning = detect_encoding(self.path)
            self.delimiter, delim_warning = detect_delimiter(self.path, self.encoding)
        except OSError as exc:
            raise CorruptedFileError("The CSV file could not be read.") from exc
        self.warnings.extend(w for w in (enc_warning, delim_warning) if w)
        csv.field_size_limit(_FIELD_LIMIT)

    def list_sheets(self) -> list[SheetInfo]:
        return [SheetInfo(name=self.sheet_name, position=0, is_hidden=False)]

    def _records(self):
        handle = open(self.path, encoding=self.encoding, newline="")  # noqa: SIM115 - closed in finally
        try:
            yield from csv.reader(handle, delimiter=self.delimiter)
        except (csv.Error, UnicodeDecodeError) as exc:
            raise CorruptedFileError(f"The CSV file could not be parsed: {exc}") from exc
        finally:
            handle.close()

    @staticmethod
    def _row(record: list[str]) -> list[Any]:
        return trim_row([v if v != "" else None for v in record])

    def read_sample(self, sheet_name: str, max_rows: int) -> list[list[Any]]:
        rows = []
        for record in self._records():
            rows.append(self._row(record))
            if len(rows) >= max_rows:
                break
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
        rows: list[list[Any]] = []
        truncated = False
        for number, record in enumerate(self._records(), start=1):
            if number < start_row:
                continue
            if number % 2000 == 0:
                check_deadline(deadline)
            row = self._row(record)
            if len(rows) >= max_rows:
                if row:
                    truncated = True
                    break
                continue
            rows.append(row)
        while rows and not rows[-1]:
            rows.pop()
        return SheetScan(rows=rows, first_row_number=start_row, truncated=truncated, meta=ScanMeta())


__all__ = ["CsvReader", "io"]
