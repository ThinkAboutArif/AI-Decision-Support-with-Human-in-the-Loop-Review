"""End-to-end integration tests for the configurable Groq/Gemini provider migration."""

import json
from pathlib import Path
import re

import pytest

from app import create_app
from app.ai import AIResponse, ErrorCategory, FakeProvider, ProviderError
from app.ai.crypto import generate_encryption_key
from app.ai.service import AIService
from app.audit.service import (
    AI_CREDENTIAL_UPDATED,
    AI_PROVIDER_CONFIG_CHANGED,
    AI_RECOMMENDATION_GENERATED,
    AuditService,
)
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER, create_user
from app.db import init_db, transaction


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, "CSRF token input not found"
    return match.group(1)


def _login(client, username: str, password: str):
    page = client.get("/login")
    token = _extract_csrf(page.get_data(as_text=True))
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )


def _valid_payload(score: int = 75, wrong_level: str = "Low") -> str:
    return json.dumps(
        {
            "summary": "Student requests medical leave with supporting note.",
            "risk_score": score,
            "risk_level": wrong_level,
            "recommended_action": "Request More Information",
            "reasons_for": ["Medical reason provided"],
            "reasons_against": ["Covers exam week"],
            "missing_information": ["Clinic seal date"],
            "confidence": "Medium",
        }
    )


