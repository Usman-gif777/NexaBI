import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from app.ai.exceptions import public_message
from app.ai.schemas import (
    BudgetRead,
    DailyRead,
    Period,
    UsageByDate,
    UsageByModel,
    UsageHistoryItem,
    UsageHistoryPage,
    UsageRead,
    UsageTotals,
)
from app.ai.services.cost_service import CostEstimate
from app.ai.types import TokenUsage
from app.core.config import Settings
from app.models.ai import AIUsage
from app.repositories.ai_usage_repository import AIUsageRepository

ZERO = Decimal(0)
CENT = Decimal("0.01")


def utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; everything stored here is UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def day_bounds(now: datetime) -> tuple[datetime, datetime]:
    start = datetime.combine(now.astimezone(UTC).date(), time.min, tzinfo=UTC)
    return start, start + timedelta(days=1)


def month_bounds(now: datetime) -> tuple[datetime, datetime]:
    now = now.astimezone(UTC)
    start = datetime(now.year, now.month, 1, tzinfo=UTC)
    end = datetime(now.year + (now.month == 12), now.month % 12 + 1, 1, tzinfo=UTC)
    return start, end


class UsageService:
    """Persists one row per request and answers the usage/limit questions. Periods are UTC calendar
    days/months. Rows hold counts, cost and a rate snapshot only: never prompts, responses or secrets."""

    def __init__(
        self,
        repo: AIUsageRepository,
        settings: Settings,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        *,
        actor_id: uuid.UUID | None = None,
        view_user_id: uuid.UUID | None = None,
    ) -> None:
        """`actor_id` stamps the rows this service writes. `view_user_id` limits what it READS back to one person's rows
        (ordinary users); administrators pass None and see everything. Limit enforcement always uses global figures."""
        self.repo = repo
        self.settings = settings
        self.actor_id = actor_id
        self.view_user_id = view_user_id
        self.clock = clock

    # ------------------------------------------------------------------ writing
    def record(
        self,
        *,
        provider: str,
        model: str,
        request_type: str,
        status: str,
        usage: TokenUsage | None = None,
        cost: CostEstimate | None = None,
        duration_ms: int | None = None,
        error_code: str | None = None,
    ) -> AIUsage:
        usage = usage or TokenUsage()
        row = AIUsage(
            provider=provider,
            model=model,
            request_type=request_type,
            user_id=self.actor_id,
            status=status,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
            cached_prompt_tokens=usage.cache_hit_tokens,
            usage_reported=usage.reported,
            estimated_cost_usd=cost.amount if cost else None,
            pricing_snapshot=cost.snapshot if cost else None,
            request_duration_ms=duration_ms,
            error_code=error_code,
            created_at=self.clock(),
        )
        self.repo.add(row)
        self.repo.db.commit()
        return row

    # ------------------------------------------------------------------ limits
    def requests_today(self, user_id: uuid.UUID | None = None) -> int:
        return self.repo.count_sent(*day_bounds(self.clock()), user_id=user_id)

    def spent_this_month(self, user_id: uuid.UUID | None = None) -> Decimal:
        start, end = month_bounds(self.clock())
        return sum(
            (r.estimated_cost_usd or ZERO for r in self.repo.rows_between(start, end, user_id)), ZERO
        )

    # ------------------------------------------------------------------ reading
    def last_connection_events(self) -> tuple[AIUsage | None, AIUsage | None]:
        ok = self.repo.latest("connection_test", ("success",))
        failed = self.repo.latest("connection_test", ("error",))
        return ok, failed

    def retag(self, usage_id, request_type: str) -> None:  # type: ignore[no-untyped-def]
        """Re-label a finished request (e.g. a generation turn that turned out to be a clarification)."""
        self.repo.retag(usage_id, request_type)

    def last_error(self) -> AIUsage | None:
        return self.repo.latest_error()

    def usage(self, period: Period) -> UsageRead:
        now = self.clock()
        if period == "today":
            start, end = day_bounds(now)
        elif period == "month":
            start, end = month_bounds(now)
        else:
            start = end = None
        rows = self.repo.rows_between(start, end, self.view_user_id)
        sent = [r for r in rows if r.status != "blocked"]

        def ints(items: list[AIUsage], attr: str) -> int:
            return sum(getattr(r, attr) or 0 for r in items)

        def cost(items: list[AIUsage]) -> Decimal:
            return sum((r.estimated_cost_usd or ZERO for r in items), ZERO)

        totals = UsageTotals(
            total_requests=len(sent),
            successful_requests=sum(r.status == "success" for r in sent),
            failed_requests=sum(r.status == "error" for r in sent),
            blocked_requests=len(rows) - len(sent),
            prompt_tokens=ints(sent, "prompt_tokens"),
            completion_tokens=ints(sent, "completion_tokens"),
            total_tokens=ints(sent, "total_tokens"),
            cached_prompt_tokens=ints(sent, "cached_prompt_tokens"),
            requests_without_usage=sum(not r.usage_reported for r in sent),
            estimated_cost_usd=cost(sent),
        )
        by_model_rows: dict[str, list[AIUsage]] = defaultdict(list)
        by_date_rows: dict[object, list[AIUsage]] = defaultdict(list)
        for r in sent:
            by_model_rows[r.model].append(r)
            by_date_rows[utc(r.created_at).date()].append(r)

        spent = self.spent_this_month(self.view_user_id)
        budget = self.settings.ai_monthly_budget_usd
        return UsageRead(
            period=period,
            period_start=start,
            period_end=end,
            totals=totals,
            by_model=[
                UsageByModel(
                    model=m,
                    requests=len(items),
                    prompt_tokens=ints(items, "prompt_tokens"),
                    completion_tokens=ints(items, "completion_tokens"),
                    total_tokens=ints(items, "total_tokens"),
                    estimated_cost_usd=cost(items),
                )
                for m, items in sorted(by_model_rows.items())
            ],
            by_date=[
                UsageByDate(
                    date=d,  # type: ignore[arg-type]
                    requests=len(items),
                    prompt_tokens=ints(items, "prompt_tokens"),
                    completion_tokens=ints(items, "completion_tokens"),
                    total_tokens=ints(items, "total_tokens"),
                    estimated_cost_usd=cost(items),
                )
                for d, items in sorted(by_date_rows.items(), key=lambda kv: str(kv[0]))
            ],
            budget=BudgetRead(
                monthly_budget_usd=budget,
                spent_usd=spent,
                remaining_usd=max(budget - spent, ZERO),
                percent_used=float(spent / budget * 100) if budget > 0 else None,
            ),
            daily=DailyRead(
                limit=self.settings.ai_max_requests_per_day, used=self.requests_today(self.view_user_id)
            ),
            scope="own" if self.view_user_id else "all",
            note=(
                "Costs are estimates from the token counts the provider reported and the price table in "
                "use when each request was made; the provider's own billing is authoritative. Requests whose "
                "token usage was not reported are counted but add no tokens or cost."
            ),
        )

    def history(self, page: int, page_size: int, status: str | None) -> UsageHistoryPage:
        rows, total = self.repo.page(page, page_size, status, self.view_user_id)
        return UsageHistoryPage(
            items=[
                UsageHistoryItem(
                    id=r.id,
                    created_at=utc(r.created_at),
                    provider=r.provider,
                    model=r.model,
                    request_type=r.request_type,
                    status=r.status,  # type: ignore[arg-type]
                    prompt_tokens=r.prompt_tokens,
                    completion_tokens=r.completion_tokens,
                    total_tokens=r.total_tokens,
                    usage_reported=r.usage_reported,
                    estimated_cost_usd=r.estimated_cost_usd,
                    request_duration_ms=r.request_duration_ms,
                    error_code=r.error_code,
                    error_message=public_message(r.error_code),
                )
                for r in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
        )
