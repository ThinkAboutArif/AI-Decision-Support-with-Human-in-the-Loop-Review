"""Registry of supported AI providers and factory helper."""

from typing import Any, Optional

from app.ai.base import LLMProvider
from app.ai.gemini_provider import GeminiProvider
from app.ai.groq_provider import GroqProvider

SUPPORTED_PROVIDERS: dict[str, dict[str, Any]] = {
    "groq": {
        "display_name": "Groq",
        "default_model": "openai/gpt-oss-20b",
        "suggested_models": [
            "openai/gpt-oss-20b",
            "openai/gpt-oss-120b",
            "llama-3.3-70b-versatile",
        ],
        "supports_strict_json_schema": True,
        "env_key_name": "GROQ_API_KEY",
        "env_model_name": "GROQ_MODEL",
    },
    "gemini": {
        "display_name": "Google Gemini",
        "default_model": "gemini-3.5-flash-lite",
        "suggested_models": [
            "gemini-3.5-flash-lite",
        ],
        "supports_strict_json_schema": False,
        "env_key_name": "GEMINI_API_KEY",
        "env_model_name": "GEMINI_MODEL",
    },
}


def create_provider(
    provider_name: str,
    api_key: str,
    model_name: Optional[str] = None,
    client: Optional[Any] = None,
) -> LLMProvider:
    """Instantiate the requested LLMProvider implementation."""
    normalized = provider_name.strip().lower()
    if normalized not in SUPPORTED_PROVIDERS:
        supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
        raise ValueError(f"Unsupported AI provider '{provider_name}'. Supported: {supported}.")

    chosen_model = (model_name or SUPPORTED_PROVIDERS[normalized]["default_model"]).strip()
    if normalized == "groq":
        return GroqProvider(api_key=api_key, model_name=chosen_model, client=client)
    return GeminiProvider(api_key=api_key, model_name=chosen_model, client=client)
