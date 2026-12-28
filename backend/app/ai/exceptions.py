"""Normalised AI errors. Messages are fixed, safe strings: provider response bodies, request prompts and
credentials are never copied into an exception, an API response or a log line."""

from app.ai.types import TokenUsage
from app.core.exceptions import AppError


class AIError(AppError):
    status_code = 502
    code = "ai_error"
    retryable = False
    default_message = "The AI request failed."

    def __init__(
        self,
        message: str | None = None,
        *,
        usage: TokenUsage | None = None,
        details: object | None = None,
    ) -> None:
        super().__init__(message or self.default_message, details)
        self.usage = usage


# ---- not available / blocked before any request is made (nothing is sent to the provider) ------------
class AIBlockedError(AIError):
    """The request was refused locally. No provider call was made and nothing was billed."""

    status_code = 429


class AIDisabledError(AIBlockedError):
    status_code = 503
    code = "ai_disabled"
    default_message = "AI features are turned off. Set AI_ENABLED=true in the backend environment to enable them."


class AINotConfiguredError(AIBlockedError):
    status_code = 503
    code = "ai_not_configured"
    default_message = (
        "No API key is configured for the AI provider. An administrator must set it in the backend environment."
    )


class AIProviderUnsupportedError(AIBlockedError):
    status_code = 503
    code = "ai_provider_unsupported"
    default_message = "The configured AI provider is not implemented in this version of NexaBI."


class AIBudgetExceededError(AIBlockedError):
    code = "ai_budget_exceeded"
    default_message = "The monthly AI budget would be exceeded, so the request was not sent."


class AIDailyLimitError(AIBlockedError):
    code = "ai_daily_limit_reached"
    default_message = "The daily AI request limit has been reached."


class AIRequestTooLargeError(AIBlockedError):
    status_code = 413
    code = "ai_request_too_large"
    default_message = "The request is larger than the configured AI request token limit."


class AIPricingUnavailableError(AIBlockedError):
    status_code = 503
    code = "ai_pricing_unavailable"
    default_message = "There is no price on record for the configured model, so its cost cannot be limited."


# ---- provider call failures ---------------------------------------------------------------------------
class AIAuthenticationError(AIError):
    code = "ai_auth_failed"
    default_message = "The AI provider rejected the API key."


class AIInsufficientBalanceError(AIError):
    status_code = 402
    code = "ai_insufficient_balance"
    default_message = "The AI provider account has insufficient balance."


class AIInvalidRequestError(AIError):
    code = "ai_invalid_request"
    default_message = "The AI provider rejected the request as invalid."


class AIRateLimitError(AIError):
    status_code = 429
    code = "ai_rate_limited"
    retryable = True
    default_message = "The AI provider is rate limiting requests. Try again shortly."


class AIProviderError(AIError):
    code = "ai_provider_error"
    retryable = True
    default_message = "The AI provider reported an error."


class AITimeoutError(AIError):
    status_code = 504
    code = "ai_timeout"
    retryable = True
    default_message = "The AI provider did not answer in time."


class AINetworkError(AIError):
    code = "ai_network_error"
    retryable = True
    default_message = "The AI provider could not be reached."


class AIContentFilteredError(AIError):
    code = "ai_content_filtered"
    default_message = "The AI provider filtered the response."


# ---- the provider answered, but the answer is unusable ------------------------------------------------
class AIEmptyResponseError(AIError):
    code = "ai_empty_response"
    retryable = True
    default_message = "The AI provider returned an empty response."


class AITruncatedResponseError(AIError):
    code = "ai_truncated_response"
    default_message = "The AI response was cut off by the output token limit."


class AIResponseTooLargeError(AIError):
    code = "ai_response_too_large"
    default_message = "The AI response was larger than the allowed size and was discarded."


class AIInvalidJSONError(AIError):
    code = "ai_invalid_json"
    retryable = True
    default_message = "The AI response was not valid JSON."


class AIValidationError(AIError):
    code = "ai_response_invalid"
    retryable = True
    default_message = "The AI response did not match the expected structure."


def public_message(code: str | None) -> str | None:
    """The fixed, safe sentence for an error code (usage rows store only the code)."""
    if code is None:
        return None

    def walk(cls: type[AIError]) -> list[type[AIError]]:
        return [cls, *(c for sub in cls.__subclasses__() for c in walk(sub))]

    for cls in walk(AIError):
        if cls.code == code:
            return cls.default_message
    return "The AI request failed."
