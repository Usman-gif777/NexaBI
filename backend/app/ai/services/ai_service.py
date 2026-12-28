"""The one door to the AI provider. Every request passes the same checks (enabled, provider, key, size,
daily limit, price, monthly budget), is retried a small bounded number of times for transient failures, and
leaves exactly one usage row per attempt. Nothing here executes model output: JSON is parsed and validated
against a Pydantic schema, nothing more.

Limits are best-effort, not a hard cap: costs are estimates, the in-flight ledger is per process, and the
provider's own billing is authoritative."""

import threading
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import TypeVar
from urllib.parse import urlsplit

from pydantic import BaseModel, ValidationError

from app.ai.base import AIProvider
from app.ai.exceptions import (
    AIBlockedError,
    AIBudgetExceededError,
    AIDailyLimitError,
    AIDisabledError,
    AIEmptyResponseError,
    AIError,
    AINotConfiguredError,
    AIPricingUnavailableError,
    AIProviderUnsupportedError,
    AIRequestTooLargeError,
    AIResponseTooLargeError,
    AIValidationError,
    public_message,
)
from app.ai.pricing import PRICING_SOURCE_URL, PRICING_VERSION, known_models
from app.ai.registry import PLANNED_PROVIDERS, implemented_providers
from app.ai.schemas import (
    AIAvailability,
    AIErrorInfo,
    AILimits,
    AIStatusRead,
    ConnectionState,
    ConnectionTestResult,
)
from app.ai.services.cost_service import (
    CostEstimate,
    CostService,
    estimate_input_tokens,
)
from app.ai.services.usage_service import UsageService, month_bounds, utc
from app.ai.types import ChatMessage, ProviderResponse
from app.core.config import Settings

T = TypeVar("T", bound=BaseModel)
ZERO = Decimal(0)


class _Ledger:
    """Requests that have passed the pre-checks but are not yet recorded. Without it, concurrent requests
    would all see the same 'spent so far' and could overshoot the budget together."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.cost = ZERO
        self.count = 0

    def reserve(self, cost: Decimal, check: Callable[[Decimal, int], None]) -> None:
        with self._lock:
            check(self.cost, self.count)
            self.cost += cost
            self.count += 1

    def release(self, cost: Decimal) -> None:
        with self._lock:
            self.cost = max(self.cost - cost, ZERO)
            self.count = max(self.count - 1, 0)


LEDGER = _Ledger()


@dataclass
class CallInfo:
    """What the last successful call cost, for the response's usage metadata (never prompt or response text)."""

    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    estimated_cost_usd: Decimal | None
    duration_ms: int
    attempts: int
    usage_id: uuid.UUID | None


