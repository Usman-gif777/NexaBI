"""Self-contained fixtures (a throwaway SQLite database and upload folder per test session)."""

import io
import os
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="nexabi-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP, 'test.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(Path(_TMP, "uploads"))
os.environ["AUTH_REGISTRATION"] = "open"
os.environ["ENVIRONMENT"] = "development"
os.environ["DEEPSEEK_API_KEY"] = ""


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


def workbook_bytes() -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Sales"
    ws.append(["Product", "Region", "Revenue", "Units", "Order date", "Cost"])
    rows = [
        ("Chair", "North", 120.5, 3, "2026-01-05", 80),
        ("Desk", "South", 340.0, 2, "2026-01-18", 200),
        ("Chair", "South", 99.0, 1, "2026-02-02", 60),
        ("Lamp", "North", 45.25, 5, "2026-02-14", 20),
        ("Desk", "North", 410.0, 4, "2026-03-03", 250),
    ]
    from datetime import date

    for p, r, rev, u, d, c in rows:
        ws.append([p, r, rev, u, date.fromisoformat(d), c])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
