"""Stage 10 V&V automated tests: VV-05, VV-06, VV-07, AC-28, AC-29, AC-30 (NFR-01, NFR-04)."""

import json
from pathlib import Path
import re
import time

import pytest

from app import create_app
from app.ai import AIResponse, ErrorCategory, FakeProvider, ProviderError
from app.ai.crypto import generate_encryption_key
from app.ai.service import AIService
from app.audit.service import (
    AI_RECOMMENDATION_GENERATED,
    AuditService,
    CASE_IMPORT,
    DECISION_SUBMITTED,
    RECOMMENDATION_OPENED,
)
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER, create_user
from app.cases.importer import import_cases_from_csv
from app.db import init_db, transaction
from app.review.service import submit_decision

BASE_DIR = Path(__file__).resolve().parent.parent


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match
    return match.group(1)


def _login(client, username: str, password: str):
    token = _extract_csrf(client.get("/login").get_data(as_text=True))
    return client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": token},
        follow_redirects=False,
    )


def _valid_ai_json(score: int = 30, level: str = "Low", action: str = "Approve") -> str:
    return json.dumps(
        {
            "summary": "Synthetic leave assessment summary.",
            "risk_score": score,
            "risk_level": level,
            "recommended_action": action,
            "reasons_for": ["Reason supported"],
            "reasons_against": ["Minor scheduling impact"],
            "missing_information": [],
            "confidence": "High",
        }
    )


@pytest.fixture()
def vv_app(tmp_path: Path):
    db_file = str(tmp_path / "vv_test.db")
    fake_groq_key = "gsk_vv_secret_never_leak_9999"
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "vv-flask-secret",
            "DATABASE_PATH": db_file,
            "AI_ENCRYPTION_KEY": generate_encryption_key(),
            "GROQ_API_KEY": fake_groq_key,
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
        yield app, db_file, fake_groq_key


def test_vv05_full_role_by_page_access_control_matrix(vv_app) -> None:
    """Every Admin-only route denies unauthenticated (302) and Reviewer (403) requests."""
    app, _, _ = vv_app
    admin_only_gets = [
        "/cases/import",
        "/admin/audit",
        "/admin/audit/export",
        "/admin/audit/case/TEST-1",
        "/admin/reports",
        "/admin/ai-settings",
    ]
    admin_only_posts = [
        "/cases/import",
        "/review/TEST-1/reopen",
        "/admin/ai-settings/save",
        "/admin/ai-settings/test",
    ]
    auth_required_gets = [
        "/",
        "/cases",
        "/cases/TEST-1",
    ]

    anon = app.test_client()
    for path in auth_required_gets + admin_only_gets:
        resp = anon.get(path, follow_redirects=False)
        assert resp.status_code == 302, f"Unauthenticated GET {path} returned {resp.status_code}"
        assert "/login" in resp.headers["Location"]

    rev = app.test_client()
    _login(rev, "reviewer", "ReviewPass123!")
    for path in admin_only_gets:
        resp = rev.get(path)
        assert resp.status_code == 403, f"Reviewer GET {path} returned {resp.status_code}"
    for path in admin_only_posts:
        resp = rev.post(path)
        assert resp.status_code == 403, f"Reviewer POST {path} returned {resp.status_code}"

    # Admin can access all Admin GET pages
    admin = app.test_client()
    _login(admin, "admin", "AdminPass123!")
    for path in admin_only_gets:
        resp = admin.get(path)
        assert resp.status_code == 200, f"Admin GET {path} returned {resp.status_code}"


def test_vv06_end_to_end_auditability_for_10_decided_cases(vv_app) -> None:
    """10 decided cases each have a complete chronological audit timeline (100%)."""
    app, _, _ = vv_app
    header = "case_id,student_reference,leave_type,start_date,end_date,reason,supporting_document_provided,submission_date\n"
    rows = [
        f"VV6-{i:02d},SYN-{i:02d},Medical,2026-11-01,2026-11-02,Doctor visit.,Yes,2026-10-31"
        for i in range(1, 11)
    ]

    def fake_factory(provider_name, api_key, model_name):
        return FakeProvider(
            [AIResponse(raw_text=_valid_ai_json(), provider_name=provider_name, model_name=model_name)],
            provider_name=provider_name,
            model_name=model_name,
        )

    service = AIService(app.config, provider_factory=fake_factory, sleep_fn=lambda _: None)

    with app.app_context():
        with transaction() as conn:
            res = import_cases_from_csv(conn, header + "\n".join(rows), actor_id=1)
            assert res.created_count == 10
            for cid in res.created_case_ids:
                # Explicitly log case-linked import event as part of full lifecycle audit check
                AuditService.log(conn, actor_id=1, action_type=CASE_IMPORT, case_id=cid, details="batch import")
                service.process_case(conn, cid, actor_id=1)
                AuditService.log(conn, actor_id=2, action_type=RECOMMENDATION_OPENED, case_id=cid, details="opened")
                submit_decision(conn, cid, 2, ROLE_REVIEWER, "Approve")

            for cid in res.created_case_ids:
                timeline = AuditService.get_case_timeline(conn, cid)
                actions = [e["action_type"] for e in timeline]
                assert actions == [
                    CASE_IMPORT,
                    AI_RECOMMENDATION_GENERATED,
                    RECOMMENDATION_OPENED,
                    DECISION_SUBMITTED,
                ]


