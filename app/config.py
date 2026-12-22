"""Application configuration and secrets loading (NFR-04, NFR-14)."""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from typing import Any, Mapping, Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SETTINGS_PATH = BASE_DIR / "config" / "settings.json"
DEFAULT_ENV_PATH = BASE_DIR / ".env"

REQUIRED_SETTING_KEYS = (
    "risk_thresholds",
    "session_timeout_minutes",
    "min_password_length",
    "min_reason_length",
    "ai",
    "database_path",
)


class ConfigError(RuntimeError):
    """Raised when application settings or required secrets are missing or invalid."""


@dataclass(frozen=True)
class AppSettings:
    """Loaded configuration values for the Flask application."""

    risk_medium_min: int
    risk_high_min: int
    session_timeout_minutes: int
    min_password_length: int
    min_reason_length: int
    ai_default_provider: str
    ai_backup_provider: Optional[str]
    ai_max_retries: int
    ai_timeout_seconds: int
    ai_backoff_seconds: float
    ai_temperature: float
    ai_reasoning_effort: str
    ai_max_completion_tokens: int
    prompt_version: str
    database_path: str
    groq_model: str
    gemini_model: str
    groq_api_key: Optional[str] = field(default=None, repr=False)
    gemini_api_key: Optional[str] = field(default=None, repr=False)
    ai_encryption_key: Optional[str] = field(default=None, repr=False)
    flask_secret_key: str = field(default="dev-only-change-me", repr=False)

    def to_flask_config(self) -> dict[str, Any]:
        """Return a Flask-compatible configuration dictionary."""
        return {
            "SECRET_KEY": self.flask_secret_key,
            "DATABASE_PATH": self.database_path,
            "RISK_MEDIUM_MIN": self.risk_medium_min,
            "RISK_HIGH_MIN": self.risk_high_min,
            "SESSION_TIMEOUT_MINUTES": self.session_timeout_minutes,
            "MIN_PASSWORD_LENGTH": self.min_password_length,
            "MIN_REASON_LENGTH": self.min_reason_length,
            "AI_DEFAULT_PROVIDER": self.ai_default_provider,
            "AI_BACKUP_PROVIDER": self.ai_backup_provider,
            "AI_MAX_RETRIES": self.ai_max_retries,
            "AI_TIMEOUT_SECONDS": self.ai_timeout_seconds,
            "AI_BACKOFF_SECONDS": self.ai_backoff_seconds,
            "AI_TEMPERATURE": self.ai_temperature,
            "AI_REASONING_EFFORT": self.ai_reasoning_effort,
            "AI_MAX_COMPLETION_TOKENS": self.ai_max_completion_tokens,
            "PROMPT_VERSION": self.prompt_version,
            "GROQ_MODEL": self.groq_model,
            "GROQ_API_KEY": self.groq_api_key,
            "GEMINI_MODEL": self.gemini_model,
            "GEMINI_API_KEY": self.gemini_api_key,
            "AI_ENCRYPTION_KEY": self.ai_encryption_key,
        }


def _read_settings_json(settings_path: Path) -> dict[str, Any]:
    if not settings_path.exists():
        raise ConfigError(f"Configuration file not found: {settings_path.name}")
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"Configuration file {settings_path.name} is not valid JSON."
        ) from exc

    if not isinstance(data, dict):
        raise ConfigError(f"Configuration file {settings_path.name} must contain a JSON object.")

    missing = [key for key in REQUIRED_SETTING_KEYS if key not in data]
    if missing:
        raise ConfigError(
            f"Configuration file {settings_path.name} is missing keys: {', '.join(missing)}"
        )
    return data


