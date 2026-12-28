from abc import ABC, abstractmethod
from collections.abc import Sequence

from app.ai.types import ChatMessage, ProviderResponse


class AIProvider(ABC):
    """What every AI provider must offer. Providers translate to/from one external API and normalise
    its errors into ``app.ai.exceptions``; they know nothing about budgets, storage or NexaBI data."""

    name: str

    def __init__(self, model: str) -> None:
        self.model = model

    @property
    @abstractmethod
    def configured(self) -> bool:
        """True when credentials are present. Says nothing about whether they are valid."""

    @abstractmethod
    def generate_text(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float | None = None,
    ) -> ProviderResponse:
        """Plain text generation. Raises an ``AIError`` subclass on failure."""

    @abstractmethod
    def generate_json(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
    ) -> ProviderResponse:
        """JSON-object generation. The result's ``data`` is a parsed JSON object; its *shape* is not
        checked here (that is the caller's Pydantic schema)."""
