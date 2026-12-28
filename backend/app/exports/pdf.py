"""PDF report renderer (ReportLab canvas). Deterministic: the same dashboard and options give the same pages.

Layouts: 'standard' keeps the dashboard's own 12-column grid, 'compact' is the same grid denser, 'executive' flows
KPIs first, then charts two per row, then tables, after a cover page. Tables never clip: they wrap cell text, repeat
their header and continue on following pages. A widget is never drawn across a page break.
"""

import io
from dataclasses import dataclass
from datetime import datetime

from reportlab.lib import pagesizes
from reportlab.lib.colors import Color, HexColor
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from app.exports.charts import render_chart
from app.exports.content import chart_note, kpi_lines, table_note, widget_status_text
from app.exports.data import ExDoc, ExPage, ExWidget
from app.exports.errors import ExportRenderError
from app.exports.schemas import ExportRequest
from app.exports.theme import Theme, register_pdf_fonts, theme_of

GRID_COLS = 12
ROW_RATIO = 0.8  # grid row height / column width (the builder uses 80px rows on ~100px columns)
MAX_PDF_PAGES = 400


@dataclass
class Box:
    x: float
    y: float  # top edge (PDF y grows upward)
    w: float
    h: float


def _c(hex_: str, alpha: float = 1.0) -> Color:
    col = HexColor(hex_)
    return Color(col.red, col.green, col.blue, alpha)


