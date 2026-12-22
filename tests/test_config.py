"""Tests for configuration and secret loading (NFR-04, NFR-14)."""

from pathlib import Path

import pytest

from app import create_app
from app.config import (
    ConfigError,
    load_settings,
    require_gemini_api_key,
    require_provider_api_key,
)


def test_nfr14_settings_load_expected_defaults() -> None:
    settings = load_settings(env={}, load_dotenv_file=False)

    assert settings.risk_medium_min == 40
    assert settings.risk_high_min == 70
    assert settings.session_timeout_minutes == 30
    assert settings.min_password_length == 8
    assert settings.min_reason_length == 10
    assert settings.ai_default_provider == "groq"
    assert settings.ai_backup_provider == "gemini"
    assert settings.ai_max_retries == 2
    assert settings.ai_timeout_seconds == 30
    assert settings.ai_backoff_seconds == 1.0
    assert settings.ai_temperature == 0.1
    assert settings.ai_reasoning_effort == "low"
    assert settings.ai_max_completion_tokens == 1024
    assert settings.prompt_version == "v1"
    assert settings.groq_model == "openai/gpt-oss-20b"
    assert settings.groq_api_key is None
    assert settings.gemini_api_key is None
    assert settings.ai_encryption_key is None


def test_nfr04_env_vars_override_and_secrets_hidden_from_repr() -> None:
    fake_groq_key = "gsk_fake-test-key-11111"
    fake_gemini_key = "not-a-real-key-12345"
    fake_enc_key = "fake-encryption-key-99999"
    fake_secret = "not-a-real-secret-67890"
    settings = load_settings(
        env={
            "DEFAULT_AI_PROVIDER": "groq",
            "BACKUP_AI_PROVIDER": "gemini",
            "GROQ_API_KEY": fake_groq_key,
            "GROQ_MODEL": "openai/gpt-oss-20b",
            "GEMINI_API_KEY": fake_gemini_key,
            "GEMINI_MODEL": "gemini-3.5-flash-lite",
            "AI_ENCRYPTION_KEY": fake_enc_key,
            "FLASK_SECRET_KEY": fake_secret,
        },
        load_dotenv_file=False,
    )

    assert settings.groq_api_key == fake_groq_key
    assert settings.groq_model == "openai/gpt-oss-20b"
    assert settings.gemini_api_key == fake_gemini_key
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert settings.ai_encryption_key == fake_enc_key
    assert settings.flask_secret_key == fake_secret

    text = repr(settings)
    assert fake_groq_key not in text
    assert fake_gemini_key not in text
    assert fake_enc_key not in text
    assert fake_secret not in text


def test_nfr04_backup_provider_can_be_disabled_via_empty_env() -> None:
    settings = load_settings(env={"BACKUP_AI_PROVIDER": ""}, load_dotenv_file=False)
    assert settings.ai_backup_provider is None


def test_nfr04_missing_api_key_raises_clear_error_message() -> None:
    app = create_app({"TESTING": True, "GEMINI_API_KEY": None, "GROQ_API_KEY": None})

    with pytest.raises(ConfigError) as gemini_exc:
        require_gemini_api_key(app.config)
    assert "GEMINI_API_KEY" in str(gemini_exc.value)
    assert ".env" in str(gemini_exc.value)

    with pytest.raises(ConfigError) as groq_exc:
        require_provider_api_key(app.config, "groq")
    assert "GROQ_API_KEY" in str(groq_exc.value)
    assert ".env" in str(groq_exc.value)


def test_nfr14_missing_settings_file_raises_config_error(tmp_path: Path) -> None:
    missing_file = tmp_path / "does_not_exist.json"

    with pytest.raises(ConfigError) as exc_info:
        load_settings(settings_path=missing_file, env={}, load_dotenv_file=False)

    assert "does_not_exist.json" in str(exc_info.value)


def test_nfr14_invalid_json_settings_file_raises_config_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{not valid json", encoding="utf-8")

    with pytest.raises(ConfigError) as exc_info:
        load_settings(settings_path=bad_file, env={}, load_dotenv_file=False)

    assert "not valid JSON" in str(exc_info.value)


def test_nfr14_invalid_thresholds_raise_config_error(tmp_path: Path) -> None:
    bad_file = tmp_path / "thresholds.json"
    bad_file.write_text(
        '{"risk_thresholds":{"medium_min":70,"high_min":40},'
        '"session_timeout_minutes":30,"min_password_length":8,'
        '"min_reason_length":10,'
        '"ai":{"max_retries":2,"timeout_seconds":30,"temperature":0.1,"prompt_version":"v1"},'
        '"database_path":"leave_hitl.db"}',
        encoding="utf-8",
    )

    with pytest.raises(ConfigError) as exc_info:
        load_settings(settings_path=bad_file, env={}, load_dotenv_file=False)

    assert "Risk thresholds" in str(exc_info.value)
