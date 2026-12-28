import math
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.ai.pricing import (
    CURRENCY,
    PRICING_SOURCE_URL,
    PRICING_VERSION,
    Rates,
    is_peak,
    pricing_for,
)
from app.ai.types import ChatMessage, TokenUsage

_MILLION = Decimal(1_000_000)
_QUANT = Decimal("0.00000001")  # 8 decimal places: sub-cent amounts stay visible


@dataclass(frozen=True)
class CostEstimate:
    amount: Decimal | None  # None when it cannot be worked out; never a made-up zero
    snapshot: dict[str, Any] | None
    reason: str | None = None


def estimate_input_tokens(messages: list[ChatMessage] | tuple[ChatMessage, ...]) -> int:
    """A deliberately high estimate (1 token per 3 characters + framing) used only for pre-request limits.
    Real usage always comes from the provider's response."""
    return sum(math.ceil(len(m.content) / 3) + 4 for m in messages) + 3


class CostService:
    def __init__(self, provider: str) -> None:
        self.provider = provider

    def has_price(self, model: str) -> bool:
        return pricing_for(self.provider, model) is not None

    def estimate(self, model: str, usage: TokenUsage, at: datetime) -> CostEstimate:
        pricing = pricing_for(self.provider, model)
        if pricing is None:
            return CostEstimate(None, None, "no_price_for_model")
        if usage.prompt_tokens is None or usage.completion_tokens is None:
            return CostEstimate(None, None, "usage_not_reported")
        peak = is_peak(at)
        rates = pricing.peak if peak else pricing.off_peak
        prompt = usage.prompt_tokens
        split_known = usage.cache_hit_tokens is not None
        hit = min(usage.cache_hit_tokens or 0, prompt)
        if usage.cache_miss_tokens is not None:
            miss = usage.cache_miss_tokens
        else:
            # Without a reported split every uncached-looking token is priced as a miss (the dearer rate).
            miss = prompt - hit
        out = usage.completion_tokens
        amount = (hit * rates.cache_hit + miss * rates.cache_miss + out * rates.output) / _MILLION
        snapshot = {
            "pricing_version": PRICING_VERSION,
            "source": PRICING_SOURCE_URL,
            "currency": CURRENCY,
            "schedule": "peak" if peak else "off_peak",
            "per_million_tokens": {
                "cache_hit": str(rates.cache_hit),
                "cache_miss": str(rates.cache_miss),
                "output": str(rates.output),
            },
            "billed_tokens": {"cache_hit": hit, "cache_miss": miss, "output": out},
            "cache_split_reported": split_known,
            "holidays_modelled": False,
        }
        return CostEstimate(amount.quantize(_QUANT, rounding=ROUND_HALF_UP), snapshot)

    def worst_case(self, model: str, input_tokens: int, max_output_tokens: int) -> Decimal | None:
        """Highest plausible cost of one request: all input as cache-miss, full output, peak rates."""
        pricing = pricing_for(self.provider, model)
        if pricing is None:
            return None
        rates: Rates = pricing.peak
        amount = (input_tokens * rates.cache_miss + max_output_tokens * rates.output) / _MILLION
        return amount.quantize(_QUANT, rounding=ROUND_HALF_UP)
