"""Database-backed AI provider configuration, credential masking, and testing."""

import json
import sqlite3
from typing import Any, Callable, Mapping, Optional

from app.ai.crypto import SecretCipher, mask_last4
from app.ai.errors import ErrorCategory, ProviderError, redact_secret
from app.ai.registry import SUPPORTED_PROVIDERS, create_provider
from app.audit.service import (
    AI_CONNECTION_TESTED,
    AI_CREDENTIAL_UPDATED,
    AI_PROVIDER_CONFIG_CHANGED,
    AuditService,
    utc_now_iso,
)
from app.config import ConfigError

ALLOWED_PROVIDER_ROLES = ("primary", "backup", "disabled")

_ERROR_TO_STATUS = {
    ErrorCategory.RATE_LIMIT: "rate_limited",
    ErrorCategory.DAILY_QUOTA: "quota_exhausted",
    ErrorCategory.AUTH: "auth_error",
    ErrorCategory.INVALID_MODEL: "invalid_model",
}


def ensure_default_providers(conn: sqlite3.Connection, config: Mapping[str, Any]) -> None:
    """Seed default rows in ai_provider_configs for all registered providers."""
    default_primary = str(config.get("AI_DEFAULT_PROVIDER") or "groq").strip().lower()
    default_backup = (config.get("AI_BACKUP_PROVIDER") or "").strip().lower() or None
    now = utc_now_iso()

    for name, meta in SUPPORTED_PROVIDERS.items():
        if name == default_primary:
            role = "primary"
        elif default_backup and name == default_backup:
            role = "backup"
        else:
            role = "disabled"

        model_name = str(config.get(meta["env_model_name"]) or meta["default_model"]).strip()
        conn.execute(
            """
            INSERT OR IGNORE INTO ai_provider_configs
                (provider_name, display_name, model_name, role, is_enabled, last_status, updated_at)
            VALUES (?, ?, ?, ?, 1, 'unknown', ?)
            """,
            (name, meta["display_name"], model_name, role, now),
        )


def _format_masked_key(has_db_key: bool, key_last4: Optional[str], has_env_key: bool) -> tuple[str, str]:
    if has_db_key:
        label = f"Configured (••••{key_last4})" if key_last4 else "Configured (masked)"
        return "database", label
    if has_env_key:
        return "environment", "Configured via .env"
    return "none", "Not configured"


