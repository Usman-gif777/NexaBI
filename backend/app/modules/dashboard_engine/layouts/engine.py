"""Predefined automatic layout on a 12-column grid. Positions are deterministic and never overlap."""

from collections.abc import Iterable, Sequence

from app.modules.dashboard_engine.schemas.config import (
    GRID_COLUMNS,
    LayoutConfiguration,
    LayoutPresetName,
)

# visualization class -> (w, h) per preset. Heights are in grid rows (see the frontend row height).
PRESETS: dict[str, dict[str, tuple[int, int]]] = {
    "standard": {
        "kpi": (3, 2),
        "time_series": (12, 5),
        "chart": (6, 4),
        "table": (12, 5),
    },
    "compact": {
        "kpi": (3, 2),
        "time_series": (8, 4),
        "chart": (4, 4),
        "table": (12, 5),
    },
}


def size_class(visualization: str) -> str:
    if visualization == "kpi":
        return "kpi"
    if visualization in ("line", "area"):
        return "time_series"
    if visualization == "table":
        return "table"
    return "chart"


def size_for(
    visualization: str, preset: LayoutPresetName, kpi_count: int = 4
) -> tuple[int, int]:
    w, h = PRESETS[preset][size_class(visualization)]
    if size_class(visualization) == "kpi" and kpi_count <= 3:
        w = 4  # a short KPI row uses 4-column cards; four or more use 3-column cards
    return w, h


def layout_widgets(
    visualizations: Sequence[str], preset: LayoutPresetName = "standard"
) -> list[LayoutConfiguration]:
    """Place widgets in order, left to right, wrapping to a new row. Row height = tallest widget."""
    kpi_count = sum(1 for v in visualizations if v == "kpi")
    out: list[LayoutConfiguration] = []
    x = y = row_h = 0
    prev_kpi = False
    for viz in visualizations:
        w, h = size_for(viz, preset, kpi_count)
        # The KPI strip keeps its own row: charts always start on a fresh row beneath it.
        if x + w > GRID_COLUMNS or (prev_kpi and viz != "kpi" and x > 0):
            y += row_h
            x = row_h = 0
        out.append(LayoutConfiguration(x=x, y=y, w=w, h=h))
        x += w
        row_h = max(row_h, h)
        prev_kpi = viz == "kpi"
    return out


def next_position(
    existing: Iterable[LayoutConfiguration], visualization: str
) -> LayoutConfiguration:
    """Position for a widget added later: below everything already on the page (cannot overlap)."""
    bottom = max((e.y + e.h for e in existing), default=0)
    w, h = size_for(visualization, "standard", kpi_count=4)
    return LayoutConfiguration(x=0, y=bottom, w=w, h=h)


def overlaps(a: LayoutConfiguration, b: LayoutConfiguration) -> bool:
    return not (
        a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y
    )


def has_overlap(layouts: Sequence[LayoutConfiguration]) -> bool:
    return any(overlaps(a, b) for i, a in enumerate(layouts) for b in layouts[i + 1 :])
