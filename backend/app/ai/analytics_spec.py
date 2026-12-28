"""What the model returns for a question (an analytical INTENT, aliases only) and for an explanation.

An intent is an untrusted request to run something with NexaBI's own engine. It never contains an expression,
SQL or code: only a closed set of intent names, aliases the server offered, and plain filter values.
"""

from typing import Literal

from pydantic import Field

from app.ai.spec import AIMeasure, Loose
from app.modules.bi_engine.schemas.common import FilterOperator

IntentName = Literal[
    "single_metric", "grouped", "ranking", "distribution", "time_series", "comparison", "kpi_explanation",
    "unsupported", "clarification",
]


class AIIntentFilter(Loose):
    field: str = Field(max_length=20)
    operator: FilterOperator
    value: str | int | float | bool | None = None
    value_to: str | int | float | bool | None = None


class AnalyticalIntent(Loose):
    intent: IntentName
    worksheet: str | None = Field(default=None, max_length=20)
    measure: AIMeasure | None = None
    dimension: str | None = Field(default=None, max_length=20)
    date_field: str | None = Field(default=None, max_length=20)
    date_grain: Literal["year", "quarter", "month", "week", "day"] | None = None
    sort_dir: Literal["asc", "desc"] | None = None
    limit: int | None = Field(default=None, ge=1, le=1000)
    comparison: Literal["previous_period", "year_over_year"] | None = None
    period: str | None = Field(default=None, max_length=20)
    kpi: str | None = Field(default=None, max_length=20)
    filters: list[AIIntentFilter] = Field(default_factory=list, max_length=8)
    clarification_questions: list[str] = Field(default_factory=list, max_length=4)
    unsupported_reason: str | None = Field(default=None, max_length=300)
    assumptions: list[str] = Field(default_factory=list, max_length=6)


class AIExplanation(Loose):
    summary: str = Field(default="", max_length=1200)
    notes: list[str] = Field(default_factory=list, max_length=4)


class AIInsightItem(Loose):
    text: str = Field(max_length=500)
    metrics: list[str] = Field(default_factory=list, max_length=6)


class AIInsights(Loose):
    headline: str = Field(default="", max_length=300)
    findings: list[AIInsightItem] = Field(default_factory=list, max_length=8)
    interpretations: list[AIInsightItem] = Field(default_factory=list, max_length=6)
    recommendations: list[str] = Field(default_factory=list, max_length=6)
    data_quality: list[str] = Field(default_factory=list, max_length=6)


class AISuggestions(Loose):
    questions: list[str] = Field(default_factory=list, max_length=6)
    widgets: list[dict] = Field(default_factory=list, max_length=4)