def load_settings(
    settings_path: Optional[Path] = None,
    env: Optional[Mapping[str, str]] = None,
    load_dotenv_file: bool = True,
) -> AppSettings:
    """Load non-secret settings from JSON and secrets from environment variables."""
    if load_dotenv_file and env is None and DEFAULT_ENV_PATH.exists():
        load_dotenv(dotenv_path=DEFAULT_ENV_PATH, override=False)

    source_env: Mapping[str, str] = os.environ if env is None else env
    raw = _read_settings_json(Path(settings_path) if settings_path else DEFAULT_SETTINGS_PATH)

    thresholds = raw["risk_thresholds"]
    ai_cfg = raw["ai"]
    try:
        risk_medium_min = int(thresholds["medium_min"])
        risk_high_min = int(thresholds["high_min"])
        session_timeout_minutes = int(raw["session_timeout_minutes"])
        min_password_length = int(raw["min_password_length"])
        min_reason_length = int(raw["min_reason_length"])
        ai_max_retries = int(ai_cfg["max_retries"])
        ai_timeout_seconds = int(ai_cfg["timeout_seconds"])
        ai_backoff_seconds = float(ai_cfg.get("backoff_seconds", 1.0))
        ai_temperature = float(ai_cfg["temperature"])
        ai_reasoning_effort = str(ai_cfg.get("reasoning_effort", "low"))
        ai_max_completion_tokens = int(ai_cfg.get("max_completion_tokens", 1024))
        prompt_version = str(ai_cfg["prompt_version"])
        database_path = str(raw["database_path"])
        json_default_provider = str(ai_cfg.get("default_provider", "groq")).strip().lower()
        json_backup_raw = ai_cfg.get("backup_provider")
        json_backup_provider = (
            str(json_backup_raw).strip().lower() if json_backup_raw else None
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError("One or more settings values are missing or have an invalid type.") from exc

    if not (0 <= risk_medium_min < risk_high_min <= 100):
        raise ConfigError("Risk thresholds must satisfy 0 <= medium_min < high_min <= 100.")

    default_provider = (
        source_env.get("DEFAULT_AI_PROVIDER", "").strip().lower() or json_default_provider
    )
    if "BACKUP_AI_PROVIDER" in source_env:
        backup_provider = source_env.get("BACKUP_AI_PROVIDER", "").strip().lower() or None
    else:
        backup_provider = json_backup_provider

    groq_api_key = source_env.get("GROQ_API_KEY", "").strip() or None
    groq_model = source_env.get("GROQ_MODEL", "").strip() or "openai/gpt-oss-20b"
    gemini_api_key = source_env.get("GEMINI_API_KEY", "").strip() or None
    gemini_model = source_env.get("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
    ai_encryption_key = source_env.get("AI_ENCRYPTION_KEY", "").strip() or None
    secret_key = source_env.get("FLASK_SECRET_KEY", "").strip() or "dev-only-change-me"

    return AppSettings(
        risk_medium_min=risk_medium_min,
        risk_high_min=risk_high_min,
        session_timeout_minutes=session_timeout_minutes,
        min_password_length=min_password_length,
        min_reason_length=min_reason_length,
        ai_default_provider=default_provider,
        ai_backup_provider=backup_provider,
        ai_max_retries=ai_max_retries,
        ai_timeout_seconds=ai_timeout_seconds,
        ai_backoff_seconds=ai_backoff_seconds,
        ai_temperature=ai_temperature,
        ai_reasoning_effort=ai_reasoning_effort,
        ai_max_completion_tokens=ai_max_completion_tokens,
        prompt_version=prompt_version,
        database_path=database_path,
        groq_model=groq_model,
        gemini_model=gemini_model,
        groq_api_key=groq_api_key,
        gemini_api_key=gemini_api_key,
        ai_encryption_key=ai_encryption_key,
        flask_secret_key=secret_key,
    )


def require_provider_api_key(config: Mapping[str, Any], provider_name: str) -> str:
    """Return the configured API key for a provider or raise a user-safe ConfigError."""
    normalized = provider_name.strip().lower()
    env_key = f"{normalized.upper()}_API_KEY"
    api_key = (config.get(env_key) or "").strip()
    if not api_key:
        raise ConfigError(
            f"{env_key} is missing. Copy .env.example to .env and set {env_key} "
            f"(or configure it in Administrator AI Provider Settings)."
        )
    return api_key


def require_gemini_api_key(config: Mapping[str, Any]) -> str:
    """Backward-compatible helper returning GEMINI_API_KEY or raising ConfigError."""
    return require_provider_api_key(config, "gemini")
