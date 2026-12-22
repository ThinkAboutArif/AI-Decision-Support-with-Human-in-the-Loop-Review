"""Quick connectivity check for the Google Gemini API (TBD-02, NFR-04).

Reads GEMINI_API_KEY and GEMINI_MODEL from .env / environment variables,
sends one tiny prompt, and prints the model name and first 100 characters
of the response. Never prints the API key.
"""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

from app.config import ConfigError, load_settings, require_gemini_api_key  # noqa: E402


def main() -> int:
    """Run the Gemini connectivity check and return a process exit code."""
    try:
        settings = load_settings()
        api_key = require_gemini_api_key(settings.to_flask_config())
    except ConfigError as exc:
        print(f"Configuration error: {exc}")
        return 1

    model = settings.gemini_model
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=settings.ai_timeout_seconds * 1000),
    )

    try:
        response = client.models.generate_content(
            model=model,
            contents="Reply with exactly: GEMINI_OK",
            config=types.GenerateContentConfig(temperature=settings.ai_temperature),
        )
    except Exception as exc:  # noqa: BLE001
        safe_message = str(exc).replace(api_key, "[REDACTED]")
        print(f"Gemini request failed ({model}): {safe_message}")
        return 1

    reply = (response.text or "").strip().replace(api_key, "[REDACTED]")
    print(f"Model: {model}")
    print(f"Reply (first 100 chars): {reply[:100]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
