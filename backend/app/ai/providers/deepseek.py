"""DeepSeek through its OpenAI-compatible chat completions API (https://api-docs.deepseek.com/).

Plain ``httpx`` is used (already a dependency); the request/response shape is the OpenAI-compatible one,
so a future OpenAI-style provider can reuse most of this."""

import json
import logging
from collections.abc import Sequence
from typing import Any

import httpx

from app.ai.base import AIProvider
from app.ai.exceptions import (
    AIAuthenticationError,
    AIContentFilteredError,
    AIEmptyResponseError,
    AIInsufficientBalanceError,
    AIInvalidJSONError,
    AIInvalidRequestError,
    AINetworkError,
    AINotConfiguredError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    AITruncatedResponseError,
)
from app.ai.types import ChatMessage, ProviderResponse, TokenUsage

logger = logging.getLogger(__name__)


class DeepSeekProvider(AIProvider):
    name = "deepseek"

    def __init__(
        self,
        *,
        api_key: str | None,
        model: str,
        base_url: str,
        timeout_seconds: float,
        client: httpx.Client | None = None,
    ) -> None:
        super().__init__(model)
        self._api_key = (api_key or "").strip() or None
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._timeout = httpx.Timeout(timeout_seconds, connect=min(10.0, timeout_seconds))
        self._client = client  # injected in tests (httpx.MockTransport); otherwise one is made per call

    def __repr__(self) -> str:  # never let the key leak through a debugger, traceback or log
        return f"DeepSeekProvider(model={self.model!r}, configured={self.configured})"

    @property
    def configured(self) -> bool:
        return self._api_key is not None

    # ------------------------------------------------------------------ public API
    def generate_text(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float | None = None,
    ) -> ProviderResponse:
        choice, usage = self._complete(messages, max_tokens, temperature, json_mode=False)
        text = _content(choice)
        finish = choice.get("finish_reason")
        _check_finish(finish, usage)
        return ProviderResponse(text=text, usage=usage, model=self.model, finish_reason=finish)

    def generate_json(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
    ) -> ProviderResponse:
        # JSON mode requires the word "json" in the prompt (DeepSeek JSON-output guide).
        if not any("json" in m.content.lower() for m in messages):
            raise AIInvalidRequestError("JSON mode needs a prompt that explicitly asks for JSON.")
        choice, usage = self._complete(messages, max_tokens, None, json_mode=True)
        finish = choice.get("finish_reason")
        _check_finish(finish, usage)
        if finish == "length":
            raise AITruncatedResponseError(usage=usage)
        text = _content(choice)
        # DeepSeek replaces non-JSON output with spaces, so blank content means "no usable JSON".
        if not text.strip():
            raise AIEmptyResponseError(usage=usage)
        try:
            data = json.loads(text)
        except ValueError:
            raise AIInvalidJSONError(usage=usage) from None
        if not isinstance(data, dict):
            raise AIInvalidJSONError("The AI response was JSON but not a JSON object.", usage=usage)
        return ProviderResponse(text=text, usage=usage, model=self.model, finish_reason=finish, data=data)

    # ------------------------------------------------------------------ transport
    def _complete(
        self,
        messages: Sequence[ChatMessage],
        max_tokens: int,
        temperature: float | None,
        *,
        json_mode: bool,
    ) -> tuple[dict[str, Any], TokenUsage]:
        if self._api_key is None:
            raise AINotConfiguredError()
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "stream": False,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if temperature is not None:
            body["temperature"] = temperature
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        try:
            if self._client is not None:
                response = self._client.post(self._url, json=body, headers=headers, timeout=self._timeout)
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.post(self._url, json=body, headers=headers)
        except httpx.TimeoutException:
            raise AITimeoutError() from None
        except httpx.HTTPError:
            raise AINetworkError() from None

        _raise_for_status(response.status_code)
        try:
            payload = response.json()
        except ValueError:
            raise AIProviderError("The AI provider sent a response that could not be read.") from None
        usage = _usage(payload.get("usage") if isinstance(payload, dict) else None)
        choices = payload.get("choices") if isinstance(payload, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise AIProviderError("The AI provider sent an unexpected response.", usage=usage)
        return choices[0], usage


# ---------------------------------------------------------------------------- helpers
def _raise_for_status(status: int) -> None:
    """Map HTTP status codes (DeepSeek error-code table) to normalised errors. The body is never used."""
    if status < 400:
        return
    if status == 401:
        raise AIAuthenticationError()
    if status == 402:
        raise AIInsufficientBalanceError()
    if status in (400, 422):
        raise AIInvalidRequestError()
    if status == 429:
        raise AIRateLimitError()
    raise AIProviderError(f"The AI provider reported an error (HTTP {status}).")


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _usage(raw: Any) -> TokenUsage:
    if not isinstance(raw, dict):
        return TokenUsage()
    prompt = _int(raw.get("prompt_tokens"))
    completion = _int(raw.get("completion_tokens"))
    total = _int(raw.get("total_tokens"))
    hit = _int(raw.get("prompt_cache_hit_tokens"))
    if hit is None and isinstance(raw.get("prompt_tokens_details"), dict):
        hit = _int(raw["prompt_tokens_details"].get("cached_tokens"))
    miss = _int(raw.get("prompt_cache_miss_tokens"))
    if total is None and prompt is not None and completion is not None:
        total = prompt + completion
    return TokenUsage(prompt, completion, total, hit, miss)


def _content(choice: dict[str, Any]) -> str:
    message = choice.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return content if isinstance(content, str) else ""


def _check_finish(finish: str | None, usage: TokenUsage) -> None:
    if finish == "content_filter":
        raise AIContentFilteredError(usage=usage)
    if finish in ("insufficient_system_resource", "aborted"):
        raise AIProviderError("The AI provider could not finish the request.", usage=usage)