def _parse_rate_limits(raw_json: Optional[str]) -> dict[str, str]:
    if not raw_json:
        return {}
    try:
        parsed = json.loads(raw_json)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def list_providers(conn: sqlite3.Connection, config: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return safe, browser-ready provider configuration views (no secrets)."""
    ensure_default_providers(conn, config)
    rows = conn.execute(
        """
        SELECT provider_name, display_name, model_name,
               (encrypted_api_key IS NOT NULL AND encrypted_api_key != '') AS has_db_key,
               key_last4, role, is_enabled, last_status, last_error_category,
               last_error_message, last_error_at, last_rate_limits_json,
               last_checked_at, updated_at
        FROM ai_provider_configs
        ORDER BY CASE role WHEN 'primary' THEN 1 WHEN 'backup' THEN 2 ELSE 3 END, provider_name
        """
    ).fetchall()

    items: list[dict[str, Any]] = []
    for row in rows:
        name = row["provider_name"]
        meta = SUPPORTED_PROVIDERS.get(name, {})
        env_key_name = meta.get("env_key_name", "")
        has_env_key = bool((config.get(env_key_name) or "").strip()) if env_key_name else False
        has_db_key = bool(row["has_db_key"])
        key_source, masked_key = _format_masked_key(has_db_key, row["key_last4"], has_env_key)

        items.append(
            {
                "provider_name": name,
                "display_name": row["display_name"],
                "model_name": row["model_name"],
                "suggested_models": meta.get("suggested_models", [row["model_name"]]),
                "supports_strict_json_schema": bool(meta.get("supports_strict_json_schema", False)),
                "role": row["role"],
                "is_enabled": bool(row["is_enabled"]),
                "has_db_key": has_db_key,
                "has_env_key": has_env_key,
                "key_source": key_source,
                "masked_key": masked_key,
                "env_key_name": env_key_name,
                "last_status": row["last_status"],
                "last_error_category": row["last_error_category"],
                "last_error_message": row["last_error_message"],
                "last_error_at": row["last_error_at"],
                "last_rate_limits": _parse_rate_limits(row["last_rate_limits_json"]),
                "last_checked_at": row["last_checked_at"],
                "updated_at": row["updated_at"],
            }
        )
    return items


def resolve_api_key(
    conn: sqlite3.Connection,
    config: Mapping[str, Any],
    provider_name: str,
) -> Optional[str]:
    """Return decrypted DB key if stored, otherwise fall back to .env key."""
    normalized = provider_name.strip().lower()
    row = conn.execute(
        "SELECT encrypted_api_key FROM ai_provider_configs WHERE provider_name = ?",
        (normalized,),
    ).fetchone()

    if row is not None and row["encrypted_api_key"]:
        cipher = SecretCipher(config.get("AI_ENCRYPTION_KEY"))
        return cipher.decrypt(row["encrypted_api_key"])

    meta = SUPPORTED_PROVIDERS.get(normalized)
    if meta:
        env_key = (config.get(meta["env_key_name"]) or "").strip()
        if env_key:
            return env_key
    return None


def save_provider_settings(
    conn: sqlite3.Connection,
    config: Mapping[str, Any],
    actor_id: int,
    provider_name: str,
    role: str,
    model_name: str,
    new_api_key: Optional[str] = None,
) -> None:
    """Update provider role, model, and optionally replace encrypted API key."""
    normalized = provider_name.strip().lower()
    if normalized not in SUPPORTED_PROVIDERS:
        raise ValueError(f"Unsupported AI provider: {provider_name}")
    if role not in ALLOWED_PROVIDER_ROLES:
        raise ValueError(f"Role must be one of: {', '.join(ALLOWED_PROVIDER_ROLES)}.")

    clean_model = model_name.strip()
    if not clean_model:
        raise ValueError("Model name cannot be empty.")

    ensure_default_providers(conn, config)
    now = utc_now_iso()

    # Enforce at most one primary and one backup provider.
    if role in ("primary", "backup"):
        conn.execute(
            """
            UPDATE ai_provider_configs
            SET role = 'disabled', updated_at = ?, updated_by = ?
            WHERE role = ? AND provider_name != ?
            """,
            (now, actor_id, role, normalized),
        )

    cleaned_key = (new_api_key or "").strip()
    if cleaned_key:
        cipher = SecretCipher(config.get("AI_ENCRYPTION_KEY"))
        encrypted = cipher.encrypt(cleaned_key)
        last4 = mask_last4(cleaned_key)
        conn.execute(
            """
            UPDATE ai_provider_configs
            SET model_name = ?, role = ?, is_enabled = ?,
                encrypted_api_key = ?, key_last4 = ?,
                updated_at = ?, updated_by = ?
            WHERE provider_name = ?
            """,
            (
                clean_model,
                role,
                0 if role == "disabled" else 1,
                encrypted,
                last4,
                now,
                actor_id,
                normalized,
            ),
        )
        AuditService.log(
            conn,
            actor_id=actor_id,
            action_type=AI_CREDENTIAL_UPDATED,
            details={"provider": normalized, "action": "key_replaced", "key_last4": last4},
        )
    else:
        conn.execute(
            """
            UPDATE ai_provider_configs
            SET model_name = ?, role = ?, is_enabled = ?,
                updated_at = ?, updated_by = ?
            WHERE provider_name = ?
            """,
            (clean_model, role, 0 if role == "disabled" else 1, now, actor_id, normalized),
        )

    AuditService.log(
        conn,
        actor_id=actor_id,
        action_type=AI_PROVIDER_CONFIG_CHANGED,
        details={"provider": normalized, "model": clean_model, "role": role},
    )


def test_provider_connection(
    conn: sqlite3.Connection,
    config: Mapping[str, Any],
    actor_id: int,
    provider_name: str,
    provider_factory: Optional[Callable[..., Any]] = None,
) -> dict[str, Any]:
    """Run a connectivity probe against the provider and persist safe status metadata."""
    normalized = provider_name.strip().lower()
    if normalized not in SUPPORTED_PROVIDERS:
        raise ValueError(f"Unsupported AI provider: {provider_name}")

    ensure_default_providers(conn, config)
    row = conn.execute(
        "SELECT model_name FROM ai_provider_configs WHERE provider_name = ?",
        (normalized,),
    ).fetchone()
    model_name = row["model_name"] if row else SUPPORTED_PROVIDERS[normalized]["default_model"]
    now = utc_now_iso()

    try:
        api_key = resolve_api_key(conn, config, normalized)
    except ConfigError as exc:
        conn.execute(
            """
            UPDATE ai_provider_configs
            SET last_status = 'auth_error', last_error_category = 'config_error',
                last_error_message = ?, last_error_at = ?, last_checked_at = ?
            WHERE provider_name = ?
            """,
            (str(exc)[:240], now, now, normalized),
        )
        AuditService.log(
            conn,
            actor_id=actor_id,
            action_type=AI_CONNECTION_TESTED,
            details={"provider": normalized, "model": model_name, "result": "config_error"},
        )
        return {"ok": False, "status": "auth_error", "message": str(exc)}

    if not api_key:
        message = f"No API key configured for {SUPPORTED_PROVIDERS[normalized]['display_name']}."
        conn.execute(
            """
            UPDATE ai_provider_configs
            SET last_status = 'auth_error', last_error_category = 'missing_key',
                last_error_message = ?, last_error_at = ?, last_checked_at = ?
            WHERE provider_name = ?
            """,
            (message, now, now, normalized),
        )
        AuditService.log(
            conn,
            actor_id=actor_id,
            action_type=AI_CONNECTION_TESTED,
            details={"provider": normalized, "model": model_name, "result": "missing_key"},
        )
        return {"ok": False, "status": "auth_error", "message": message}

    factory = provider_factory or create_provider
    provider = factory(normalized, api_key=api_key, model_name=model_name)
    timeout_seconds = int(config.get("AI_TIMEOUT_SECONDS", 30))

    try:
        response = provider.test_connection(timeout_seconds=timeout_seconds)
    except ProviderError as exc:
        status = _ERROR_TO_STATUS.get(exc.category, "unavailable")
        safe_msg = redact_secret(exc.message, api_key)[:240]
        conn.execute(
            """
            UPDATE ai_provider_configs
            SET last_status = ?, last_error_category = ?, last_error_message = ?,
                last_error_at = ?, last_checked_at = ?
            WHERE provider_name = ?
            """,
            (status, exc.category.value, safe_msg, now, now, normalized),
        )
        AuditService.log(
            conn,
            actor_id=actor_id,
            action_type=AI_CONNECTION_TESTED,
            details={
                "provider": normalized,
                "model": model_name,
                "result": "failed",
                "category": exc.category.value,
            },
        )
        return {"ok": False, "status": status, "message": safe_msg, "category": exc.category.value}

    rate_limits_json = json.dumps(response.rate_limits, sort_keys=True) if response.rate_limits else None
    conn.execute(
        """
        UPDATE ai_provider_configs
        SET last_status = 'ok', last_error_category = NULL, last_error_message = NULL,
            last_error_at = NULL, last_rate_limits_json = COALESCE(?, last_rate_limits_json),
            last_checked_at = ?
        WHERE provider_name = ?
        """,
        (rate_limits_json, now, normalized),
    )
    AuditService.log(
        conn,
        actor_id=actor_id,
        action_type=AI_CONNECTION_TESTED,
        details={
            "provider": normalized,
            "model": response.model_name,
            "result": "ok",
            "latency_ms": response.latency_ms,
        },
    )
    return {
        "ok": True,
        "status": "ok",
        "latency_ms": response.latency_ms,
        "model_name": response.model_name,
        "rate_limits": response.rate_limits,
    }
