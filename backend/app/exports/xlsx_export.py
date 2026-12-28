"""XLSX export (openpyxl). Sheets exist only where there is data to put in them:

Dashboard Summary (always), KPI Summary, Chart Data, Table Data (one sheet per table widget), Applied Filters,
Data Quality Summary. Every data block is an Excel table with filters and a frozen header. Missing values are empty
cells (never 0), identifiers with leading zeros stay text, and no text cell can ever become a formula.
"""

import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.exports.content import kpi_lines, widget_status_text
from app.exports.data import ExDoc
from app.exports.schemas import ExportRequest
from app.exports.tabular import as_date, is_plain_number, unique_headers, widget_grid

HEADER_FILL = PatternFill("solid", fgColor="1E293B")
HEADER_FONT = Font(bold=True, color="FFFFFF")
NUMBER_FORMAT = "#,##0.00"
MAX_ROWS = 1_048_000
DATA_SCOPE_NOTE = (
    "Aggregates and table rows calculated by the NexaBI engine from the saved dashboard. Source records are not included."
)


def _sheet_name(base: str, used: set[str]) -> str:
    name = re.sub(r"[\[\]:*?/\\]", " ", base).strip().strip("'")[:31] or "Sheet"
    n = 2
    cand = name
    while cand.lower() in used:
        suffix = f" ({n})"
        cand = name[: 31 - len(suffix)] + suffix
        n += 1
    used.add(cand.lower())
    return cand


def _put(ws, row: int, col: int, value: str | float | date | datetime | None, number: bool = False) -> None:
    """Write one cell. Strings are stored as strings (data_type 's'), so nothing is ever evaluated as a formula."""
    cell = ws.cell(row=row, column=col)
    if value is None or value == "":
        return  # empty, not 0
    if isinstance(value, (date, datetime)):
        cell.value = value
        cell.number_format = "yyyy-mm-dd hh:mm" if isinstance(value, datetime) else "yyyy-mm-dd"
        return
    if isinstance(value, float):
        cell.value = value
        cell.number_format = NUMBER_FORMAT
        return
    cell.value = value
    cell.data_type = "s"
    cell.alignment = Alignment(wrap_text=False)


def _typed(text: str | None, numeric_col: bool) -> str | float | date | datetime | None:
    if text is None:
        return None
    d = as_date(text)
    if d is not None:
        return d
    if numeric_col and is_plain_number(text):
        try:
            return float(Decimal(text))
        except InvalidOperation:
            return text
    return text


def _block(ws, top: int, header: list[str], rows: list[list], tname: str, freeze: bool = True) -> int:
    """Header + rows as an Excel table starting at `top`; returns the next free row."""
    heads = unique_headers(header)
    for c, h in enumerate(heads, 1):
        cell = ws.cell(row=top, column=c, value=h)
        cell.data_type = "s"
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
    for r, row in enumerate(rows, top + 1):
        for c, v in enumerate(row, 1):
            _put(ws, r, c, v)
    last = top + max(len(rows), 1)
    ref = f"A{top}:{get_column_letter(len(heads))}{last}"
    t = Table(displayName=tname, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(t)
    if freeze:
        ws.freeze_panes = ws.cell(row=top + 1, column=1)
    for c in range(1, len(heads) + 1):
        longest = max([len(heads[c - 1]), *[len(str(r[c - 1])) for r in rows[:200] if c - 1 < len(r) and r[c - 1] is not None]], default=8)
        ws.column_dimensions[get_column_letter(c)].width = min(max(longest + 3, 10), 60)
    return last + 2


def render_xlsx(doc: ExDoc, req: ExportRequest) -> bytes:
    wb = Workbook()
    used: set[str] = set()
    summary = wb.active
    summary.title = _sheet_name("Dashboard Summary", used)
    widgets = [(p.name, w) for p in doc.pages for w in p.widgets]

    kpis, charts, tables, quality = [], [], [], []
    for page, w in widgets:
        r = w.result
        msg = widget_status_text(w)
        if r.kpi is not None:
            shown, extra = kpi_lines(w)
            k = r.kpi
            kpis.append([page, w.title, None if k.value is None else shown, _typed(k.value, True), k.status,
                         "; ".join(extra) or None])
        elif r.chart is not None:
            c = r.chart
            for i, cat in enumerate(c.categories):
                for s in c.series:
                    charts.append([page, w.title, cat, s.name, _typed(s.values[i], True), s.displays[i]])
        elif r.scatter is not None:
            for p in r.scatter.points:
                charts.append([page, w.title, p.label, f"{r.scatter.x_name} / {r.scatter.y_name}", _typed(p.y, True),
                               f"x={p.x_display}, y={p.y_display}"])
        elif r.table is not None:
            tables.append((page, w))
        issues = [m for m in [msg] if m] + [f"{x.code}: {x.message}" for x in r.warnings]
        g = widget_grid(w)
        if g is not None and g.note:
            issues.append(g.note)
        if r.status != "ok" or issues:
            quality.append([page, w.title, r.status, "; ".join(issues) or None])

    # --- Dashboard Summary
    info = [
        ("Dashboard", doc.name), ("Project", doc.project_name), ("Saved version", str(doc.version)),
        ("Status", doc.status), ("Scope", doc.scope_label), ("Exported at (UTC)", f"{doc.exported_at:%Y-%m-%d %H:%M}"),
        ("Pages", str(len(doc.pages))), ("Widgets", str(len(widgets))),
        ("Data shown", DATA_SCOPE_NOTE),
        ("Filters", f"{len(doc.filters)} saved filter(s) applied" if doc.filters else "No saved filters were applied."),
        ("Data quality", "See the Data Quality Summary sheet." if quality else "No data-quality issues were reported."),
        *[("Note", n) for n in doc.notes],
    ]
    summary["A1"] = doc.name
    summary["A1"].font = Font(bold=True, size=16)
    for i, (k, v) in enumerate(info, 3):
        summary.cell(row=i, column=1, value=k).font = Font(bold=True)
        _put(summary, i, 2, v)
    summary.column_dimensions["A"].width = 22
    summary.column_dimensions["B"].width = 90

    if kpis:
        ws = wb.create_sheet(_sheet_name("KPI Summary", used))
        _block(ws, 1, ["Page", "KPI", "Value (as displayed)", "Value (number)", "Status", "Comparison / note"], kpis, "KPISummary")
    if charts:
        ws = wb.create_sheet(_sheet_name("Chart Data", used))
        _block(ws, 1, ["Page", "Widget", "Category", "Series", "Value", "Value (as displayed)"], charts[:MAX_ROWS], "ChartData")
    for n, (page, w) in enumerate(tables, 1):
        g = widget_grid(w)
        assert g is not None
        ws = wb.create_sheet(_sheet_name("Table Data" if len(tables) == 1 else f"Table Data - {w.title}", used))
        rows = [[_typed(v, g.numeric[i] if i < len(g.numeric) else False) for i, v in enumerate(row)] for row in g.rows]
        nxt = _block(ws, 1, g.header, rows, f"TableData{n}")
        ws.cell(row=nxt, column=1, value=f"Page: {page} · Widget: {w.title}" + (f" · {g.note}" if g.note else "")).font = Font(italic=True)
    if doc.filters:
        ws = wb.create_sheet(_sheet_name("Applied Filters", used))
        _block(ws, 1, ["Filter", "Value"], [list(f) for f in doc.filters], "AppliedFilters")
    if quality:
        ws = wb.create_sheet(_sheet_name("Data Quality Summary", used))
        _block(ws, 1, ["Page", "Widget", "Status", "Issues"], quality, "DataQuality")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
