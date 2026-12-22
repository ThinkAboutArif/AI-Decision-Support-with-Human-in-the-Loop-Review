"""Tests for configuration and secret loading (NFR-04, NFR-14)."""

from pathlib import Path

import pytest

from app import create_app
from app.config import ConfigError, load_settings, require_gemini_api_key


def test_nfr14_settings_load_expected_defaults() -> None:
    settings = load_settings(env={}, load_dotenv_file=False)

    assert settings.risk_medium_min == 40
    assert settings.risk_high_min == 70
    assert settings.session_timeout_minutes == 30
    assert settings.min_password_length == 8
    assert settings.min_reason_length == 10
    assert settings.ai_max_retries == 2
    assert settings.ai_timeout_seconds == 30
    assert settings.ai_temperature == 0.1
    assert settings.prompt_version == "v1"
    assert settings.gemini_api_key is None


def test_nfr04_env_vars_override_and_secrets_hidden_from_repr() -> None:
    fake_api_key = "not-a-real-key-12345"
    fake_secret = "not-a-real-secret-67890"
    settings = load_settings(
        env={
            "GEMINI_API_KEY": fake_api_key,
            "FLASK_SECRET_KEY": fake_secret,
            "GEMINI_MODEL": "gemini-3.5-flash-lite",
        },
        load_dotenv_file=False,
    )

    assert settings.gemini_api_key == fake_api_key
    assert settings.flask_secret_key == fake_secret
    assert settings.gemini_model == "gemini-3.5-flash-lite"
    assert fake_api_key not in repr(settings)
    assert fake_secret not in repr(settings)


def test_nfr04_missing_api_key_raises_clear_error_message() -> None:
    app = create_app({"TESTING": True, "GEMINI_API_KEY": None})

    with pytest.raises(ConfigError) as exc_info:
        require_gemini_api_key(app.config)

    message = str(exc_info.value)
    assert "GEMINI_API_KEY" in message
    assert ".env" in message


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
