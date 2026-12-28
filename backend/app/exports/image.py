"""PNG renderer (Pillow + the same matplotlib charts). A page is drawn on the dashboard's own 12-column grid at
1x / 2x / 3x; a widget is drawn alone. Several pages are returned as a ZIP of PNGs, one image per page."""

import io
import zipfile
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from app.exports.charts import render_chart
from app.exports.content import chart_note, kpi_lines, table_note, widget_status_text
from app.exports.data import ExDoc, ExPage, ExWidget
from app.exports.errors import ExportTooLargeError
from app.exports.schemas import ExportRequest
from app.exports.theme import FONT_BOLD, FONT_REGULAR, Theme, theme_of

BASE_W = 1280  # CSS pixels of a rendered page
GAP = 14
PAD = 16
ROW = 84  # CSS px per grid row (incl. its share of gap)
HEAD = 70
MAX_SIDE = 16000  # px
MAX_PIXELS = 90_000_000


@dataclass
class Rect:
    x: int
    y: int
    w: int
    h: int


class Painter:
    def __init__(self, t: Theme, scale: int) -> None:
        self.t, self.s = t, scale
        self._fonts: dict[tuple[bool, int], ImageFont.FreeTypeFont] = {}

    def font(self, size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
        key = (bold, max(6, round(size * self.s)))
        if key not in self._fonts:
            self._fonts[key] = ImageFont.truetype(FONT_BOLD if bold else FONT_REGULAR, key[1])
        return self._fonts[key]

    def fit(self, d: ImageDraw.ImageDraw, text: str, font, width: float) -> str:
        w = width * self.s
        if d.textlength(text, font=font) <= w:
            return text
        while text and d.textlength(text + "…", font=font) > w:
            text = text[:-1]
        return text + "…"

    def wrap(self, d: ImageDraw.ImageDraw, text: str, font, width: float, max_lines: int) -> list[str]:
        words, lines, cur = text.split(), [], ""
        for wd in words or [""]:
            trial = f"{cur} {wd}".strip()
            if d.textlength(trial, font=font) <= width * self.s or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = self.fit(d, lines[-1] + "…", font, width)
        return [self.fit(d, ln, font, width) for ln in lines]

    def card(self, img: Image.Image, d: ImageDraw.ImageDraw, r: Rect, title: str) -> Rect:
        s, t = self.s, self.t
        d.rounded_rectangle([r.x * s, r.y * s, (r.x + r.w) * s, (r.y + r.h) * s], radius=8 * s, fill=t.surface, outline=t.border, width=max(1, s))
        f = self.font(13, True)
        d.text(((r.x + PAD) * s, (r.y + 12) * s), self.fit(d, title, f, r.w - 2 * PAD), font=f, fill=t.text)
        th = 40
        return Rect(r.x + PAD, r.y + th, r.w - 2 * PAD, r.h - th - PAD)

    def kpi(self, img, d, r: Rect, w: ExWidget) -> None:
        inner = self.card(img, d, r, w.title)
        value, lines = kpi_lines(w)
        size = max(18, min(46, inner.h * 0.55, inner.w / max(4, len(value)) * 1.7))
        f = self.font(size, True)
        s = self.s
        cy = inner.y + inner.h / 2
        d.text((inner.x * s, (cy - size * 0.62) * s), self.fit(d, value, f, inner.w), font=f, fill=self.t.text if value != "—" else self.t.muted)
        fm = self.font(11)
        y = cy + size * 0.55
        for line in lines[:2]:
            d.text((inner.x * s, y * s), self.fit(d, line, fm, inner.w), font=fm, fill=self.t.muted)
            y += 16

    def chart(self, img, d, r: Rect, w: ExWidget) -> None:
        inner = self.card(img, d, r, w.title)
        note = chart_note(w)
        h = inner.h - (14 if note else 0)
        if inner.w < 60 or h < 40:
            return
        png = render_chart(w, self.t, inner.w, h, self.s)
        img.paste(Image.open(io.BytesIO(png)).convert("RGB"), (inner.x * self.s, inner.y * self.s))
        if note:
            d.text((inner.x * self.s, (inner.y + h + 1) * self.s), note, font=self.font(10), fill=self.t.muted)

    def message(self, img, d, r: Rect, w: ExWidget, text: str) -> None:
        inner = self.card(img, d, r, w.title)
        f = self.font(12)
        y = inner.y
        for line in self.wrap(d, text, f, inner.w, 5):
            d.text((inner.x * self.s, y * self.s), line, font=f, fill=self.t.muted)
            y += 17

    def table(self, img, d, r: Rect, w: ExWidget) -> None:
        inner = self.card(img, d, r, w.title)
        tb = w.result.table
        assert tb is not None
        s, t = self.s, self.t
        f, fb = self.font(11), self.font(11, True)
        widths = []
        for i, col in enumerate(tb.columns):
            m = d.textlength(col.label, font=fb) / s
            for row in tb.rows[:60]:
                m = max(m, d.textlength("" if row[i] is None else str(row[i]), font=f) / s)
            widths.append(min(m + 16, inner.w * 0.45))
        k = inner.w / sum(widths) if sum(widths) else 1
        widths = [x * k for x in widths]
        y = inner.y
        d.rectangle([inner.x * s, y * s, (inner.x + inner.w) * s, (y + 22) * s], fill=t.header_bg)
        x = inner.x
        for col, cw in zip(tb.columns, widths, strict=True):
            label = self.fit(d, col.label, fb, cw - 10)
            tx = x + cw - 6 - d.textlength(label, font=fb) / s if col.numeric else x + 6
            d.text((tx * s, (y + 4) * s), label, font=fb, fill=t.header_text)
            x += cw
        y += 22
        limit = inner.y + inner.h - 16
        shown = 0
        for ri, row in enumerate(tb.rows):
            if y + 20 > limit:
                break
            if ri % 2:
                d.rectangle([inner.x * s, y * s, (inner.x + inner.w) * s, (y + 20) * s], fill=t.zebra)
            x = inner.x
            for j, (col, cw) in enumerate(zip(tb.columns, widths, strict=True)):
                text = self.fit(d, "" if row[j] is None else str(row[j]), f, cw - 10)
                tx = x + cw - 6 - d.textlength(text, font=f) / s if col.numeric else x + 6
                d.text((tx * s, (y + 3) * s), text, font=f, fill=t.text)
                x += cw
            y += 20
            shown += 1
        note = f"Showing {shown} of {tb.total_rows} rows. Export to PDF, Excel or CSV for the full table." if shown < len(tb.rows) or tb.total_rows > shown else table_note(w)
        if note:
            d.text((inner.x * s, (inner.y + inner.h - 13) * s), note, font=self.font(10), fill=t.muted)

    def widget(self, img, d, r: Rect, w: ExWidget) -> None:
        text = widget_status_text(w)
        if text is not None:
            self.message(img, d, r, w, text)
        elif w.visualization == "kpi":
            self.kpi(img, d, r, w)
        elif w.visualization == "table":
            self.table(img, d, r, w)
        else:
            self.chart(img, d, r, w)


def _check(w: int, h: int, scale: int) -> None:
    if w * scale > MAX_SIDE or h * scale > MAX_SIDE or w * h * scale * scale > MAX_PIXELS:
        raise ExportTooLargeError("This page is too large to export as one PNG at this resolution. Choose a lower resolution or export a widget.")


def render_page(doc: ExDoc, page: ExPage, req: ExportRequest) -> bytes:
    t, s = theme_of(req.theme), req.scale
    p = Painter(t, s)
    col_w = (BASE_W - 2 * PAD - GAP * 11) / 12
    rows = max([w.layout.y + w.layout.h for w in page.widgets] or [1])
    base_y = min([w.layout.y for w in page.widgets] or [0])
    height = HEAD + PAD + (rows - base_y) * ROW + PAD
    _check(BASE_W, height, s)
    img = Image.new("RGB", (BASE_W * s, height * s), t.page)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, BASE_W * s, HEAD * s], fill=t.header_bg)
    d.text((PAD * s, 12 * s), p.fit(d, doc.name, p.font(20, True), BASE_W - 340), font=p.font(20, True), fill=t.header_text)
    d.text((PAD * s, 42 * s), p.fit(d, page.name, p.font(13), BASE_W - 340), font=p.font(13), fill=t.header_text)
    stamp = doc.exported_at.strftime("%Y-%m-%d %H:%M UTC")
    f = p.font(12)
    d.text((BASE_W * s - PAD * s - d.textlength(stamp, font=f), 14 * s), stamp, font=f, fill=t.header_text)
    fb = p.font(14, True)
    d.text((BASE_W * s - PAD * s - d.textlength("NexaBI", font=fb), 38 * s), "NexaBI", font=fb, fill=t.header_text)
    if not page.widgets:
        d.text((PAD * s, (HEAD + 24) * s), "This page has no widgets.", font=p.font(14), fill=t.muted)
    for w in page.widgets:
        lay = w.layout
        x = PAD + lay.x * (col_w + GAP)
        width = lay.w * col_w + (lay.w - 1) * GAP
        y = HEAD + PAD + (lay.y - base_y) * ROW
        p.widget(img, d, Rect(int(x), int(y), int(width), int(lay.h * ROW - GAP)), w)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=False, dpi=(96 * s, 96 * s))
    return out.getvalue()


