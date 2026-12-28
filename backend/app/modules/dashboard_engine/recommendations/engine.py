"""Deterministic visualization recommendations. Pure: no database, no AI, no column-name heuristics.

Decisions use only the selected purpose, the field *types*, the number of distinct categories and the
aggregation semantics. Every option carries a plain-language reason.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import get_args

from app.modules.bi_engine.types import DATE_TYPES
from app.modules.dashboard_engine.schemas.api import (
    Purpose,
    RecommendationResponse,
    VisualizationOption,
)
from app.modules.dashboard_engine.schemas.config import Visualization

SMALL_CATEGORY_MAX = 8  # bars read well; pie/donut slices stay distinguishable
PIE_CATEGORY_MAX = 12  # hard cap for pie/donut
BAR_READABLE_MAX = 12  # vertical bars beyond this get cramped labels
HBAR_READABLE_MAX = 30  # horizontal bars beyond this become unreadable
ADDITIVE = {"sum", "count", "count_distinct", "distinct_count", "count_non_empty"}
CATEGORICAL_TYPES = {"text", "boolean", "integer"}  # integer only when the user made it a dimension
ALL_VISUALIZATIONS: tuple[Visualization, ...] = get_args(Visualization)


@dataclass
class MeasureInfo:
    label: str
    numeric: bool
    aggregation: str


@dataclass
class RecContext:
    purpose: Purpose
    dimension_name: str | None = None
    dimension_type: str | None = None
    category_count: int | None = None
    measures: list[MeasureInfo] = field(default_factory=list)

    @property
    def is_date(self) -> bool:
        return self.dimension_type in DATE_TYPES

    @property
    def is_categorical(self) -> bool:
        return self.dimension_type in CATEGORICAL_TYPES

    @property
    def n(self) -> int | None:
        return self.category_count

    @property
    def m1(self) -> str:
        return self.measures[0].label if self.measures else "the measure"

    @property
    def dim(self) -> str:
        return self.dimension_name or "the dimension"


def default_date_grain(min_value: str | None, max_value: str | None) -> str:
    """Span-based grain: up to ~45 days -> day; up to 3 years -> month; longer -> year."""
    try:
        lo = date.fromisoformat((min_value or "")[:10])
        hi = date.fromisoformat((max_value or "")[:10])
    except ValueError:
        return "month"
    span = (hi - lo).days
    if span <= 45:
        return "day"
    if span <= 365 * 3:
        return "month"
    return "year"


def _invalid(reason: str) -> tuple[bool, str, list[str]]:
    return False, reason, []


def _evaluate(viz: Visualization, c: RecContext) -> tuple[bool, str, list[str]]:
    """(valid, reason, warnings) for one visualization given the selection."""
    numeric_measures = [m for m in c.measures if m.numeric]
    has_dim = c.dimension_type is not None
    n = c.n
    if viz == "kpi":
        if not c.measures:
            return _invalid("A KPI card needs a measure or a saved KPI.")
        return True, f"KPI card shows {c.m1} as one headline number.", []
    if viz == "table":
        if not has_dim and not c.measures:
            return _invalid("A table needs a dimension or measures.")
        return True, "A table lists exact values and works for any field type.", []
    if not has_dim:
        return _invalid("This chart needs a dimension to group by.")
    if c.dimension_type not in CATEGORICAL_TYPES and not c.is_date:
        return _invalid(
            f"{c.dim} has type '{c.dimension_type}', which cannot be grouped into chart categories."
        )
    if not c.measures:
        return _invalid("Select at least one measure.")
    if not numeric_measures:
        return _invalid(f"{c.m1} is not numeric, so it cannot be plotted.")
    if viz in ("line", "area"):
        if not c.is_date:
            return _invalid(
                f"{viz.capitalize()} charts need a date dimension; {c.dim} is '{c.dimension_type}' "
                "and its categories have no natural order."
            )
        what = "line" if viz == "line" else "filled area"
        return (
            True,
            (
                f"{what.capitalize()} chart: {c.dim} is a date dimension and {c.m1} is numeric, "
                "which suits showing a trend over time."
            ),
            [],
        )
    if viz in ("bar", "horizontal_bar"):
        warns: list[str] = []
        if n is not None and viz == "bar" and n > BAR_READABLE_MAX:
            warns.append(f"{n} categories make vertical bars crowded; a horizontal bar chart is easier to read.")
        if n is not None and n > HBAR_READABLE_MAX:
            warns.append(
                f"{n} categories are too many to read in one chart; only the number you set as the limit "
                "will be shown, and this is stated on the chart."
            )
        if viz == "horizontal_bar":
            why = "Horizontal bars give long or numerous category labels room to read."
        else:
            why = f"Bars compare {c.m1} across the categories of {c.dim}."
        return True, why, warns
    if viz in ("pie", "donut"):
        if len(numeric_measures) != 1 or len(c.measures) != 1:
            return _invalid("Pie and donut charts show exactly one measure.")
        if c.measures[0].aggregation not in ADDITIVE:
            return _invalid(
                f"Slices of a {c.measures[0].aggregation.upper()} do not add up to a whole; "
                "use SUM or a count for proportions."
            )
        if c.is_date:
            return _invalid("Proportions of a whole are shown by category, not by date.")
        if n is not None and n > PIE_CATEGORY_MAX:
            return _invalid(
                f"{n} categories are too many for a {viz} chart (maximum {PIE_CATEGORY_MAX}); use a horizontal bar chart."
            )
        warns = []
        if n is not None and n > SMALL_CATEGORY_MAX:
            warns.append(f"{n} slices are hard to tell apart; consider a bar chart.")
        return True, f"A {viz} chart shows each category's share of {c.m1} as part of a whole.", warns
    if viz == "scatter":
        if len(numeric_measures) != 2 or len(c.measures) != 2:
            return _invalid("A scatter chart compares exactly two numeric measures.")
        warns = []
        if n is not None and n < 3:
            warns.append("Fewer than 3 points make a weak scatter plot.")
        return (
            True,
            f"A scatter plot compares {c.measures[0].label} with {c.measures[1].label} for each {c.dim}.",
            warns,
        )
    return _invalid("Unsupported visualization.")


def _pick(c: RecContext, valid: dict[str, bool]) -> tuple[Visualization | None, str | None]:
    """Choose the recommended visualization for the purpose, with an optional override reason."""
    n = c.n
    p = c.purpose

    def first(*cands: Visualization) -> Visualization | None:
        return next((v for v in cands if valid.get(v)), None)

    if p == "single_metric":
        return first("kpi"), None
    if p == "detailed_records":
        return first("table"), None
    if p == "change_over_time":
        return first("line", "area", "bar"), None
    if p == "proportions":
        if n is not None and n > PIE_CATEGORY_MAX:
            return first("horizontal_bar", "bar"), (
                f"{n} categories are too many for a pie or donut chart; a horizontal bar chart shows the comparison clearly."
            )
        return first("donut", "pie", "bar"), None
    if p == "compare_measures":
        if valid.get("scatter"):
            return "scatter", None
        return first("bar", "horizontal_bar"), (
            "A scatter plot needs exactly two numeric measures; grouped bars compare several measures."
        )
    # compare_categories
    if n is not None and n > BAR_READABLE_MAX:
        return first("horizontal_bar", "bar"), None
    if c.is_date:
        return first("bar", "line"), None
    return first("bar", "horizontal_bar"), None


def recommend(c: RecContext) -> RecommendationResponse:
    evaluated = {v: _evaluate(v, c) for v in ALL_VISUALIZATIONS}
    valid = {v: ev[0] for v, ev in evaluated.items()}
    best, override = _pick(c, valid)
    options: list[VisualizationOption] = []
    for v in ALL_VISUALIZATIONS:
        ok, reason, warns = evaluated[v]
        is_best = v == best
        if is_best and override:
            reason = f"{reason} {override}"
        if is_best:
            reason = f"Recommended: {reason}"
        options.append(
            VisualizationOption(
                visualization=v, recommended=is_best, valid=ok, reason=reason, warnings=warns
            )
        )
    options.sort(key=lambda o: (not o.recommended, not o.valid))
    return RecommendationResponse(
        purpose=c.purpose,
        recommended=best,
        options=options,
        dimension_type=c.dimension_type,
        category_count=c.category_count,
    )