class AIService:
    def __init__(
        self,
        provider: AIProvider | None,
        usage: UsageService,
        settings: Settings,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.provider = provider
        self.usage = usage
        self.settings = settings
        self.cost = CostService(settings.ai_provider)
        self.sleep = sleep
        self.last_call: CallInfo | None = None

    # ------------------------------------------------------------------ public API
    def generate_text(
        self,
        messages: Sequence[ChatMessage],
        *,
        request_type: str = "text",
        max_tokens: int | None = None,
        temperature: float | None = None,
        allow_empty: bool = False,
    ) -> ProviderResponse:
        limit = self._clamp(max_tokens)

        def call(provider: AIProvider) -> tuple[ProviderResponse, ProviderResponse]:
            resp = provider.generate_text(messages, max_tokens=limit, temperature=temperature)
            if not resp.text.strip() and not allow_empty:
                raise AIEmptyResponseError(usage=resp.usage)
            return resp, resp

        return self._run(request_type, messages, limit, call, self.settings.ai_max_retries)

    def generate_structured(
        self,
        messages: Sequence[ChatMessage],
        schema: type[T],
        *,
        request_type: str = "structured",
        max_tokens: int | None = None,
    ) -> T:
        limit = self._clamp(max_tokens)

        def call(provider: AIProvider) -> tuple[T, ProviderResponse]:
            resp = provider.generate_json(messages, max_tokens=limit)
            if len(resp.text) > self.settings.ai_max_response_chars:
                raise AIResponseTooLargeError(usage=resp.usage)
            try:
                return schema.model_validate(resp.data), resp
            except ValidationError as exc:
                # Only where and why it failed: error inputs would echo the model's output.
                problems = [{"loc": [str(p) for p in e["loc"]], "type": e["type"]} for e in exc.errors()]
                raise AIValidationError(usage=resp.usage, details=problems) from None

        return self._run(request_type, messages, limit, call, self.settings.ai_max_retries)

    def test_connection(self) -> ConnectionTestResult:
        """Explicit, user-initiated, one tiny request, no retries. Never raises for an expected failure."""
        started = self._now()
        provider_name, model = self.settings.ai_provider, self.settings.ai_model

        def result(ok: bool, state: str, message: str, code: str | None = None, **extra: object) -> ConnectionTestResult:
            return ConnectionTestResult(
                ok=ok, state=state, message=message, error_code=code,  # type: ignore[arg-type]
                provider=provider_name, model=model, tested_at=started, **extra,  # type: ignore[arg-type]
            )

        messages = [
            ChatMessage("system", "This is a connectivity check. Reply with the single word OK."),
            ChatMessage("user", "ping"),
        ]
        begin = time.perf_counter()
        ping_tokens = self.settings.ai_connection_test_max_tokens

        def ping(p: AIProvider) -> tuple[ProviderResponse, ProviderResponse]:
            # Any non-error answer proves key and endpoint work, even a blank or length-capped one.
            resp = p.generate_text(messages, max_tokens=ping_tokens)
            return resp, resp

        try:
            resp = self._run("connection_test", messages, ping_tokens, ping, retries=0)
        except AIBlockedError as exc:
            state = {
                "ai_disabled": "disabled",
                "ai_not_configured": "not_configured",
                "ai_provider_unsupported": "unsupported_provider",
            }.get(exc.code, "blocked")
            return result(False, state, exc.message, exc.code)
        except AIError as exc:
            return result(False, "failed", exc.message, exc.code)
        cost = self.cost.estimate(self.settings.ai_model, resp.usage, started).amount
        return result(
            True, "ok", "Connected. The provider accepted the key and answered.",
            latency_ms=int((time.perf_counter() - begin) * 1000),
            prompt_tokens=resp.usage.prompt_tokens, completion_tokens=resp.usage.completion_tokens,
            estimated_cost_usd=cost,
        )

    def availability(self) -> AIAvailability:
        ready = bool(self.settings.ai_enabled and self.provider is not None and self.provider.configured)
        return AIAvailability(available=ready)

    def status(self) -> AIStatusRead:
        s = self.settings
        now = self._now()
        start, end = month_bounds(now)
        supported = self.provider is not None
        configured = bool(self.provider and self.provider.configured)
        ok_row, fail_row = self.usage.last_connection_events()
        err_row = self.usage.last_error()
        state: ConnectionState
        if not s.ai_enabled:
            state = "disabled"
        elif not supported:
            state = "unsupported_provider"
        elif not configured:
            state = "not_configured"
        elif ok_row is None and fail_row is None:
            state = "untested"
        elif fail_row is not None and (ok_row is None or utc(fail_row.created_at) > utc(ok_row.created_at)):
            state = "failing"
        else:
            state = "ok"
        return AIStatusRead(
            enabled=s.ai_enabled,
            provider=s.ai_provider,
            provider_supported=supported,
            implemented_providers=implemented_providers(),
            planned_providers=list(PLANNED_PROVIDERS),
            model=s.ai_model,
            model_has_price=self.cost.has_price(s.ai_model),
            known_models=known_models(s.ai_provider),
            base_url_host=urlsplit(s.ai_base_url).hostname or "",
            api_key_configured=configured,
            connection_state=state,
            last_successful_test_at=utc(ok_row.created_at) if ok_row else None,
            last_error=AIErrorInfo(
                code=err_row.error_code or "ai_error",
                message=public_message(err_row.error_code) or "The AI request failed.",
                at=utc(err_row.created_at),
            ) if err_row else None,
            period_start=start,
            period_end=end,
            limits=AILimits(
                monthly_budget_usd=s.ai_monthly_budget_usd,
                max_requests_per_day=s.ai_max_requests_per_day,
                max_request_tokens=s.ai_max_request_tokens,
                max_output_tokens=s.ai_max_output_tokens,
                request_timeout_seconds=s.ai_request_timeout_seconds,
                max_retries=s.ai_max_retries,
            ),
            requests_today=self.usage.requests_today(),
            spent_this_month_usd=self.usage.spent_this_month(),
            pricing_version=PRICING_VERSION,
            pricing_source=PRICING_SOURCE_URL,
        )

    # ------------------------------------------------------------------ internals
    def _now(self) -> datetime:
        return self.usage.clock().astimezone(UTC)

    def _clamp(self, requested: int | None) -> int:
        cap = self.settings.ai_max_output_tokens
        return cap if requested is None else max(1, min(requested, cap))

    def _preflight(
        self, request_type: str, messages: Sequence[ChatMessage], max_tokens: int
    ) -> tuple[AIProvider, Decimal]:
        """Raises an AIBlockedError (recorded as 'blocked', nothing sent) or returns the provider and the
        cost reserved for this request."""
        s = self.settings
        model = s.ai_model
        try:
            if not s.ai_enabled:
                raise AIDisabledError()
            if self.provider is None:
                raise AIProviderUnsupportedError()
            if not self.provider.configured:
                raise AINotConfiguredError()
            input_tokens = estimate_input_tokens(list(messages))
            if input_tokens + max_tokens > s.ai_max_request_tokens:
                raise AIRequestTooLargeError()
            worst = self.cost.worst_case(model, input_tokens, max_tokens)
            if worst is None:
                raise AIPricingUnavailableError()
            sent_today = self.usage.requests_today()
            spent = self.usage.spent_this_month()

            def check(inflight_cost: Decimal, inflight_count: int) -> None:
                if sent_today + inflight_count >= s.ai_max_requests_per_day:
                    raise AIDailyLimitError()
                if spent + inflight_cost + worst > s.ai_monthly_budget_usd:
                    raise AIBudgetExceededError()

            LEDGER.reserve(worst, check)
            return self.provider, worst
        except AIBlockedError as exc:
            self.usage.record(
                provider=s.ai_provider, model=model, request_type=request_type,
                status="blocked", error_code=exc.code,
            )
            raise

    def _run(
        self,
        request_type: str,
        messages: Sequence[ChatMessage],
        max_tokens: int,
        call: Callable[[AIProvider], tuple[T, ProviderResponse]] | Callable[[AIProvider], tuple[ProviderResponse, ProviderResponse]],
        retries: int,
    ):
        s = self.settings
        attempt = 0
        while True:
            provider, reserved = self._preflight(request_type, messages, max_tokens)
            begin = time.perf_counter()
            try:
                value, resp = call(provider)
            except AIError as exc:
                elapsed = int((time.perf_counter() - begin) * 1000)
                try:
                    cost = self._cost(exc.usage) if exc.usage else None
                    self.usage.record(
                        provider=s.ai_provider, model=s.ai_model, request_type=request_type,
                        status="error", usage=exc.usage, cost=cost, duration_ms=elapsed,
                        error_code=exc.code,
                    )
                finally:
                    LEDGER.release(reserved)
                if exc.retryable and attempt < retries:
                    attempt += 1
                    self.sleep(s.ai_retry_backoff_seconds * attempt)
                    continue
                raise
            elapsed = int((time.perf_counter() - begin) * 1000)
            try:
                cost = self._cost(resp.usage)
                row = self.usage.record(
                    provider=s.ai_provider, model=s.ai_model, request_type=request_type,
                    status="success", usage=resp.usage, cost=cost, duration_ms=elapsed,
                )
                self.last_call = CallInfo(
                    s.ai_model, resp.usage.prompt_tokens, resp.usage.completion_tokens, cost.amount, elapsed,
                    attempt + 1, row.id,
                )
            finally:
                LEDGER.release(reserved)
            return value

    def _cost(self, usage) -> CostEstimate:
        return self.cost.estimate(self.settings.ai_model, usage, self._now())
