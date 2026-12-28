"""Pydantic schemas for the /ai API. None of them can carry a credential, a prompt or a model response."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

ConnectionState = Literal[
    "disabled", "unsupported_provider", "not_configured", "untested", "ok", "failing"
]
Period = Literal["month", "today", "all"]


class AILimits(BaseModel):
    monthly_budget_usd: Decimal
    max_requests_per_day: int
    max_request_tokens: int
    max_output_tokens: int
    request_timeout_seconds: float
    max_retries: int


class AIErrorInfo(BaseModel):
    code: str
    message: str
    at: datetime


class AIAvailability(BaseModel):
    """All an ordinary user may learn about AI: whether the features can be used right now. No provider, model,
    endpoint, limits, spend or error details (those are administrator-only, see AIStatusRead)."""

    available: bool


class AIStatusRead(BaseModel):
    enabled: bool
    provider: str
    provider_supported: bool
    implemented_providers: list[str]
    planned_providers: list[str]
    model: str
    model_has_price: bool
    known_models: list[str]
    base_url_host: str
    api_key_configured: bool  # a yes/no only; the key itself is never returned
    connection_state: ConnectionState
    last_successful_test_at: datetime | None
    last_error: AIErrorInfo | None
    period_start: datetime
    period_end: datetime
    limits: AILimits
    requests_today: int
    spent_this_month_usd: Decimal
    cost_is_estimate: bool = True
    pricing_version: str
    pricing_source: str


class ConnectionTestResult(BaseModel):
    ok: bool
    state: Literal["ok", "failed", "disabled", "not_configured", "unsupported_provider", "blocked"]
    message: str
    error_code: str | None = None
    provider: str
    model: str
    latency_ms: int | None = None
    tested_at: datetime
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    estimated_cost_usd: Decimal | None = None


class UsageTotals(BaseModel):
    total_requests: int  # requests that reached the provider (successful + failed)
    successful_requests: int
    failed_requests: int
    blocked_requests: int  # refused locally by a limit; never sent, never billed
    prompt_tokens: int  # sums include only requests whose usage the provider reported
    completion_tokens: int
    total_tokens: int
    cached_prompt_tokens: int
    requests_without_usage: int
    estimated_cost_usd: Decimal


class UsageByModel(BaseModel):
    model: str
    requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: Decimal


class UsageByDate(BaseModel):
    date: date
    requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: Decimal


class BudgetRead(BaseModel):
    monthly_budget_usd: Decimal
    spent_usd: Decimal
    remaining_usd: Decimal
    percent_used: float | None


class DailyRead(BaseModel):
    limit: int
    used: int


class UsageRead(BaseModel):
    period: Period
    period_start: datetime | None
    period_end: datetime | None
    totals: UsageTotals
    by_model: list[UsageByModel]
    by_date: list[UsageByDate]
    budget: BudgetRead  # always the current calendar month, whatever the requested period
    daily: DailyRead
    cost_is_estimate: bool = True
    note: str
    # "own" = only this person's requests (ordinary users); "all" = everyone's (administrators).
    scope: Literal["own", "all"] = "all"


class UsageHistoryItem(BaseModel):
    id: uuid.UUID
    created_at: datetime
    provider: str
    model: str
    request_type: str
    status: Literal["success", "error", "blocked"]
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    usage_reported: bool
    estimated_cost_usd: Decimal | None
    request_duration_ms: int | None
    error_code: str | None
    error_message: str | None


class UsageHistoryPage(BaseModel):
    items: list[UsageHistoryItem]
    total: int
    page: int
    page_size: int
