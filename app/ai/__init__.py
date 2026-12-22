"""Provider-independent AI recommendation package."""

from app.ai.base import AIRequest, AIResponse, LLMProvider
from app.ai.errors import ErrorCategory, ProviderError, redact_secret
from app.ai.fake_provider import FakeProvider
from app.ai.prompt import build_prompt, load_prompt_template
from app.ai.registry import SUPPORTED_PROVIDERS, create_provider
from app.ai.schema import (
    RECOMMENDATION_JSON_SCHEMA,
    RECOMMENDATION_SCHEMA_NAME,
    validate_recommendation,
)

__all__ = [
    "AIRequest",
    "AIResponse",
    "ErrorCategory",
    "FakeProvider",
    "LLMProvider",
    "ProviderError",
    "RECOMMENDATION_JSON_SCHEMA",
    "RECOMMENDATION_SCHEMA_NAME",
    "SUPPORTED_PROVIDERS",
    "build_prompt",
    "create_provider",
    "load_prompt_template",
    "redact_secret",
    "validate_recommendation",
]
