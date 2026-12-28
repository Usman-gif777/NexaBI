import time
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app.modules.ingestion.exceptions import ProcessingTimeoutError
from app.modules.ingestion.types import SheetInfo, SheetScan


def check_deadline(deadline: float | None) -> None:
    if deadline is not None and time.monotonic() > deadline:
        raise ProcessingTimeoutError("Processing took longer than the configured time limit.")


def trim_row(values: list[Any]) -> list[Any]:
    while values and values[-1] is None:
        values.pop()
    return values


class SheetReader(ABC):
    """Common interface for all formats. Readers never modify the file and stream where possible.

    Row numbers are 1-based and match what the user sees in Excel.
    """

    format_name: str = ""
    #: True when cell strings may encode typed values (CSV). Excel text cells stay text.
    parse_text: bool = False

    def __init__(self) -> None:
        self.warnings: list[str] = []

    @abstractmethod
    def list_sheets(self) -> list[SheetInfo]: ...

    @abstractmethod
    def read_sample(self, sheet_name: str, max_rows: int) -> list[list[Any]]:
        """First rows of the sheet starting at row 1 (values only)."""

    @abstractmethod
    def scan(
        self,
        sheet_name: str,
        *,
        start_row: int = 1,
        max_rows: int,
        meta_from_row: int | None = None,
        deadline: float | None = None,
    ) -> SheetScan:
        """Read up to max_rows rows beginning at start_row.

        Metadata (formulas, error cells, number-format hints) is gathered only for rows
        >= meta_from_row; pass None to skip it (faster; used by previews).
        """

    def close(self) -> None:  # pragma: no cover - default no-op
        return None

    @contextmanager
    def session(self) -> Iterator["SheetReader"]:
        try:
            yield self
        finally:
            self.close()
