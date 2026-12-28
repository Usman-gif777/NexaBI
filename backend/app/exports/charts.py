"""Deterministic chart images (matplotlib Agg, no pyplot/global state, no browser) drawn from the BI engine's results.

Data labels and KPI/table text always use the engine's own display strings. Axis ticks are formatted to match those
strings. Missing values stay gaps; nothing is interpolated, defaulted or recomputed.
"""

import io
import math
import re
from collections.abc import Callable
from decimal import Decimal, InvalidOperation

from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from app.exports.data import ExWidget
from app.exports.theme import FONT_BOLD, FONT_REGULAR, Theme

font_manager.fontManager.addfont(FONT_REGULAR)
font_manager.fontManager.addfont(FONT_BOLD)
FONT = "DejaVu Sans"
MAX_LABEL = 22


def _num(s: str | None) -> float | None:
    if s is None:
        return None
    try:
        v = float(Decimal(s))
    except (InvalidOperation, ValueError):
        return None
    return v if math.isfinite(v) else None


def _short(s: str | None) -> str:
    t = "(empty)" if s is None else str(s)
    return t if len(t) <= MAX_LABEL else t[: MAX_LABEL - 1] + "…"


_CORE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def tick_formatter(values: list[float | None], displays: list[str | None]) -> Callable[[float, int], str]:
    """Axis ticks that look like the engine's display strings (currency symbol, %, separators, decimals)."""
    pairs = [(v, d) for v, d in zip(values, displays, strict=False) if v not in (None, 0) and d]
    if not pairs:
        return lambda x, _=0: f"{x:,.0f}" if abs(x) >= 1000 or float(x).is_integer() else f"{x:g}"
    v, d = max(pairs, key=lambda p: abs(p[0]))  # type: ignore[arg-type, return-value]
    m = _CORE.search(d)
    if not m:
        return lambda x, _=0: f"{x:g}"
    core = m.group(0)
    prefix, suffix = d[: m.start()].replace("-", "").replace("(", ""), d[m.end():].replace(")", "")
    decimals = len(core.split(".")[1]) if "." in core else 0
    thousands = "," in core
    try:
        shown = float(core.replace(",", ""))
        ratio = shown / abs(v)  # type: ignore[arg-type]
        k = round(math.log10(ratio)) if ratio > 0 else 0
        scale = 10.0**k if abs(ratio / (10.0**k) - 1) < 0.02 else 1.0
    except (ValueError, ZeroDivisionError):
        scale = 1.0

    def fmt(x: float, _: int = 0) -> str:
        y = abs(x) * scale
        body = f"{y:,.{decimals}f}" if thousands else f"{y:.{decimals}f}"
        return f"{'-' if x < 0 else ''}{prefix}{body}{suffix}"

    return fmt


def _style(ax, t: Theme, fs: float) -> None:
    ax.set_facecolor(t.surface)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(t.border)
    ax.tick_params(colors=t.muted, labelsize=fs, length=3, width=0.6, color=t.border)
    ax.grid(axis="y", color=t.grid, linewidth=0.7)
    ax.set_axisbelow(True)


def _to_png(fig: Figure, dpi: int) -> bytes:
    FigureCanvasAgg(fig)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=fig.get_facecolor())
    return buf.getvalue()


def message_image(text: str, t: Theme, w: int, h: int, scale: int) -> bytes:
    fig = Figure(figsize=(w / 100, h / 100), facecolor=t.surface)
    fig.text(0.5, 0.5, text, ha="center", va="center", color=t.muted, fontsize=9, family=FONT, wrap=True)
    return _to_png(fig, 100 * scale)


def render_chart(w: ExWidget, t: Theme, width: int, height: int, scale: int = 2) -> bytes:
    """PNG bytes of the widget's chart at width x height 'CSS' pixels, rasterised at scale x."""
    r = w.result
    viz = w.visualization
    if r.status not in ("ok", "partial", "warning", "empty") and r.chart is None and r.scatter is None:
        return message_image(r.message or "This widget could not be calculated.", t, width, height, scale)
    dpi = 100 * scale
    fs = max(6.5, min(9.5, height / 34))
    fig = Figure(figsize=(width / 100, height / 100), facecolor=t.surface)
    ax = fig.add_subplot(111)
    _style(ax, t, fs)
    cfg = w.config
    try:
        if viz == "scatter" and r.scatter is not None:
            _scatter(ax, w, t, fs)
        elif r.chart is not None and viz in ("pie", "donut"):
            if not _pie(fig, ax, w, t, fs, donut=viz == "donut"):
                return message_image("A pie chart cannot show negative values. Choose another chart type.", t, width, height, scale)
        elif r.chart is not None and viz in ("bar", "horizontal_bar", "line", "area"):
            _cartesian(ax, w, t, fs, viz)
        else:
            return message_image(r.message or "There is no data to draw.", t, width, height, scale)
    except ValueError:
        return message_image("This chart could not be drawn from its data.", t, width, height, scale)
    if cfg.x_axis_title and viz not in ("pie", "donut"):
        (ax.set_ylabel if viz == "horizontal_bar" else ax.set_xlabel)(cfg.x_axis_title, color=t.muted, fontsize=fs, family=FONT)
    if cfg.y_axis_title and viz not in ("pie", "donut"):
        (ax.set_xlabel if viz == "horizontal_bar" else ax.set_ylabel)(cfg.y_axis_title, color=t.muted, fontsize=fs, family=FONT)
    fig.subplots_adjust(left=0.13, right=0.97, top=0.92, bottom=0.22 if viz != "horizontal_bar" else 0.12)
    if viz in ("pie", "donut"):
        fig.subplots_adjust(left=0.03, right=0.5 if cfg.show_legend else 0.97, top=0.96, bottom=0.04)
    return _to_png(fig, dpi)


