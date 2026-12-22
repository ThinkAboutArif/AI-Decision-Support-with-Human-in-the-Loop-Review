"""Tests for DB/audit core, minimal auth/RBAC/CSRF, and Admin AI Provider Settings."""

from pathlib import Path
import re
import sqlite3
import time

import pytest

from app import create_app
from app.ai import AIResponse, ErrorCategory, FakeProvider, ProviderError
from app.ai.crypto import generate_encryption_key
from app.ai.settings_service import resolve_api_key
from app.audit.service import (
    AI_CONNECTION_TESTED,
    AI_CREDENTIAL_UPDATED,
    AI_PROVIDER_CONFIG_CHANGED,
    AuditService,
    LOGIN_FAILURE,
)
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER, create_user
from app.db import init_db, transaction


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, "CSRF token input not found in form HTML"
    return match.group(1)


def _login(client, username: str, password: str):
    page = client.get("/login")
    token = _extract_csrf(page.get_data(as_text=True))
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )


@pytest.fixture()
def app_ctx(tmp_path: Path):
    db_file = str(tmp_path / "test_hitl.db")
    enc_key = generate_encryption_key()
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-flask-secret-only",
            "DATABASE_PATH": db_file,
            "AI_ENCRYPTION_KEY": enc_key,
            "GROQ_API_KEY": None,
            "GEMINI_API_KEY": None,
            "SESSION_TIMEOUT_MINUTES": 30,
        }
    )
    with app.app_context():
        init_db(db_file)
        with transaction() as conn:
            create_user(conn, "admin", "AdminPass123!", ROLE_ADMIN)
            create_user(conn, "reviewer", "ReviewPass123!", ROLE_REVIEWER)
        yield app, db_file, enc_key


def test_nfr10_fr41_db_transaction_rollback_and_append_only_audit(app_ctx) -> None:
    app, db_file, _ = app_ctx
    conn = sqlite3.connect(db_file)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        with pytest.raises(RuntimeError, match="boom"):
            with transaction(conn):
                AuditService.log(conn, None, "test_event", details="should rollback")
                raise RuntimeError("boom")
        count = conn.execute("SELECT COUNT(*) FROM audit_entries WHERE action_type = 'test_event'").fetchone()[0]
        assert count == 0

        entry_id = AuditService.log(conn, None, "immutable_event", details="keep me")
        conn.commit()
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("UPDATE audit_entries SET details = 'tampered' WHERE entry_id = ?", (entry_id,))
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            conn.execute("DELETE FROM audit_entries WHERE entry_id = ?", (entry_id,))
    finally:
        conn.close()


