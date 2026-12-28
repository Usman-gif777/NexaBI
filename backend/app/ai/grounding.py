"""Checks that model-written text only repeats numbers the BI engine produced, and avoids causal claims."""

import re
from collections.abc import Iterable

_NUM = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?")
_CAUSAL = re.compile(
    r"\b(because|caused|causes|causing|due to|led to|leads to|driven by|result of|resulted|thanks to|owing to|"
    r"as a result|attributable|responsible for)\b",
    re.IGNORECASE,
)


def normalise(token: str) -> str:
    t = token.replace(",", "").lstrip("+")
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return t.lstrip("0") or "0" if t.lstrip("-").isdigit() or "." in t else t


def numbers_in(text: str) -> set[str]:
    return {normalise(m.group()) for m in _NUM.finditer(text or "")}


def allowed_numbers(*sources: Iterable[str | None]) -> set[str]:
    out: set[str] = set()
    for src in sources:
        for s in src:
            if s:
                out |= numbers_in(str(s))
                # "-12.5" may be quoted as "12.5" (a drop of 12.5%)
                out |= {n.lstrip("-") for n in numbers_in(str(s))}
    return out


def ungrounded(text: str, allowed: set[str]) -> list[str]:
    """Numbers in `text` that are not among the verified ones."""
    return sorted(n for n in numbers_in(text) if n not in allowed and n.lstrip("-") not in allowed)


def has_causal_claim(text: str) -> bool:
    return bool(_CAUSAL.search(text or ""))
