"""Dashboard templates: fixed recipes with named SLOTS that the person fills with their own columns.

Nothing here reads column names or invents data. A template is a list of KPI cards and charts, each of which needs
certain slots; whatever needs a slot that was left empty is skipped and reported ("skipped"), never faked.
"""

from dataclasses import dataclass, field
from typing import Literal

SlotKind = Literal["numeric", "categorical", "date"]


@dataclass(frozen=True)
class Slot:
    key: str
    label: str
    kind: SlotKind
    required: bool
    help: str


@dataclass(frozen=True)
class Measure:
    slot: str | None  # None = count of records
    agg: str  # sum | avg | count | count_distinct | max | min


@dataclass(frozen=True)
class KpiRecipe:
    name: str  # may contain {slot} placeholders replaced with the column's display name
    fmt: str  # number | currency | percentage
    needs: tuple[str, ...]
    value: Measure | None = None  # an aggregation KPI
    numerator: Measure | None = None  # or a ratio KPI
    denominator: Measure | None = None
    multiplier: float = 1


@dataclass(frozen=True)
class ChartRecipe:
    viz: str  # bar | horizontal_bar | line | area | donut | scatter
    title: str  # placeholders: {slot}
    dimension: str
    measures: tuple[Measure, ...]
    needs: tuple[str, ...]
    limit: int | None = None


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    description: str
    icon: str
    slots: tuple[Slot, ...]
    kpis: tuple[KpiRecipe, ...]
    charts: tuple[ChartRecipe, ...]
    notes: str = ""
    keys: frozenset[str] = field(default_factory=frozenset)


def _t(**kw) -> Template:  # type: ignore[no-untyped-def]
    t = Template(**kw)
    object.__setattr__(t, "keys", frozenset(s.key for s in t.slots))
    return t


def S(k: str, label: str, kind: SlotKind, required: bool, help_: str) -> Slot:
    return Slot(k, label, kind, required, help_)


M = Measure