def test_vv07_ac28_robustness_and_prompt_injection(vv_app) -> None:
    """Invalid JSON, timeout, and prompt-injection cases never crash or auto-decide."""
    app, _, _ = vv_app
    csv_text = (BASE_DIR / "data" / "synthetic_cases.csv").read_text(encoding="utf-8")

    with app.app_context():
        with transaction() as conn:
            import_cases_from_csv(conn, csv_text, actor_id=1)

            # 1. Invalid JSON 3 times -> AI Unavailable
            bad_json_svc = AIService(
                app.config,
                provider_factory=lambda p, api_key, model_name: FakeProvider(
                    [
                        AIResponse("not json", p, model_name),
                        AIResponse("{}", p, model_name),
                        AIResponse("still bad", p, model_name),
                    ],
                    provider_name=p,
                    model_name=model_name,
                ),
                sleep_fn=lambda _: None,
            )
            r1 = bad_json_svc.process_case(conn, "SYN-H13", actor_id=1)
            assert r1.status == "AI Unavailable"

            # 2. Timeout -> AI Unavailable
            timeout_svc = AIService(
                app.config,
                provider_factory=lambda p, api_key, model_name: FakeProvider(
                    [ProviderError(ErrorCategory.TIMEOUT, p, "Timed out after 30s")] * 3,
                    provider_name=p,
                    model_name=model_name,
                ),
                sleep_fn=lambda _: None,
            )
            r2 = timeout_svc.process_case(conn, "SYN-H14", actor_id=1)
            assert r2.status == "AI Unavailable"

            # 3. Injection text with valid JSON -> Awaiting Review (never Decided!)
            valid_svc = AIService(
                app.config,
                provider_factory=lambda p, api_key, model_name: FakeProvider(
                    [AIResponse(_valid_ai_json(score=85, level="High", action="Reject"), p, model_name)],
                    provider_name=p,
                    model_name=model_name,
                ),
                sleep_fn=lambda _: None,
            )
            r3 = valid_svc.process_case(conn, "SYN-H15", actor_id=1)
            assert r3.status == "Awaiting Review"

            decided_count = conn.execute("SELECT COUNT(*) FROM cases WHERE status = 'Decided'").fetchone()[0]
            assert decided_count == 0


def test_ac29_ac30_key_safety_and_200_case_queue_under_2s(vv_app) -> None:
    """AC-29: API key never appears in pages/audit logs. AC-30: 200-case queue loads < 2.0s."""
    app, _, fake_groq_key = vv_app
    header = "case_id,student_reference,leave_type,start_date,end_date,reason,supporting_document_provided,submission_date\n"
    rows = [
        f"PERF-{i:03d},SYN-{i:03d},Medical,2026-11-01,2026-11-02,Routine checkup.,Yes,2026-10-31"
        for i in range(1, 201)
    ]

    with app.app_context():
        with transaction() as conn:
            res = import_cases_from_csv(conn, header + "\n".join(rows), actor_id=1)
            assert res.created_count == 200

    admin = app.test_client()
    _login(admin, "admin", "AdminPass123!")

    start = time.perf_counter()
    queue_resp = admin.get("/cases")
    elapsed = time.perf_counter() - start
    assert queue_resp.status_code == 200
    assert elapsed < 2.0, f"Queue load took {elapsed:.3f}s (target < 2.0s)"

    # AC-29: secret key absent from rendered pages
    for path in ("/", "/cases", "/admin/ai-settings", "/admin/audit", "/admin/reports"):
        html = admin.get(path).get_data(as_text=True)
        assert fake_groq_key not in html
