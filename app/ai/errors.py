"""Normalized error categories and secret redaction for AI providers."""

from enum import Enum
from typing import Optional


class ErrorCategory(str, Enum):
    """Distinct failure categories used for retry, failover, and admin reporting."""

    RATE_LIMIT = "rate_limit"
    DAILY_QUOTA = "daily_quota"
    AUTH = "auth"
    INVALID_MODEL = "invalid_model"
    NETWORK = "network"
    OUTAGE = "outage"
    TIMEOUT = "timeout"
    INVALID_RESPONSE = "invalid_response"


RETRYABLE_CATEGORIES = frozenset(
    {
        ErrorCategory.RATE_LIMIT,
        ErrorCategory.NETWORK,
        ErrorCategory.OUTAGE,
        ErrorCategory.TIMEOUT,
    }
)

FAILOVER_CATEGORIES = frozenset(
    {
        ErrorCategory.RATE_LIMIT,
        ErrorCategory.DAILY_QUOTA,
        ErrorCategory.NETWORK,
        ErrorCategory.OUTAGE,
        ErrorCategory.TIMEOUT,
    }
)


def redact_secret(text: str, secret: Optional[str]) -> str:
    """Replace any occurrence of the given secret value with [REDACTED]."""
    if not text or not secret:
        return text
    return text.replace(secret, "[REDACTED]")


class ProviderError(RuntimeError):
    """Provider-independent exception carrying error category and safe details."""

    def __init__(
        self,
        category: ErrorCategory,
        provider_name: str,
        message: str,
        retry_after: Optional[float] = None,
        status_code: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.provider_name = provider_name
        self.message = message
        self.retry_after = retry_after
        self.status_code = status_code

    @property
    def is_retryable(self) -> bool:
        """True if bounded retry against the same provider makes sense."""
        return self.category in RETRYABLE_CATEGORIES

    @property
    def allows_failover(self) -> bool:
        """True if trying a configured backup provider is appropriate."""
        return self.category in FAILOVER_CATEGORIES