CATALOG: tuple[Template, ...] = (
    _t(
        id="sales", name="Sales Dashboard", icon="shopping-cart",
        description="Revenue, volume and how they split by product, region and time.",
        slots=(
            S("revenue", "Revenue / sales amount", "numeric", True, "The money column you want to total."),
            S("quantity", "Quantity (optional)", "numeric", False, "Units sold."),
            S("product", "Product or category", "categorical", True, "What was sold."),
            S("region", "Region, channel or salesperson (optional)", "categorical", False, "A second way to split sales."),
            S("date", "Date (optional)", "date", False, "The order or invoice date, for the trend."),
        ),
        kpis=(
            KpiRecipe("Total {revenue}", "currency", ("revenue",), value=M("revenue", "sum")),
            KpiRecipe("Average {revenue} per record", "currency", ("revenue",), value=M("revenue", "avg")),
            KpiRecipe("Total {quantity}", "number", ("quantity",), value=M("quantity", "sum")),
            KpiRecipe("Number of records", "number", (), value=M(None, "count")),
        ),
        charts=(
            ChartRecipe("bar", "{revenue} by {product}", "product", (M("revenue", "sum"),), ("revenue", "product"), 12),
            ChartRecipe("line", "{revenue} over time", "date", (M("revenue", "sum"),), ("revenue", "date")),
            ChartRecipe("horizontal_bar", "{revenue} by {region}", "region", (M("revenue", "sum"),), ("revenue", "region"), 15),
            ChartRecipe("donut", "Share of {revenue} by {product}", "product", (M("revenue", "sum"),), ("revenue", "product"), 8),
            ChartRecipe("bar", "{quantity} by {product}", "product", (M("quantity", "sum"),), ("quantity", "product"), 12),
        ),
    ),
    _t(
        id="finance", name="Financial Dashboard", icon="landmark",
        description="Income, expenses and cost ratio by account and period.",
        slots=(
            S("amount", "Amount / income", "numeric", True, "The main money column."),
            S("cost", "Cost / expenses (optional)", "numeric", False, "Enables the cost-ratio card and comparison charts."),
            S("account", "Account, department or cost centre", "categorical", True, "How the money is grouped."),
            S("period", "Period or date (optional)", "date", False, "Posting date, month, etc."),
        ),
        kpis=(
            KpiRecipe("Total {amount}", "currency", ("amount",), value=M("amount", "sum")),
            KpiRecipe("Total {cost}", "currency", ("cost",), value=M("cost", "sum")),
            KpiRecipe("{cost} as % of {amount}", "percentage", ("amount", "cost"),
                      numerator=M("cost", "sum"), denominator=M("amount", "sum"), multiplier=100),
            KpiRecipe("Average {amount} per record", "currency", ("amount",), value=M("amount", "avg")),
        ),
        charts=(
            ChartRecipe("bar", "{amount} by {account}", "account", (M("amount", "sum"),), ("amount", "account"), 12),
            ChartRecipe("line", "{amount} over time", "period", (M("amount", "sum"),), ("amount", "period")),
            ChartRecipe("bar", "{amount} and {cost} by {account}", "account", (M("amount", "sum"), M("cost", "sum")),
                        ("amount", "cost", "account"), 12),
            ChartRecipe("line", "{cost} over time", "period", (M("cost", "sum"),), ("cost", "period")),
            ChartRecipe("donut", "Share of {amount} by {account}", "account", (M("amount", "sum"),), ("amount", "account"), 8),
        ),
        notes="Ratios divide by zero safely: an empty result with an explanation, never 0.",
    ),
    _t(
        id="marketing", name="Marketing Dashboard", icon="megaphone",
        description="Results and spend by campaign and channel.",
        slots=(
            S("results", "Results (leads, conversions, clicks)", "numeric", True, "What the campaign produced."),
            S("spend", "Spend (optional)", "numeric", False, "Enables cost per result and the spend-vs-results chart."),
            S("campaign", "Campaign", "categorical", True, "Campaign name or id."),
            S("channel", "Channel (optional)", "categorical", False, "E.g. e-mail, social, search."),
            S("date", "Date (optional)", "date", False, "Campaign or report date."),
        ),
        kpis=(
            KpiRecipe("Total {results}", "number", ("results",), value=M("results", "sum")),
            KpiRecipe("Total {spend}", "currency", ("spend",), value=M("spend", "sum")),
            KpiRecipe("{spend} per {results}", "currency", ("spend", "results"),
                      numerator=M("spend", "sum"), denominator=M("results", "sum")),
            KpiRecipe("Number of records", "number", (), value=M(None, "count")),
        ),
        charts=(
            ChartRecipe("bar", "{results} by {campaign}", "campaign", (M("results", "sum"),), ("results", "campaign"), 12),
            ChartRecipe("donut", "Share of {results} by {channel}", "channel", (M("results", "sum"),), ("results", "channel"), 8),
            ChartRecipe("line", "{results} over time", "date", (M("results", "sum"),), ("results", "date")),
            ChartRecipe("scatter", "{spend} vs {results} by {campaign}", "campaign", (M("spend", "sum"), M("results", "sum")),
                        ("spend", "results", "campaign"), 50),
            ChartRecipe("horizontal_bar", "{spend} by {campaign}", "campaign", (M("spend", "sum"),), ("spend", "campaign"), 15),
        ),
    ),
    _t(
        id="inventory", name="Inventory Dashboard", icon="boxes",
        description="Stock on hand and stock value by item and location.",
        slots=(
            S("stock", "Quantity on hand", "numeric", True, "Units in stock."),
            S("value", "Stock value (optional)", "numeric", False, "Money value of the stock."),
            S("item", "Item or product", "categorical", True, "What is stored."),
            S("location", "Warehouse or category (optional)", "categorical", False, "Where or what kind."),
            S("date", "Date (optional)", "date", False, "Last movement or count date."),
        ),
        kpis=(
            KpiRecipe("Total {stock}", "number", ("stock",), value=M("stock", "sum")),
            KpiRecipe("Total {value}", "currency", ("value",), value=M("value", "sum")),
            KpiRecipe("Average {stock} per record", "number", ("stock",), value=M("stock", "avg")),
            KpiRecipe("Distinct {item}", "number", ("item",), value=M("item", "count_distinct")),
        ),
        charts=(
            ChartRecipe("horizontal_bar", "{stock} by {item}", "item", (M("stock", "sum"),), ("stock", "item"), 20),
            ChartRecipe("donut", "Share of {stock} by {location}", "location", (M("stock", "sum"),), ("stock", "location"), 8),
            ChartRecipe("bar", "{value} by {item}", "item", (M("value", "sum"),), ("value", "item"), 12),
            ChartRecipe("line", "{stock} over time", "date", (M("stock", "sum"),), ("stock", "date")),
        ),
    ),
    _t(
        id="hr", name="HR Dashboard", icon="users",
        description="Headcount and workforce mix by department, status and hiring date. One row per person works best.",
        slots=(
            S("department", "Department or team", "categorical", True, "Where people work."),
            S("status", "Status, grade or type (optional)", "categorical", False, "E.g. full-time, contractor, grade."),
            S("hired", "Hire date (optional)", "date", False, "For the hiring trend."),
            S("measure", "Salary, hours or score (optional)", "numeric", False, "A number to average per department."),
            S("person", "Employee id or name (optional)", "categorical", False, "Lets us count distinct people."),
        ),
        kpis=(
            KpiRecipe("Headcount (records)", "number", (), value=M(None, "count")),
            KpiRecipe("Distinct {person}", "number", ("person",), value=M("person", "count_distinct")),
            KpiRecipe("Average {measure}", "number", ("measure",), value=M("measure", "avg")),
            KpiRecipe("Total {measure}", "number", ("measure",), value=M("measure", "sum")),
        ),
        charts=(
            ChartRecipe("bar", "Headcount by {department}", "department", (M(None, "count"),), ("department",), 15),
            ChartRecipe("donut", "Headcount by {status}", "status", (M(None, "count"),), ("status",), 8),
            ChartRecipe("line", "Records by {hired}", "hired", (M(None, "count"),), ("hired",)),
            ChartRecipe("bar", "Average {measure} by {department}", "department", (M("measure", "avg"),),
                        ("measure", "department"), 15),
        ),
        notes="Headcount counts rows. If your sheet has several rows per person, map an id column and read 'Distinct'.",
    ),
    _t(
        id="operations", name="Operations Dashboard", icon="cog",
        description="Output, delays and quality by process, line or site.",
        slots=(
            S("output", "Output (units, jobs, throughput)", "numeric", True, "What was produced."),
            S("loss", "Delay, downtime or defects (optional)", "numeric", False, "Enables the loss cards and charts."),
            S("process", "Process, line or site", "categorical", True, "Where it happened."),
            S("status", "Status or shift (optional)", "categorical", False, "E.g. completed/late, day/night."),
            S("date", "Date (optional)", "date", False, "Shift or production date."),
        ),
        kpis=(
            KpiRecipe("Total {output}", "number", ("output",), value=M("output", "sum")),
            KpiRecipe("Total {loss}", "number", ("loss",), value=M("loss", "sum")),
            KpiRecipe("{loss} per {output}", "number", ("loss", "output"),
                      numerator=M("loss", "sum"), denominator=M("output", "sum")),
            KpiRecipe("Average {output} per record", "number", ("output",), value=M("output", "avg")),
        ),
        charts=(
            ChartRecipe("bar", "{output} by {process}", "process", (M("output", "sum"),), ("output", "process"), 12),
            ChartRecipe("bar", "{loss} by {process}", "process", (M("loss", "sum"),), ("loss", "process"), 12),
            ChartRecipe("line", "{output} over time", "date", (M("output", "sum"),), ("output", "date")),
            ChartRecipe("donut", "Records by {status}", "status", (M(None, "count"),), ("status",), 8),
        ),
    ),
)

BY_ID = {t.id: t for t in CATALOG}
