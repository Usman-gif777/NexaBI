from pathlib import Path

from app.modules.ingestion.exceptions import UnsupportedFormatError
from app.modules.ingestion.readers.base import SheetReader
from app.modules.ingestion.readers.csv_reader import CsvReader
from app.modules.ingestion.readers.excel_reader import ExcelReader
from app.modules.ingestion.readers.xls_reader import XlsReader


def open_reader(extension: str, path: Path, display_name: str = "Sheet1") -> SheetReader:
    """Pick a reader by the (already validated) file extension."""
    ext = extension.lower().lstrip(".")
    if ext == "xlsx":
        return ExcelReader(path)
    if ext == "xls":
        return XlsReader(path)
    if ext == "csv":
        return CsvReader(path, sheet_name=display_name)
    raise UnsupportedFormatError(f"Unsupported file format: .{ext}")
