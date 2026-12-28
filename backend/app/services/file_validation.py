"""Upload validation utilities: filename sanitising and content-signature checks.

These only verify that a file *is* the format it claims. They never parse worksheet data
(that belongs to the Phase 2 data engine).
"""

import re
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from app.core.exceptions import InvalidFileError
from app.storage.base import StorageService


@dataclass(frozen=True)
class FileType:
    extension: str
    mime_type: str


ALLOWED_TYPES: dict[str, FileType] = {
    "xlsx": FileType("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "xls": FileType("xls", "application/vnd.ms-excel"),
    "csv": FileType("csv", "text/csv"),
}

OLE_SIGNATURE = bytes.fromhex("D0CF11E0A1B11AE1")
ZIP_SIGNATURES = (b"PK\x03\x04",)
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
MAX_FILENAME_LENGTH = 255


def sanitize_filename(raw: str | None) -> str:
    """Return a display-safe base name. The result is metadata only; it is never used as a path."""
    name = (raw or "").strip()
    # Take the final component for both POSIX and Windows separators.
    name = PurePosixPath(PureWindowsPath(name).name).name
    name = _CONTROL.sub("", name).strip().strip(".")
    if not name:
        raise InvalidFileError("The uploaded file has no usable filename.")
    return name[-MAX_FILENAME_LENGTH:]


def detect_extension(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_TYPES:
        raise InvalidFileError("Unsupported file type. Allowed formats: .xlsx, .xls, .csv.")
    return ext


def _looks_like_text(sample: bytes) -> bool:
    if sample.startswith((b"\xff\xfe", b"\xfe\xff")):  # UTF-16 BOM
        return True
    if b"\x00" in sample:
        return False
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            # Ignore a possibly truncated trailing multi-byte sequence in the sample.
            sample.decode(encoding, errors="strict" if encoding != "utf-8-sig" else "ignore")
            break
        except UnicodeDecodeError:
            continue
    else:
        return False
    controls = sum(1 for b in sample if b < 9 or 13 < b < 32)
    return controls == 0


def validate_content(storage: StorageService, key: str, extension: str) -> None:
    head = storage.read_head(key, 8192)
    if extension == "xls":
        if not head.startswith(OLE_SIGNATURE):
            raise InvalidFileError("File content is not a valid .xls workbook.")
    elif extension == "xlsx":
        if not head.startswith(ZIP_SIGNATURES):
            raise InvalidFileError("File content is not a valid .xlsx workbook.")
        try:
            with storage.open(key) as handle, zipfile.ZipFile(handle) as archive:
                names = set(archive.namelist())
        except zipfile.BadZipFile as exc:
            raise InvalidFileError("File content is not a valid .xlsx workbook.") from exc
        if "[Content_Types].xml" not in names or not any(n.startswith("xl/") for n in names):
            raise InvalidFileError("File content is not a valid .xlsx workbook.")
    elif extension == "csv" and not _looks_like_text(head):
        raise InvalidFileError("File content is not valid CSV text.")
