"""CSV export of ONE widget. UTF-8 with a BOM (so Excel reads accents correctly), RFC 4180 quoting, formula-injection guard.

"displayed" writes what the dashboard shows (the engine's formatted text); "underlying" writes the engine's unformatted
values of the same aggregates. Neither contains source records: a chart/KPI CSV holds aggregates only.
"""

import csv
import io

from app.exports.data import ExDoc
from app.exports.errors import ExportInvalidError
from app.exports.schemas import ExportRequest
from app.exports.tabular import csv_safe, unique_headers, widget_grid


def render_csv(doc: ExDoc, req: ExportRequest) -> bytes:
    widgets = doc.widgets
    if len(widgets) != 1:
        raise ExportInvalidError("A CSV file holds one widget. Choose a single widget to export.")
    grid = widget_grid(widgets[0])
    if grid is None:
        raise ExportInvalidError("This widget has no data to export.")
    use_raw = req.csv_data == "underlying" and grid.raw is not None
    rows = grid.raw if use_raw else grid.rows
    buf = io.StringIO(newline="")
    out = csv.writer(buf, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    out.writerow([csv_safe(h) for h in unique_headers(grid.header)])
    for row in rows or []:
        out.writerow([csv_safe(v) for v in row])  # None -> empty, never 0
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")
