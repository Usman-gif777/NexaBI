"""PPTX export (python-pptx), 16:9.

Everything is real PowerPoint content: text is text boxes, KPI cards are shapes, tables are native tables and bar, line,
area, pie, donut and scatter charts are NATIVE, editable charts carrying their data (right-click > Edit Data). Only a chart
that cannot be drawn natively (for example a pie with negative values) is inserted as a PICTURE, and the slide says so;
those are never described as editable. Native charts embed the engine's raw values; labels/KPI/table text use the engine's
display strings. The report layout option (executive/standard/compact) does not apply to slides.
"""

import io
import math
from decimal import Decimal, InvalidOperation

from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from app.exports.charts import render_chart
from app.exports.content import chart_note, kpi_lines, table_note, widget_status_text
from app.exports.data import ExDoc, ExWidget
from app.exports.schemas import ExportRequest
from app.exports.theme import theme_of

SLIDE_W, SLIDE_H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.55)
TABLE_ROWS_PER_SLIDE = 12
KPIS_PER_SLIDE = 8
MAX_SLIDES = 200
NATIVE = {
    "bar": XL_CHART_TYPE.COLUMN_CLUSTERED, "horizontal_bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "line": XL_CHART_TYPE.LINE_MARKERS, "area": XL_CHART_TYPE.AREA, "pie": XL_CHART_TYPE.PIE,
    "donut": XL_CHART_TYPE.DOUGHNUT,
}


def _rgb(hex_: str) -> RGBColor:
    return RGBColor.from_string(hex_.lstrip("#").upper())


def _num(s: str | None) -> float | None:
    if s is None:
        return None
    try:
        v = float(Decimal(s))
    except (InvalidOperation, ValueError):
        return None
    return v if math.isfinite(v) else None