def _insert_case(conn, case_id: str) -> None:
    conn.execute(
        """
        INSERT INTO cases (
            case_id, student_reference, leave_type, start_date, end_date,
            days_requested, reason, supporting_document_provided, submission_date,
            ground_truth_risk, status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id,
            "SYN-901",
            "Medical",
            "2026-12-20",
            "2026-12-24",
            5,
            "Fever and rest advised.",
            1,
            "2026-12-19",
            "High",
            "New",
        ),
    )


@pytest.fixture()
def app_and_db(tmp_path: Path):
    db_file = str(tmp_path / "integration.db")
    enc_key = generate_encryption_key()
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "integration-flask-secret",
            "DATABASE_PATH": db_file,
            "AI_ENCRYPTION_KEY": enc_key,
            "GROQ_API_KEY": None,
            "GEMINI_API_KEY": None,
            "AI_BACKOFF_SECONDS": 0.0,
            "AI_MAX_RETRIES": 2,
        }
    )
    with app.app_context():
        init_db(db_file)
        with transaction() as conn:
            create_user(conn, "admin", "AdminPass123!", ROLE_ADMIN)
            create_user(conn, "reviewer", "ReviewPass123!", ROLE_REVIEWER)
            _insert_case(conn, "CASE-INT-1")
            _insert_case(conn, "CASE-INT-2")
        yield app, db_file


def test_e2e_admin_config_encrypted_keys_daily_quota_failover_and_audit(app_and_db) -> None:
    app, _ = app_and_db
    client = app.test_client()
    _login(client, "admin", "AdminPass123!")

    groq_secret = "gsk_integration_primary_secret_1111"
    gemini_secret = "AIza_integration_backup_secret_2222"

    csrf = _extract_csrf(client.get("/admin/ai-settings").get_data(as_text=True))
    r1 = client.post(
        "/admin/ai-settings/save",
        data={
            "csrf_token": csrf,
            "provider_name": "groq",
            "role": "primary",
            "model_name": "openai/gpt-oss-120b",
            "api_key": groq_secret,
        },
        follow_redirects=True,
    )
    r2 = client.post(
        "/admin/ai-settings/save",
        data={
            "csrf_token": csrf,
            "provider_name": "gemini",
            "role": "backup",
            "model_name": "gemini-3.5-flash-lite",
            "api_key": gemini_secret,
        },
        follow_redirects=True,
    )
    assert r1.status_code == 200 and r2.status_code == 200
    assert groq_secret not in r1.get_data(as_text=True)
    assert gemini_secret not in r2.get_data(as_text=True)

    seen_calls: list[tuple[str, str, str]] = []

    def fake_factory(provider_name: str, api_key: str, model_name: str):
        seen_calls.append((provider_name, model_name, api_key))
        if provider_name == "groq":
            return FakeProvider(
                [ProviderError(ErrorCategory.DAILY_QUOTA, "groq", "Daily RPD exhausted", status_code=429)],
                provider_name="groq",
                model_name=model_name,
            )
        return FakeProvider(
            [
                AIResponse(
                    raw_text=_valid_payload(score=75, wrong_level="Low"),
                    provider_name="gemini",
                    model_name=model_name,
                    latency_ms=120,
                )
            ],
            provider_name="gemini",
            model_name=model_name,
        )

    service = AIService(app.config, provider_factory=fake_factory, sleep_fn=lambda _: None)
    with app.app_context():
        with transaction() as conn:
            result = service.process_case(conn, "CASE-INT-1", actor_id=1)

            assert result.status == "Awaiting Review"
            assert result.used_backup is True
            assert result.provider_name == "gemini"
            assert result.model_name == "gemini-3.5-flash-lite"
            assert result.risk_level == "High"  # Derived server-side, overriding AI's "Low"
            assert [c[0] for c in seen_calls] == ["groq", "gemini"]
            assert seen_calls[0][2] == groq_secret
            assert seen_calls[1][2] == gemini_secret

            rec = conn.execute(
                "SELECT provider_name, model_name, risk_score, risk_level FROM recommendations WHERE case_id = ?",
                ("CASE-INT-1",),
            ).fetchone()
            assert (rec["provider_name"], rec["model_name"], rec["risk_score"], rec["risk_level"]) == (
                "gemini",
                "gemini-3.5-flash-lite",
                75,
                "High",
            )

            # Audit log captures config, credential updates, and recommendation without secrets
            entries = AuditService.list_entries(conn)
            actions = {e["action_type"] for e in entries}
            assert AI_PROVIDER_CONFIG_CHANGED in actions
            assert AI_CREDENTIAL_UPDATED in actions
            assert AI_RECOMMENDATION_GENERATED in actions
            for entry in entries:
                details = entry["details"] or ""
                assert groq_secret not in details
                assert gemini_secret not in details


def test_e2e_admin_switches_primary_provider_to_gemini(app_and_db) -> None:
    app, _ = app_and_db
    client = app.test_client()
    _login(client, "admin", "AdminPass123!")

    csrf = _extract_csrf(client.get("/admin/ai-settings").get_data(as_text=True))
    client.post(
        "/admin/ai-settings/save",
        data={
            "csrf_token": csrf,
            "provider_name": "gemini",
            "role": "primary",
            "model_name": "gemini-3.5-flash-lite",
            "api_key": "AIza_primary_switch_key_3333",
        },
        follow_redirects=True,
    )

    used: list[str] = []

    def fake_factory(provider_name: str, api_key: str, model_name: str):
        used.append(provider_name)
        return FakeProvider(
            [
                AIResponse(
                    raw_text=_valid_payload(score=30, wrong_level="High"),
                    provider_name=provider_name,
                    model_name=model_name,
                )
            ],
            provider_name=provider_name,
            model_name=model_name,
        )

    service = AIService(app.config, provider_factory=fake_factory, sleep_fn=lambda _: None)
    with app.app_context():
        with transaction() as conn:
            result = service.process_case(conn, "CASE-INT-2", actor_id=1)

    assert used == ["gemini"]
    assert result.provider_name == "gemini"
    assert result.used_backup is False
    assert result.risk_level == "Low"


def test_reviewer_denied_all_ai_settings_endpoints(app_and_db) -> None:
    app, _ = app_and_db
    client = app.test_client()
    _login(client, "reviewer", "ReviewPass123!")

    assert client.get("/admin/ai-settings").status_code == 403
    assert client.post("/admin/ai-settings/save", data={"provider_name": "groq"}).status_code == 403
    assert client.post("/admin/ai-settings/test", data={"provider_name": "groq"}).status_code == 403