def test_ac01_ac02_ac03_auth_rbac_and_salted_hashes(app_ctx) -> None:
    app, db_file, _ = app_ctx
    client = app.test_client()

    # AC-01: unauthenticated redirected to login
    resp = client.get("/admin/ai-settings", follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    # AC-03: same password produces different salted hashes
    with app.app_context():
        with transaction() as conn:
            create_user(conn, "r1", "SamePass123!", ROLE_REVIEWER)
            create_user(conn, "r2", "SamePass123!", ROLE_REVIEWER)
            hashes = conn.execute(
                "SELECT password_hash FROM users WHERE username IN ('r1', 'r2')"
            ).fetchall()
            assert hashes[0][0] != hashes[1][0]
            assert "SamePass123!" not in hashes[0][0]

    # AC-02: Reviewer denied access to Admin AI settings
    login_resp = _login(client, "reviewer", "ReviewPass123!")
    assert login_resp.status_code == 302
    forbidden = client.get("/admin/ai-settings")
    assert forbidden.status_code == 403
    assert b"Access Denied" in forbidden.data


def test_ac04_ac05_disabled_user_and_session_timeout(app_ctx) -> None:
    app, db_file, _ = app_ctx
    app.config["SESSION_TIMEOUT_MINUTES"] = 0.005  # ~0.3 seconds for test

    with app.app_context():
        with transaction() as conn:
            conn.execute("UPDATE users SET is_active = 0 WHERE username = 'reviewer'")

    client = app.test_client()
    resp = _login(client, "reviewer", "ReviewPass123!")
    assert resp.status_code == 401

    with app.app_context():
        with transaction() as conn:
            failures = AuditService.list_entries(conn, action_type=LOGIN_FAILURE)
            assert len(failures) >= 1

    _login(client, "admin", "AdminPass123!")
    time.sleep(0.4)
    expired = client.get("/admin/ai-settings", follow_redirects=False)
    assert expired.status_code == 302
    assert "/login" in expired.headers["Location"]


def test_admin_replaces_api_key_encrypted_and_never_exposed(app_ctx, caplog) -> None:
    app, db_file, _ = app_ctx
    client = app.test_client()
    _login(client, "admin", "AdminPass123!")

    secret_key = "gsk_very_secret_test_key_7890"
    page = client.get("/admin/ai-settings")
    assert page.status_code == 200
    csrf = _extract_csrf(page.get_data(as_text=True))

    # CSRF check: missing token is rejected
    bad_csrf = client.post(
        "/admin/ai-settings/save",
        data={"provider_name": "groq", "role": "primary", "model_name": "openai/gpt-oss-20b"},
    )
    assert bad_csrf.status_code == 400

    # Save replacement key
    save_resp = client.post(
        "/admin/ai-settings/save",
        data={
            "csrf_token": csrf,
            "provider_name": "groq",
            "role": "primary",
            "model_name": "openai/gpt-oss-20b",
            "api_key": secret_key,
        },
        follow_redirects=True,
    )
    html = save_resp.get_data(as_text=True)
    assert save_resp.status_code == 200
    assert "••••7890" in html
    assert secret_key not in html
    assert secret_key not in caplog.text

    # Raw SQLite row stores ciphertext only, never plaintext
    conn = sqlite3.connect(db_file)
    try:
        raw_row = conn.execute(
            "SELECT encrypted_api_key, key_last4 FROM ai_provider_configs WHERE provider_name = 'groq'"
        ).fetchone()
        assert raw_row[0] is not None
        assert secret_key not in raw_row[0]
        assert raw_row[1] == "7890"

        audit_rows = conn.execute(
            "SELECT action_type, details FROM audit_entries WHERE action_type IN (?, ?)",
            (AI_CREDENTIAL_UPDATED, AI_PROVIDER_CONFIG_CHANGED),
        ).fetchall()
        actions = {r[0] for r in audit_rows}
        assert AI_CREDENTIAL_UPDATED in actions
        assert AI_PROVIDER_CONFIG_CHANGED in actions
        for _, details in audit_rows:
            assert secret_key not in (details or "")
    finally:
        conn.close()

    # Decryption helper resolves the exact key
    with app.app_context():
        with transaction() as tconn:
            assert resolve_api_key(tconn, app.config, "groq") == secret_key


def test_admin_test_connection_updates_status_and_rate_limits(app_ctx) -> None:
    app, db_file, _ = app_ctx
    app.config["GROQ_API_KEY"] = "gsk_env_fallback_key_1234"
    client = app.test_client()
    _login(client, "admin", "AdminPass123!")

    def fake_factory(provider_name, api_key, model_name):
        return FakeProvider(
            [
                AIResponse(
                    raw_text="OK",
                    provider_name=provider_name,
                    model_name=model_name,
                    latency_ms=42,
                    rate_limits={
                        "x-ratelimit-remaining-requests": "98",
                        "x-ratelimit-remaining-tokens": "7500",
                    },
                )
            ],
            provider_name=provider_name,
            model_name=model_name,
        )

    app.config["AI_PROVIDER_FACTORY"] = fake_factory
    csrf = _extract_csrf(client.get("/admin/ai-settings").get_data(as_text=True))
    resp = client.post(
        "/admin/ai-settings/test",
        data={"csrf_token": csrf, "provider_name": "groq"},
        follow_redirects=True,
    )
    html = resp.get_data(as_text=True)
    assert "Status: ok" in html
    assert "x-ratelimit-remaining-requests" in html
    assert "98" in html
    assert "gsk_env_fallback_key_1234" not in html

    # Now simulate invalid credentials error and confirm secret is redacted
    def failing_factory(provider_name, api_key, model_name):
        return FakeProvider(
            [
                ProviderError(
                    ErrorCategory.AUTH,
                    provider_name,
                    f"Invalid API key {api_key}",
                    status_code=401,
                )
            ],
            provider_name=provider_name,
            model_name=model_name,
        )

    app.config["AI_PROVIDER_FACTORY"] = failing_factory
    resp2 = client.post(
        "/admin/ai-settings/test",
        data={"csrf_token": csrf, "provider_name": "groq"},
        follow_redirects=True,
    )
    html2 = resp2.get_data(as_text=True)
    assert "auth_error" in html2
    assert "[REDACTED]" in html2
    assert "gsk_env_fallback_key_1234" not in html2

    with app.app_context():
        with transaction() as conn:
            tests_logged = AuditService.list_entries(conn, action_type=AI_CONNECTION_TESTED)
            assert len(tests_logged) == 2
