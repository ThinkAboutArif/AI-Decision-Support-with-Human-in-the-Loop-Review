"""Tests for Stage 5: risk derivation, queue ranking, and Restricted cases (AC-10, AC-11, AC-12)."""

import json
from pathlib import Path
import re

import pytest

from app import create_app
from app.ai.service import derive_risk_level
from app.auth.service import ROLE_REVIEWER, create_user
from app.db import init_db, transaction
from app.review.rules import is_restricted, restricted_reasons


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


def _seed_case_with_rec(
    conn,
    case_id: str,
    score: int | None,
    level: str | None = None,
    confidence: str = "High",
    missing_info: list[str] | None = None,
) -> None:
    status = "Awaiting Review" if score is not None else "New"
    conn.execute(
        """
        INSERT INTO cases (
            case_id, student_reference, leave_type, start_date, end_date,
            days_requested, reason, supporting_document_provided, submission_date,
            ground_truth_risk, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id,
            f"SYN-{case_id}",
            "Medical",
            "2026-11-01",
            "2026-11-02",
            2,
            "Sample medical leave.",
            1,
            "2026-10-31",
            None,
            status,
        ),
    )
    if score is not None:
        conn.execute(
            """
            INSERT INTO recommendations (
                case_id, provider_name, model_name, prompt_version, generated_at,
                summary, risk_score, risk_level, recommended_action,
                reasons_for, reasons_against, missing_information, confidence, raw_response
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                "groq",
                "openai/gpt-oss-120b",
                "v1",
                "2026-12-22T00:00:00+00:00",
                "Summary",
                score,
                level or derive_risk_level(score),
                "Approve",
                "[]",
                "[]",
                json.dumps(missing_info or []),
                confidence,
                "{}",
            ),
        )


def test_ac10_custom_thresholds_for_derive_risk_level() -> None:
    assert derive_risk_level(39, medium_min=40, high_min=70) == "Low"
    assert derive_risk_level(40, medium_min=40, high_min=70) == "Medium"
    assert derive_risk_level(69, medium_min=40, high_min=70) == "Medium"
    assert derive_risk_level(70, medium_min=40, high_min=70) == "High"

    # Custom thresholds
    assert derive_risk_level(49, medium_min=50, high_min=80) == "Low"
    assert derive_risk_level(50, medium_min=50, high_min=80) == "Medium"
    assert derive_risk_level(79, medium_min=50, high_min=80) == "Medium"
    assert derive_risk_level(80, medium_min=50, high_min=80) == "High"


def test_ac12_four_restricted_conditions_and_unrestricted_case() -> None:
    base_clean = {
        "risk_level": "Low",
        "confidence": "High",
        "missing_information": "[]",
    }
    assert is_restricted(base_clean) is False
    assert is_restricted(base_clean, selected_outcome="Approve") is False

    # 1. High risk only
    high_risk = {**base_clean, "risk_level": "High"}
    assert is_restricted(high_risk) is True
    assert restricted_reasons(high_risk) == ["High risk level"]

    # 2. Low confidence only
    low_conf = {**base_clean, "confidence": "Low"}
    assert is_restricted(low_conf) is True
    assert restricted_reasons(low_conf) == ["Low AI confidence"]

    # 3. Missing information listed only
    missing = {**base_clean, "missing_information": json.dumps(["Doctor signature"])}
    assert is_restricted(missing) is True
    assert restricted_reasons(missing) == ["Missing information listed by AI"]

    # 4. Reject selected only
    assert is_restricted(base_clean, selected_outcome="Reject") is True
    assert restricted_reasons(base_clean, selected_outcome="Reject") == ["Reject decision selected"]


def test_ac11_fr25_queue_ranking_and_restricted_markers(tmp_path: Path) -> None:
    db_file = str(tmp_path / "stage5.db")
    app = create_app({"TESTING": True, "SECRET_KEY": "s5-secret", "DATABASE_PATH": db_file})
    with app.app_context():
        init_db(db_file)
        with transaction() as conn:
            create_user(conn, "reviewer", "ReviewPass123!", ROLE_REVIEWER)
            _seed_case_with_rec(conn, "C-LOW", score=20, level="Low", confidence="High", missing_info=[])
            _seed_case_with_rec(conn, "C-HIGH", score=85, level="High", confidence="High", missing_info=[])
            _seed_case_with_rec(conn, "C-MID", score=55, level="Medium", confidence="Low", missing_info=[])
            _seed_case_with_rec(conn, "C-NEW", score=None)

    client = app.test_client()
    _login(client, "reviewer", "ReviewPass123!")

    queue_html = client.get("/cases").get_data(as_text=True)
    # AC-11: descending risk score order, unassessed case last
    positions = [queue_html.index(cid) for cid in ("C-HIGH", "C-MID", "C-LOW", "C-NEW")]
    assert positions == sorted(positions)

    # FR-25: Restricted marker appears on restricted cases only
    assert queue_html.count("badge-restricted") == 2

    high_detail = client.get("/cases/C-HIGH").get_data(as_text=True)
    assert "Restricted" in high_detail
    assert "High risk level" in high_detail

    low_detail = client.get("/cases/C-LOW").get_data(as_text=True)
    assert "badge-restricted" not in low_detail
