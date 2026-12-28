"""Chooses the configured provider. Adding a provider = writing one class and registering one factory;
nothing else changes. Only DeepSeek exists today: the planned names are listed so the UI can say
"not implemented" instead of pretending."""

from collections.abc import Callable

import httpx

from app.ai.base import AIProvider
from app.ai.providers.deepseek import DeepSeekProvider
from app.core.config import Settings

ProviderFactory = Callable[[Settings, httpx.Client | None], AIProvider]


def _deepseek(settings: Settings, client: httpx.Client | None) -> AIProvider:
    return DeepSeekProvider(
        api_key=settings.deepseek_key,
        model=settings.ai_model,
        base_url=settings.ai_base_url,
        timeout_seconds=settings.ai_request_timeout_seconds,
        client=client,
    )


_FACTORIES: dict[str, ProviderFactory] = {"deepseek": _deepseek}
# Architecturally anticipated, NOT implemented. Never shown as working integrations.
PLANNED_PROVIDERS: tuple[str, ...] = ("gemini", "openai", "anthropic", "ollama")


def implemented_providers() -> list[str]:
    return sorted(_FACTORIES)


def build_provider(settings: Settings, client: httpx.Client | None = None) -> AIProvider | None:
    """The provider named by AI_PROVIDER, or None when that name has no implementation."""
    factory = _FACTORIES.get(settings.ai_provider)
    return factory(settings, client) if factory else None
