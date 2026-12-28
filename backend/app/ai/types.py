"""Plain value types shared by providers and services (no I/O, no framework imports)."""

from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class TokenUsage:
    """Token counts exactly as the provider reported them. ``None`` means "not reported" (never 0)."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    cache_hit_tokens: int | None = None
    cache_miss_tokens: int | None = None

    @property
    def reported(self) -> bool:
        return self.prompt_tokens is not None and self.completion_tokens is not None


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    usage: TokenUsage
    model: str
    finish_reason: str | None
    data: Any | None = None  # parsed JSON object, only for JSON-mode calls