def _cartesian(ax, w: ExWidget, t: Theme, fs: float, viz: str) -> None:
    c = w.result.chart
    n = len(c.categories)
    labels = [_short(x) for x in c.categories]
    series = c.series
    allv = [_num(v) for s in series for v in s.values]
    alld = [d for s in series for d in s.displays]
    fmt = tick_formatter(allv, alld)
    xs = list(range(n))
    k = max(1, len(series))
    horizontal = viz == "horizontal_bar"
    for i, s in enumerate(series):
        vals = [_num(v) for v in s.values]
        col = t.palette[i % len(t.palette)]
        if viz in ("bar", "horizontal_bar"):
            bw = 0.8 / k
            pos = [x - 0.4 + bw * (i + 0.5) for x in xs]
            heights = [0 if v is None else v for v in vals]  # a missing value draws no bar; it is not shown as zero data
            bars = (ax.barh if horizontal else ax.bar)(pos, heights, bw * 0.92, color=col, label=s.name)
            for b, v in zip(bars, vals, strict=False):
                if v is None:
                    b.set_visible(False)
        else:
            gaps = [float("nan") if v is None else v for v in vals]  # NaN = a gap in the line; never interpolated
            ax.plot(xs, gaps, color=col, linewidth=2, marker="o", markersize=3.5, label=s.name, solid_joinstyle="round")
            if viz == "area":
                present = [v is not None for v in vals]
                ax.fill_between(xs, [0 if v is None else v for v in vals], color=col, alpha=0.18, where=present)
        if w.config.show_labels and n <= 24:
            for x, v, d in zip(xs, vals, s.displays, strict=False):
                if v is None or not d:
                    continue
                xpos = x - 0.4 + (0.8 / k) * (i + 0.5) if viz in ("bar", "horizontal_bar") else x
                if horizontal:
                    ax.annotate(d, (v, xpos), xytext=(3, 0), textcoords="offset points", va="center", fontsize=fs - 1.5, color=t.text, family=FONT)
                else:
                    ax.annotate(d, (xpos, v), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=fs - 1.5, color=t.text, family=FONT)
    step = max(1, math.ceil(n / 12))
    shown = xs[::step]
    if horizontal:
        ax.set_yticks(shown)
        ax.set_yticklabels([labels[i] for i in shown], fontsize=fs, color=t.muted, family=FONT)
        ax.invert_yaxis()
        ax.xaxis.set_major_formatter(lambda x, p: fmt(x, p))
        ax.grid(axis="x", color=t.grid, linewidth=0.7)
        ax.grid(axis="y", visible=False)
    else:
        ax.set_xticks(shown)
        ax.set_xticklabels([labels[i] for i in shown], fontsize=fs, color=t.muted, family=FONT,
                           rotation=0 if n <= 6 else 35, ha="center" if n <= 6 else "right")
        ax.yaxis.set_major_formatter(lambda y, p: fmt(y, p))
    if (viz in ("line", "area")) and n:
        ax.set_xlim(-0.3, n - 0.7)
    if len(series) > 1 and w.config.show_legend:
        leg = ax.legend(fontsize=fs, frameon=False, labelcolor=t.text, loc="upper center",
                        bbox_to_anchor=(0.5, -0.2 if not horizontal else -0.08), ncol=min(4, len(series)))
        for tx in leg.get_texts():
            tx.set_family(FONT)


def _pie(fig: Figure, ax, w: ExWidget, t: Theme, fs: float, donut: bool) -> bool:
    c = w.result.chart
    s = c.series[0]
    vals = [_num(v) for v in s.values]
    if any(v is not None and v < 0 for v in vals):
        return False
    items = [(_short(cat), v, d) for cat, v, d in zip(c.categories, vals, s.displays, strict=False) if v]
    if not items:
        raise ValueError("no positive values")
    ax.set_facecolor(t.surface)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xticks([])
    ax.set_yticks([])
    colors = [t.palette[i % len(t.palette)] for i in range(len(items))]
    wedges, _ = ax.pie([v for _, v, _ in items], colors=colors, startangle=90, counterclock=False,
                       wedgeprops={"width": 0.42 if donut else 1, "edgecolor": t.surface, "linewidth": 1.2})
    ax.set_aspect("equal")
    if w.config.show_legend:
        ax.legend(wedges, [f"{lab}  {d or ''}".strip() for lab, _, d in items], loc="center left", bbox_to_anchor=(1.08, 0.5),
                  fontsize=fs, frameon=False, labelcolor=t.text, prop={"family": FONT, "size": fs})
    return True


def _scatter(ax, w: ExWidget, t: Theme, fs: float) -> None:
    sc = w.result.scatter
    pts = [(_num(p.x), _num(p.y)) for p in sc.points]
    pts = [(x, y) for x, y in pts if x is not None and y is not None]
    if not pts:
        raise ValueError("no points")
    ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=22, color=t.palette[0], alpha=0.85, edgecolors=t.surface, linewidths=0.5)
    ax.grid(axis="x", color=t.grid, linewidth=0.7)
    ax.set_xlabel(sc.x_name, color=t.muted, fontsize=fs, family=FONT)
    ax.set_ylabel(sc.y_name, color=t.muted, fontsize=fs, family=FONT)
    fx = tick_formatter([p[0] for p in pts], [p.x_display for p in sc.points if _num(p.x) is not None and _num(p.y) is not None])
    fy = tick_formatter([p[1] for p in pts], [p.y_display for p in sc.points if _num(p.x) is not None and _num(p.y) is not None])
    ax.xaxis.set_major_formatter(lambda x, p: fx(x, p))
    ax.yaxis.set_major_formatter(lambda y, p: fy(y, p))