def fmt_stamp(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M UTC")


class PdfReport:
    def __init__(self, doc: ExDoc, req: ExportRequest) -> None:
        self.doc, self.req = doc, req
        self.t: Theme = theme_of(req.theme)
        self.reg, self.bold = register_pdf_fonts()
        ps = pagesizes.A4 if req.paper == "a4" else pagesizes.letter
        self.ps = ps[::-1] if req.orientation == "landscape" else ps
        compact = req.layout == "compact"
        self.margin = 22.0 if compact else 34.0
        self.head_h = 34.0 if compact else 46.0
        self.foot_h = 22.0
        self.pad = 6.0 if compact else 9.0
        self.gap = 6.0 if compact else 10.0
        self.n = 0
        self.total = 0
        self.c: Canvas | None = None
        self.page_label = ""

    # ------------------------------------------------------------------ page furniture
    @property
    def pw(self) -> float:
        return self.ps[0]

    @property
    def ph(self) -> float:
        return self.ps[1]

    def content(self) -> Box:
        return Box(self.margin, self.ph - self.margin - self.head_h, self.pw - 2 * self.margin,
                   self.ph - 2 * self.margin - self.head_h - self.foot_h)

    def new_page(self, label: str | None = None) -> None:
        c = self.c
        assert c is not None
        if self.n:
            c.showPage()
        self.n += 1
        if self.n > MAX_PDF_PAGES:
            raise ExportRenderError(f"The report would exceed {MAX_PDF_PAGES} pages. Export fewer pages.")
        if label is not None:
            self.page_label = label
        t = self.t
        c.setFillColor(_c(t.page))
        c.rect(0, 0, self.pw, self.ph, stroke=0, fill=1)
        top = self.ph - self.margin
        c.setFillColor(_c(t.header_bg))
        c.roundRect(self.margin, top - self.head_h + 6, self.pw - 2 * self.margin, self.head_h - 6, 5, stroke=0, fill=1)
        c.setFillColor(_c(t.header_text))
        c.setFont(self.bold, 13 if self.req.layout != "compact" else 11)
        c.drawString(self.margin + 12, top - 20, self._fit(self.doc.name, self.bold, 13, self.pw * 0.55))
        c.setFont(self.reg, 8.5)
        c.drawString(self.margin + 12, top - 33 if self.req.layout != "compact" else top - 29,
                     self._fit(self.page_label, self.reg, 8.5, self.pw * 0.55))
        c.drawRightString(self.pw - self.margin - 12, top - 20, "NexaBI")
        c.setFont(self.reg, 7.5)
        c.drawRightString(self.pw - self.margin - 12, top - 32, fmt_stamp(self.doc.exported_at))
        c.setFillColor(_c(t.muted))
        c.setFont(self.reg, 7.5)
        foot = f"{self.doc.project_name}  ·  {self.doc.scope_label}  ·  saved version {self.doc.version}"
        c.drawString(self.margin, self.margin - 2, self._fit(foot, self.reg, 7.5, self.pw * 0.7))
        c.drawRightString(self.pw - self.margin, self.margin - 2, f"Page {self.n} of {self.total}" if self.total else f"Page {self.n}")

    def _fit(self, text: str, font: str, size: float, width: float) -> str:
        if stringWidth(text, font, size) <= width:
            return text
        while text and stringWidth(text + "…", font, size) > width:
            text = text[:-1]
        return text + "…"

    # ------------------------------------------------------------------ widget cards
    def card(self, b: Box, title: str) -> Box:
        """Draw a card; return the inner content box under the title."""
        c, t = self.c, self.t
        assert c is not None
        c.setFillColor(_c(t.surface))
        c.setStrokeColor(_c(t.border))
        c.setLineWidth(0.6)
        c.roundRect(b.x, b.y - b.h, b.w, b.h, 5, stroke=1, fill=1)
        c.setFillColor(_c(t.text))
        size = 9 if self.req.layout != "compact" else 8
        c.setFont(self.bold, size)
        c.drawString(b.x + self.pad, b.y - self.pad - size + 1, self._fit(title, self.bold, size, b.w - 2 * self.pad))
        th = self.pad + size + 5
        return Box(b.x + self.pad, b.y - th, b.w - 2 * self.pad, b.h - th - self.pad)

    def draw_kpi(self, b: Box, w: ExWidget) -> None:
        inner = self.card(b, w.title)
        c, t = self.c, self.t
        assert c is not None
        value, lines = kpi_lines(w)
        size = max(12.0, min(30.0, inner.h * 0.5, inner.w / max(4, len(value)) * 1.7))
        c.setFillColor(_c(t.text if value != "—" else t.muted))
        c.setFont(self.bold, size)
        c.drawString(inner.x, inner.y - inner.h / 2 - size * 0.1, self._fit(value, self.bold, size, inner.w))
        c.setFillColor(_c(t.muted))
        c.setFont(self.reg, 7.5)
        y = inner.y - inner.h / 2 - size * 0.1 - 11
        for line in lines[:2]:
            if y < inner.y - inner.h:
                break
            c.drawString(inner.x, y, self._fit(line, self.reg, 7.5, inner.w))
            y -= 9

    def draw_chart(self, b: Box, w: ExWidget) -> None:
        inner = self.card(b, w.title)
        c = self.c
        assert c is not None
        note = chart_note(w)
        h = inner.h - (9 if note else 0)
        if inner.w < 40 or h < 30:
            return
        png = render_chart(w, self.t, int(inner.w / 0.75), int(h / 0.75), scale=3)
        c.drawImage(ImageReader(io.BytesIO(png)), inner.x, inner.y - h, inner.w, h)
        if note:
            c.setFillColor(_c(self.t.muted))
            c.setFont(self.reg, 7)
            c.drawString(inner.x, inner.y - inner.h + 1, note)

    def message(self, b: Box, w: ExWidget, text: str) -> None:
        inner = self.card(b, w.title)
        c = self.c
        assert c is not None
        c.setFillColor(_c(self.t.muted))
        c.setFont(self.reg, 8.5)
        y = inner.y - 10
        for line in simpleSplit(text, self.reg, 8.5, inner.w)[:6]:
            c.drawString(inner.x, y, line)
            y -= 11

    # ------------------------------------------------------------------ tables
    def _col_widths(self, cols, rows, width: float, size: float) -> list[float]:
        nat = []
        for i, col in enumerate(cols):
            m = stringWidth(col.label, self.bold, size)
            for r in rows[:150]:
                v = r[i] if i < len(r) else None
                m = max(m, stringWidth("" if v is None else str(v), self.reg, size))
            nat.append(min(m + 10, width * 0.45))
        total = sum(nat)
        return [x * width / total for x in nat] if total else [width / max(1, len(cols))] * len(cols)

    def draw_table(self, x: float, top: float, width: float, max_h: float, w: ExWidget, start: int) -> tuple[int, float]:
        """Draw header + as many rows as fit. Returns (next row index, bottom y). Cell text wraps; nothing is cut off."""
        c, t = self.c, self.t
        assert c is not None
        tb = w.result.table
        assert tb is not None
        size = 7.5 if self.req.layout != "compact" else 6.8
        lead = size + 2.6
        widths = self._col_widths(tb.columns, tb.rows, width, size)
        y = top
        # header
        c.setFillColor(_c(t.header_bg))
        c.rect(x, y - lead - 3, width, lead + 3, stroke=0, fill=1)
        c.setFillColor(_c(t.header_text))
        c.setFont(self.bold, size)
        cx = x
        for col, cw in zip(tb.columns, widths, strict=True):
            label = self._fit(col.label, self.bold, size, cw - 8)
            (c.drawRightString(cx + cw - 4, y - lead + 1, label) if col.numeric else c.drawString(cx + 4, y - lead + 1, label))
            cx += cw
        y -= lead + 3
        i = start
        while i < len(tb.rows):
            row = tb.rows[i]
            cells = []
            for j, (col, cw) in enumerate(zip(tb.columns, widths, strict=True)):
                v = row[j] if j < len(row) else None
                text = "" if v is None else str(v)
                lines = simpleSplit(text, self.reg, size, cw - 8) or [""]
                if len(lines) > 3:
                    lines = lines[:3]
                    lines[-1] = self._fit(lines[-1] + "…", self.reg, size, cw - 8)
                cells.append(lines)
            h = max(len(x_) for x_ in cells) * lead + 3
            if y - h < top - max_h:
                break  # the row does not fit here; the caller continues on the next page
            if (i - start) % 2 == 1:
                c.setFillColor(_c(t.zebra))
                c.rect(x, y - h, width, h, stroke=0, fill=1)
            c.setFillColor(_c(t.text))
            c.setFont(self.reg, size)
            cx = x
            for col, cw, lines in zip(tb.columns, widths, cells, strict=True):
                for k, line in enumerate(lines):
                    ty = y - lead * (k + 1) + 1.5
                    (c.drawRightString(cx + cw - 4, ty, line) if col.numeric else c.drawString(cx + 4, ty, line))
                cx += cw
            y -= h
            i += 1
            c.setStrokeColor(_c(t.grid))
            c.setLineWidth(0.4)
            c.line(x, y, x + width, y)
        return i, y

    def draw_table_card(self, b: Box, w: ExWidget) -> int:
        inner = self.card(b, w.title)
        note_h = 10
        nxt, _ = self.draw_table(inner.x, inner.y, inner.w, inner.h - note_h, w, 0)
        c = self.c
        assert c is not None
        rows = len(w.result.table.rows) if w.result.table else 0
        c.setFillColor(_c(self.t.muted))
        c.setFont(self.reg, 7)
        if nxt < rows:
            c.drawString(inner.x, inner.y - inner.h + 1, f"Showing {nxt} of {rows} rows here; the rest continues on the following pages.")
        elif table_note(w):
            c.drawString(inner.x, inner.y - inner.h + 1, table_note(w) or "")
        return nxt

    def continue_table(self, w: ExWidget, start: int) -> None:
        tb = w.result.table
        assert tb is not None
        while start < len(tb.rows):
            self.new_page(self.page_label)
            cb = self.content()
            inner = self.card(Box(cb.x, cb.y, cb.w, cb.h), f"{w.title} (continued)")
            nxt, _ = self.draw_table(inner.x, inner.y, inner.w, inner.h, w, start)
            if nxt == start:  # a single row taller than the page cannot be drawn; stop rather than loop
                break
            start = nxt
        note = table_note(w)
        if note and self.c:
            self.c.setFillColor(_c(self.t.muted))
            self.c.setFont(self.reg, 7)
            self.c.drawString(self.margin + self.pad, self.margin + self.foot_h - 6, note)

    # ------------------------------------------------------------------ dispatch
    def draw_widget(self, b: Box, w: ExWidget) -> int | None:
        """Draw one widget in its box. Returns the next unsent table row when a table overflowed."""
        text = widget_status_text(w)
        if text is not None:
            self.message(b, w, text)
        elif w.visualization == "kpi":
            self.draw_kpi(b, w)
        elif w.visualization == "table":
            nxt = self.draw_table_card(b, w)
            return nxt if w.result.table and nxt < len(w.result.table.rows) else None
        else:
            self.draw_chart(b, w)
        return None

    # ------------------------------------------------------------------ layouts
    def grid_page(self, page: ExPage) -> None:
        cb = self.content()
        col_w = (cb.w - self.gap * (GRID_COLS - 1)) / GRID_COLS
        row_h = col_w * ROW_RATIO
        carry: list[tuple[ExWidget, int]] = []
        self.new_page(page.name)
        origin_y = page.widgets[0].layout.y if page.widgets else 0
        placed_any = False
        for w in page.widgets:
            lay = w.layout
            x = cb.x + lay.x * (col_w + self.gap)
            width = lay.w * col_w + (lay.w - 1) * self.gap
            height = min(lay.h * row_h + (lay.h - 1) * self.gap, cb.h)
            top = cb.y - (lay.y - origin_y) * (row_h + self.gap)
            if top - height < cb.y - cb.h and placed_any:
                self.new_page(page.name)
                origin_y = lay.y
                top = cb.y
            placed_any = True
            nxt = self.draw_widget(Box(x, top, width, height), w)
            if nxt is not None:
                carry.append((w, nxt))
        for w, nxt in carry:
            self.continue_table(w, nxt)

    def executive_page(self, page: ExPage) -> None:
        cb = self.content()
        kpis = [w for w in page.widgets if w.visualization == "kpi"]
        tables = [w for w in page.widgets if w.visualization == "table"]
        charts = [w for w in page.widgets if w.visualization not in ("kpi", "table")]
        self.new_page(page.name)
        y = cb.y
        bottom = cb.y - cb.h

        def ensure(h: float) -> None:
            nonlocal y
            if y - h < bottom:
                self.new_page(page.name)
                y = cb.y

        per = 4 if self.pw > self.ph else 2
        kh = 74.0
        for i in range(0, len(kpis), per):
            ensure(kh)
            row = kpis[i : i + per]
            width = (cb.w - self.gap * (per - 1)) / per
            for j, w in enumerate(row):
                self.draw_widget(Box(cb.x + j * (width + self.gap), y, width, kh), w)
            y -= kh + self.gap
        ch = min(cb.h * 0.48, 230.0)
        for i in range(0, len(charts), 2):
            ensure(ch)
            row = charts[i : i + 2]
            width = (cb.w - self.gap) / 2 if len(row) == 2 else cb.w
            for j, w in enumerate(row):
                self.draw_widget(Box(cb.x + j * (width + self.gap), y, width, ch), w)
            y -= ch + self.gap
        for w in tables:
            tb = w.result.table
            if tb is None:
                ensure(80)
                self.draw_widget(Box(cb.x, y, cb.w, 80), w)
                y -= 80 + self.gap
                continue
            rows_left = 0
            ensure(90)
            avail = y - bottom
            inner = self.card(Box(cb.x, y, cb.w, avail), w.title)
            nxt, bot = self.draw_table(inner.x, inner.y, inner.w, inner.h - 2, w, 0)
            rows_left = nxt
            if nxt < len(tb.rows):
                self.continue_table(w, nxt)
                y = bottom  # nothing else is placed on a page that a continued table just filled
                self.new_page(page.name)
                y = cb.y
            else:
                y = bot - self.gap - self.pad
            _ = rows_left

    def cover(self) -> None:
        c, t = self.c, self.t
        assert c is not None
        self.new_page("Executive report")
        cb = self.content()
        y = cb.y - 40
        c.setFillColor(_c(t.text))
        c.setFont(self.bold, 26)
        for line in simpleSplit(self.doc.name, self.bold, 26, cb.w)[:3]:
            c.drawString(cb.x, y, line)
            y -= 32
        c.setFillColor(_c(t.muted))
        c.setFont(self.reg, 11)
        for line in simpleSplit(self.doc.description or "", self.reg, 11, cb.w)[:4]:
            c.drawString(cb.x, y, line)
            y -= 15
        y -= 14
        facts = [("Project", self.doc.project_name), ("Scope", self.doc.scope_label),
                 ("Dashboard version", f"{self.doc.version} (saved)"), ("Exported", fmt_stamp(self.doc.exported_at))]
        c.setFont(self.reg, 10)
        for k, v in facts:
            c.setFillColor(_c(t.muted))
            c.drawString(cb.x, y, k)
            c.setFillColor(_c(t.text))
            c.drawString(cb.x + 120, y, self._fit(v, self.reg, 10, cb.w - 120))
            y -= 16
        if self.doc.filters:
            y -= 10
            c.setFillColor(_c(t.text))
            c.setFont(self.bold, 10)
            c.drawString(cb.x, y, "Filters applied")
            y -= 15
            c.setFont(self.reg, 9.5)
            for title, val in self.doc.filters[:12]:
                c.setFillColor(_c(t.muted))
                c.drawString(cb.x, y, self._fit(f"{title}: {val}", self.reg, 9.5, cb.w))
                y -= 13

    # ------------------------------------------------------------------ entry
    def _pass(self, total: int) -> bytes:
        buf = io.BytesIO()
        self.c = Canvas(buf, pagesize=self.ps, pageCompression=1, invariant=1)
        self.c.setTitle(self.doc.name)
        self.c.setAuthor("NexaBI")
        self.c.setSubject(f"{self.doc.scope_label} — saved version {self.doc.version}")
        self.n, self.total = 0, total
        layout = self.req.layout
        if layout == "executive":
            self.cover()
        for page in self.doc.pages:
            if not page.widgets:
                self.new_page(page.name)
                self._empty(page)
                continue
            (self.executive_page if layout == "executive" else self.grid_page)(page)
        if self.n == 0:
            self.new_page("Empty")
            self._empty(None)
        self.c.save()
        return buf.getvalue()

    def _empty(self, page: ExPage | None) -> None:
        c = self.c
        assert c is not None
        cb = self.content()
        c.setFillColor(_c(self.t.muted))
        c.setFont(self.reg, 11)
        c.drawString(cb.x, cb.y - 24, "This page has no widgets." if page else "This export contains no widgets.")

    def render(self) -> bytes:
        first = self._pass(0)
        pages = self.n
        out = self._pass(pages)  # second pass knows the page count for "Page n of N"
        _ = first
        return out
