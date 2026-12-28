"""Static KPI templates. They only describe slots to fill; nothing is bound to columns by name."""

from app.modules.bi_engine.schemas.entities import KPISlot, KPITemplate


def _basic(id_: str, name: str, fmt: str, agg: str, accepts: str = "numeric") -> KPITemplate:
    return KPITemplate(
        id=id_, name=name, category="basic", description=f"{agg.upper().replace('_', ' ')} of a field you select.",
        calculation_type="aggregation", format_type=fmt,  # type: ignore[arg-type]
        slots=[KPISlot(slot="value", label="Field", accepts=accepts, default_aggregation=agg)],  # type: ignore[arg-type]
        notes="You choose the field. Nothing is selected automatically.")


def _ratio(id_: str, name: str, fmt: str, mult: float, n: str, d: str, nagg: str, dagg: str) -> KPITemplate:
    return KPITemplate(
        id=id_, name=name, category="ratio", description=f"{n} divided by {d}.", calculation_type="ratio",
        format_type=fmt, multiplier=mult,  # type: ignore[arg-type]
        slots=[KPISlot(slot="numerator", label=n, accepts="any", default_aggregation=nagg),
               KPISlot(slot="denominator", label=d, accepts="any", default_aggregation=dagg)],
        notes="Division by zero gives an empty result with an explanation, never 0.")


TEMPLATES: list[KPITemplate] = [
    _basic("total", "Total", "number", "sum"),
    _basic("total_currency", "Total (currency)", "currency", "sum"),
    _basic("average", "Average", "number", "avg"),
    _basic("record_count", "Record count", "number", "count_non_empty", "any"),
    _basic("distinct_count", "Distinct count", "number", "count_distinct", "any"),
    _ratio("profit_margin", "Profit margin", "percentage", 100, "Profit field", "Revenue field", "sum", "sum"),
    _ratio("average_order_value", "Average order value", "currency", 1, "Revenue field", "Order identifier field",
           "sum", "count_distinct"),
    _ratio("discount_rate", "Discount %", "percentage", 100, "Discount field", "Sales field", "sum", "sum"),
    _ratio("conversion_rate", "Conversion rate", "percentage", 100, "Converted field", "Total field",
           "count_non_empty", "count_non_empty"),
    KPITemplate(
        id="period_change", name="Period-over-period change", category="comparison",
        description="Percentage change of an aggregation between two explicit periods.",
        calculation_type="comparison", format_type="percentage",
        slots=[KPISlot(slot="value", label="Value field", accepts="numeric", default_aggregation="sum"),
               KPISlot(slot="date_field", label="Date field", accepts="date")],
        notes="You choose the date column and period. Missing periods are reported, never invented."),
]