class _Deck:
    def __init__(self, doc: ExDoc, req: ExportRequest) -> None:
        self.doc, self.req, self.t = doc, req, theme_of(req.theme)
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = SLIDE_W, SLIDE_H
        self.blank = self.prs.slide_layouts[6]
        self.native_charts = 0
        self.image_charts = 0

    # ---- primitives
    def text(self, slide, x, y, w, h, text, size=14, bold=False, color=None, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
        box = slide.shapes.add_textbox(x, y, w, h)
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        p = tf.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = text
        r.font.size, r.font.bold = Pt(size), bold
        r.font.color.rgb = _rgb(color or self.t.text)
        return box

    def slide(self, title: str, subtitle: str | None = None):
        if len(self.prs.slides) >= MAX_SLIDES:
            from app.exports.errors import ExportTooLargeError

            raise ExportTooLargeError(f"A presentation can have at most {MAX_SLIDES} slides. Export fewer pages.")
        s = self.prs.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = _rgb(self.t.page)
        self.text(s, MARGIN, Inches(0.35), SLIDE_W - 2 * MARGIN, Inches(0.7), title, 26, True)
        if subtitle:
            self.text(s, MARGIN, Inches(0.98), SLIDE_W - 2 * MARGIN, Inches(0.4), subtitle, 12, False, self.t.muted)
        n = len(self.prs.slides)
        self.text(s, MARGIN, SLIDE_H - Inches(0.45), Inches(9), Inches(0.3),
                  f"{self.doc.name} · saved version {self.doc.version} · {self.doc.exported_at:%Y-%m-%d}", 9, False, self.t.muted)
        self.text(s, SLIDE_W - MARGIN - Inches(1.5), SLIDE_H - Inches(0.45), Inches(1.5), Inches(0.3), f"{n}", 9, False,
                  self.t.muted, PP_ALIGN.RIGHT)
        return s

    def card(self, slide, x, y, w, h):
        shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
        shp.adjustments[0] = 0.04
        shp.fill.solid()
        shp.fill.fore_color.rgb = _rgb(self.t.surface)
        shp.line.color.rgb = _rgb(self.t.border)
        shp.shadow.inherit = False
        return shp

    # ---- content
    def title_slide(self) -> None:
        s = self.prs.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = _rgb(self.t.page)
        band = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.35), SLIDE_H)
        band.fill.solid()
        band.fill.fore_color.rgb = _rgb(self.t.accent)
        band.line.fill.background()
        self.text(s, Inches(1), Inches(2.3), Inches(11), Inches(1.2), self.doc.name, 40, True)
        if self.doc.description:
            self.text(s, Inches(1), Inches(3.5), Inches(11), Inches(0.8), self.doc.description, 16, False, self.t.muted)
        meta = f"{self.doc.project_name} · {self.doc.scope_label} · saved version {self.doc.version} · {self.doc.exported_at:%Y-%m-%d %H:%M} UTC"
        self.text(s, Inches(1), Inches(4.6), Inches(11), Inches(0.5), meta, 13, False, self.t.muted)

    def summary_slide(self) -> None:
        s = self.slide("Summary", self.doc.scope_label)
        lines: list[str] = []
        for p in self.doc.pages:
            for w in p.widgets:
                if w.result.kpi is not None:
                    shown, _ = kpi_lines(w)
                    lines.append(f"{w.title}: {shown}")
        y = Inches(1.6)
        if lines:
            self.text(s, MARGIN, y, Inches(6), Inches(0.4), "Key figures", 16, True)
            self.text(s, MARGIN, y + Inches(0.45), Inches(6), Inches(4.5), "\n".join(lines[:12]), 14)
        self.text(s, Inches(7), y, Inches(5.7), Inches(0.4), "Filters", 16, True)
        flt = "\n".join(f"{k}: {v}" for k, v in self.doc.filters) or "No saved filters were applied."
        self.text(s, Inches(7), y + Inches(0.45), Inches(5.7), Inches(2), flt, 13)
        self.text(s, Inches(7), Inches(4.6), Inches(5.7), Inches(1.5),
                  "Values come from the NexaBI engine for the saved dashboard. This summary lists the figures shown on the "
                  "following slides; it is not an interpretation.", 11, False, self.t.muted)

    def kpi_slides(self, page: str, kpis: list[ExWidget]) -> None:
        for start in range(0, len(kpis), KPIS_PER_SLIDE):
            chunk = kpis[start:start + KPIS_PER_SLIDE]
            s = self.slide(page, "Key metrics")
            cw, ch = Inches(2.85), Inches(2.3)
            for i, w in enumerate(chunk):
                x = MARGIN + (i % 4) * (cw + Inches(0.27))
                y = Inches(1.6) + (i // 4) * (ch + Inches(0.35))
                self.card(s, x, y, cw, ch)
                shown, extra = kpi_lines(w)
                self.text(s, x + Inches(0.15), y + Inches(0.12), cw - Inches(0.3), Inches(0.5), w.title, 12, False, self.t.muted)
                self.text(s, x + Inches(0.15), y + Inches(0.65), cw - Inches(0.3), Inches(0.8), shown, 28, True)
                if extra:
                    self.text(s, x + Inches(0.15), y + Inches(1.5), cw - Inches(0.3), Inches(0.7), "\n".join(extra), 10, False, self.t.muted)

    def _style_chart(self, chart, show_legend: bool) -> None:
        chart.font.size = Pt(11)
        chart.font.color.rgb = _rgb(self.t.text)
        chart.has_legend = show_legend
        if show_legend:
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.include_in_layout = False

    def _native_chart(self, slide, w: ExWidget, x, y, cw, ch) -> bool:
        r = w.result
        viz = w.visualization
        legend = bool(w.config.show_legend)
        if viz == "scatter" and r.scatter is not None:
            cd = XyChartData()
            ser = cd.add_series(r.scatter.y_name)
            n = 0
            for p in r.scatter.points:
                px, py = _num(p.x), _num(p.y)
                if px is not None and py is not None:
                    ser.add_data_point(px, py)
                    n += 1
            if n == 0:
                return False
            gf = slide.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, x, y, cw, ch, cd)
            self._style_chart(gf.chart, False)
            return True
        c = r.chart
        if c is None or viz not in NATIVE or not c.categories:
            return False
        cd = CategoryChartData()
        cd.categories = ["(empty)" if k is None else str(k) for k in c.categories]
        any_value = False
        for s in c.series:
            vals = [_num(v) for v in s.values]
            if viz in ("pie", "donut") and any(v is not None and v < 0 for v in vals):
                return False  # a pie cannot show negative parts honestly
            any_value |= any(v is not None for v in vals)
            cd.add_series(s.name, vals)  # None stays a gap, never 0
        if not any_value:
            return False
        gf = slide.shapes.add_chart(NATIVE[viz], x, y, cw, ch, cd)
        chart = gf.chart
        self._style_chart(chart, legend or viz in ("pie", "donut"))
        pal = self.t.palette
        if viz in ("pie", "donut"):
            pts = chart.plots[0].series[0].points
            for i in range(len(c.categories)):
                pts[i].format.fill.solid()
                pts[i].format.fill.fore_color.rgb = _rgb(pal[i % len(pal)])
        else:
            for i, ser in enumerate(chart.plots[0].series):
                col = _rgb(pal[i % len(pal)])
                if viz in ("line",):
                    ser.format.line.color.rgb = col
                else:
                    ser.format.fill.solid()
                    ser.format.fill.fore_color.rgb = col
            chart.value_axis.tick_labels.font.color.rgb = _rgb(self.t.muted)
            chart.category_axis.tick_labels.font.color.rgb = _rgb(self.t.muted)
            chart.value_axis.major_gridlines.format.line.color.rgb = _rgb(self.t.grid)
            chart.value_axis.tick_labels.number_format = "#,##0.##"
            chart.value_axis.tick_labels.number_format_is_linked = False
        return True

    def chart_cell(self, slide, w: ExWidget, x, y, cw, ch) -> None:
        self.text(slide, x, y, cw, Inches(0.4), w.title, 14, True)
        top = y + Inches(0.42)
        h = ch - Inches(0.42) - Inches(0.3)
        status = widget_status_text(w)
        if status:
            self.text(slide, x, top, cw, h, status, 12, False, self.t.muted, anchor=MSO_ANCHOR.MIDDLE)
            return
        note = chart_note(w)
        if self._native_chart(slide, w, x, top, cw, h):
            self.native_charts += 1
            caption = "Editable PowerPoint chart (right-click > Edit Data)" + (f" · {note}" if note else "")
        else:
            png = render_chart(w, self.t, int(cw / 9525), int(h / 9525), 2)
            slide.shapes.add_picture(io.BytesIO(png), x, top, cw, h)
            self.image_charts += 1
            caption = "Picture — not an editable chart (it cannot be drawn as a native chart)" + (f" · {note}" if note else "")
        self.text(slide, x, y + ch - Inches(0.3), cw, Inches(0.3), caption, 9, False, self.t.muted)

    def chart_slides(self, page: str, charts: list[ExWidget]) -> None:
        for start in range(0, len(charts), 2):
            pair = charts[start:start + 2]
            s = self.slide(page, "Charts")
            cw = (SLIDE_W - 2 * MARGIN - Inches(0.4)) / 2 if len(pair) == 2 else SLIDE_W - 2 * MARGIN
            for i, w in enumerate(pair):
                self.chart_cell(s, w, Emu(int(MARGIN + i * (cw + Inches(0.4)))), Inches(1.5), Emu(int(cw)), Inches(5.3))

    def table_slides(self, page: str, w: ExWidget) -> None:
        t = w.result.table
        status = widget_status_text(w)
        if t is None:
            s = self.slide(page, w.title)
            self.text(s, MARGIN, Inches(1.6), Inches(11), Inches(1), status or "No table data.", 14, False, self.t.muted)
            return
        rows = t.rows or []
        chunks = [rows[i:i + TABLE_ROWS_PER_SLIDE] for i in range(0, max(len(rows), 1), TABLE_ROWS_PER_SLIDE)]
        note = table_note(w)
        for n, chunk in enumerate(chunks):
            sub = w.title + (f" (continued, part {n + 1} of {len(chunks)})" if n else "")
            s = self.slide(page, sub)
            ncols = len(t.columns)
            height = Inches(0.4) * (len(chunk) + 1)
            gf = s.shapes.add_table(len(chunk) + 1, ncols, MARGIN, Inches(1.5), SLIDE_W - 2 * MARGIN, height)
            tbl = gf.table
            for c, col in enumerate(t.columns):
                self._cell(tbl.cell(0, c), col.label, True, col.numeric, header=True)
            for r, row in enumerate(chunk, 1):
                for c, v in enumerate(row):
                    self._cell(tbl.cell(r, c), "" if v is None else str(v), False, t.columns[c].numeric, zebra=r % 2 == 0)
            foot = f"{len(rows)} row(s)" + (f" · {note}" if note else "")
            if not rows:
                foot = "This table has no rows for the saved filters."
            self.text(s, MARGIN, Inches(1.5) + height + Inches(0.1), Inches(11), Inches(0.3), foot, 10, False, self.t.muted)

    def _cell(self, cell, text: str, bold: bool, numeric: bool, header: bool = False, zebra: bool = False) -> None:
        cell.fill.solid()
        cell.fill.fore_color.rgb = _rgb(self.t.header_bg if header else (self.t.zebra if zebra else self.t.surface))
        cell.margin_left = cell.margin_right = Inches(0.08)
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if numeric else PP_ALIGN.LEFT
        r = p.add_run()
        r.text = text
        r.font.size = Pt(11)
        r.font.bold = bold or header
        r.font.color.rgb = _rgb(self.t.header_text if header else self.t.text)

    def build(self) -> bytes:
        if self.req.include_title_slide:
            self.title_slide()
        if self.req.include_summary_slide:
            self.summary_slide()
        for p in self.doc.pages:
            if not p.widgets:
                self.slide(p.name, "This page has no widgets.")
                continue
            kpis = [w for w in p.widgets if w.result.kpi is not None or (w.visualization == "kpi")]
            tables = [w for w in p.widgets if w.visualization == "table"]
            charts = [w for w in p.widgets if w not in kpis and w not in tables]
            if kpis:
                self.kpi_slides(p.name, kpis)
            if charts:
                self.chart_slides(p.name, charts)
            for w in tables:
                self.table_slides(p.name, w)
        if not self.prs.slides:
            self.slide(self.doc.name, "Nothing to show for this selection.")
        buf = io.BytesIO()
        self.prs.save(buf)
        return buf.getvalue()


def render_pptx(doc: ExDoc, req: ExportRequest) -> bytes:
    return _Deck(doc, req).build()
