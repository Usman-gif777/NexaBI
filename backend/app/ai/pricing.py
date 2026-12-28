"""The one place that knows what AI calls cost.

Prices are USD per 1,000,000 tokens, copied from the official DeepSeek pricing page
(https://api-docs.deepseek.com/quick_start/pricing) as of ``PRICING_VERSION``. Providers change prices,
so nothing else in the code base hard-codes a rate, and every cost estimate stores a snapshot of the rates
it used (see ``CostService``) so old figures stay explainable after this table is updated.

Time-based pricing: DeepSeek charges the *peak* rate 01:00-04:00 and 06:00-10:00 UTC Monday-Friday and half
that otherwise. Chinese public holidays are off-peak at DeepSeek but are **not modelled** here, so on those
days an estimate is at most twice the real charge (it errs high, never low).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

PRICING_VERSION = "2026-11-30"
PRICING_SOURCE_URL = "https://api-docs.deepseek.com/quick_start/pricing"
CURRENCY = "USD"


@dataclass(frozen=True)
class Rates:
    """USD per 1M tokens."""

    cache_hit: Decimal
    cache_miss: Decimal
    output: Decimal


@dataclass(frozen=True)
class ModelPricing:
    peak: Rates
    off_peak: Rates


def _p(hit: str, miss: str, out: str, off_hit: str, off_miss: str, off_out: str) -> ModelPricing:
    return ModelPricing(
        peak=Rates(Decimal(hit), Decimal(miss), Decimal(out)),
        off_peak=Rates(Decimal(off_hit), Decimal(off_miss), Decimal(off_out)),
    )


PRICING: dict[str, dict[str, ModelPricing]] = {
    "deepseek": {
        "deepseek-flash": _p("0.006", "0.30", "1.20", "0.003", "0.15", "0.60"),
        "deepseek-v4-pro": _p("0.044", "1.32", "3.96", "0.022", "0.66", "1.98"),
    }
}


def pricing_for(provider: str, model: str) -> ModelPricing | None:
    return PRICING.get(provider, {}).get(model)


def known_models(provider: str) -> list[str]:
    return sorted(PRICING.get(provider, {}))


def is_peak(at: datetime) -> bool:
    """Peak hours (UTC, Mon-Fri). Holidays are not modelled; see the module docstring."""
    utc = at.astimezone(UTC) if at.tzinfo else at.replace(tzinfo=UTC)
    return utc.weekday() < 5 and (1 <= utc.hour < 4 or 6 <= utc.hour < 10)
