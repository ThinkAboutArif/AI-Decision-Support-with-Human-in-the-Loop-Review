"""CLI connectivity check for configured AI providers (Groq, Gemini).

Usage:
    python scripts/check_provider.py [groq|gemini]

Never prints API keys.
"""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai import ProviderError, SUPPORTED_PROVIDERS, create_provider  # noqa: E402
from app.config import ConfigError, load_settings, require_provider_api_key  # noqa: E402


def main() -> int:
    """Run a minimal connectivity test against the selected provider."""
    try:
        settings = load_settings()
        flask_cfg = settings.to_flask_config()
    except ConfigError as exc:
        print(f"Configuration error: {exc}")
        return 1

    provider_name = (
        sys.argv[1].strip().lower() if len(sys.argv) > 1 else settings.ai_default_provider
    )
    if provider_name not in SUPPORTED_PROVIDERS:
        print(
            f"Unsupported provider '{provider_name}'. "
            f"Choose one of: {', '.join(sorted(SUPPORTED_PROVIDERS))}."
        )
        return 1

    try:
        api_key = require_provider_api_key(flask_cfg, provider_name)
    except ConfigError as exc:
        print(f"Configuration error: {exc}")
        return 1

    model_key = SUPPORTED_PROVIDERS[provider_name]["env_model_name"]
    model_name = flask_cfg.get(model_key) or SUPPORTED_PROVIDERS[provider_name]["default_model"]

    provider = create_provider(provider_name, api_key=api_key, model_name=model_name)
    try:
        response = provider.test_connection(timeout_seconds=settings.ai_timeout_seconds)
    except ProviderError as exc:
        print(f"Connection failed [{exc.provider_name}/{exc.category.value}]: {exc.message}")
        return 1

    print(f"Provider: {response.provider_name}")
    print(f"Model: {response.model_name}")
    print(f"Latency: {response.latency_ms} ms")
    if response.rate_limits:
        print(f"Rate limits: {response.rate_limits}")
    print(f"Reply (first 100 chars): {response.raw_text[:100]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