def render_widget(doc: ExDoc, w: ExWidget, req: ExportRequest) -> bytes:
    t, s = theme_of(req.theme), req.scale
    p = Painter(t, s)
    if w.visualization == "kpi":
        width, height = 520, 220
    elif w.visualization == "table":
        rows = len(w.result.table.rows) if w.result.table else 0
        width, height = 1000, min(40 + 22 + 20 * min(rows, 40) + 30, 1000)
    else:
        width, height = 960, 560
    _check(width, height, s)
    img = Image.new("RGB", (width * s, height * s), t.page)
    d = ImageDraw.Draw(img)
    p.widget(img, d, Rect(0, 0, width, height), w)
    out = io.BytesIO()
    img.save(out, format="PNG", dpi=(96 * s, 96 * s))
    return out.getvalue()


def render_png(doc: ExDoc, req: ExportRequest) -> tuple[bytes, str, str]:
    """(bytes, content type, extension)."""
    if req.scope == "widget":
        return render_widget(doc, doc.pages[0].widgets[0], req), "image/png", "png"
    files = [(pg.name, render_page(doc, pg, req)) for pg in doc.pages]
    if len(files) == 1:
        return files[0][1], "image/png", "png"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for i, (name, data) in enumerate(files, 1):
            safe = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in name).strip() or "page"
            z.writestr(f"{i:02d}-{safe}.png", data)
    return buf.getvalue(), "application/zip", "zip"
