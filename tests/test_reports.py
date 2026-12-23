"""Tests for Stage 9: evaluation reports, override analysis, ground-truth agreement, and synthetic dataset (AC-27)."""

from pathlib import Path
import re

import pytest

from app import create_app
from app.auth.service import ROLE_ADMIN, ROLE_REVIEWER, create_user
from app.cases.importer import import_cases_from_csv
from app.db import init_db, transaction
from app.reports.service import build_summary_report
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


def _seed_case_and_rec(
    conn,
    case_id: str,
    gt_risk: str,
    ai_score: int,
    ai_level: str,
    ai_action: str = "Approve",
) -> None:
    conn.execute(
        """
        INSERT INTO cases (
            case_id, student_reference, leave_type, start_date, end_date,
            days_requested, reason, supporting_document_provided, submission_date,
            ground_truth_risk, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id, f"SYN-{case_id}", "Medical", "2026-11-01", "2026-11-02",
            2, "Reason text.", 1, "2026-10-31", gt_risk, "Awaiting Review",
        ),
    )
    conn.execute(
        """
        INSERT INTO recommendations (
            case_id, provider_name, model_name, prompt_version, generated_at,
            summary, risk_score, risk_level, recommended_action,
            reasons_for, reasons_against, missing_information, confidence, raw_response
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            case_id, "groq", "openai/gpt-oss-120b", "v1", "2026-12-22T00:00:00+00:00",
            "Summary", ai_score, ai_level, ai_action,
            "[]", "[]", "[]", "High", "{}",
        ),
    )


@pytest.fixture()
def app_ctx(tmp_path: Path):
    db_file = str(tmp_path / "stage9.db")
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "stage9-secret",
            "DATABASE_PATH": db_file,
        }
    )
    with app.app_context():
        init_db(db_file)
        with transaction() as conn:
            create_user(conn, "admin", "AdminPass123!", ROLE_ADMIN)
            create_user(conn, "reviewer", "ReviewPass123!", ROLE_REVIEWER)
        yield app, db_file


def test_ac27_override_rate_agreement_recall_and_review_time(app_ctx) -> None:
    """10 decided cases: 3 overrides (30.0%), hand-checked ground-truth accuracy & recall, avg time."""
    app, _ = app_ctx
    with app.app_context():
        with transaction() as conn:
            # 4 Low GT: 3 predicted Low, 1 predicted Medium (Low recall = 75.0%)
            _seed_case_and_rec(conn, "T01", "Low", 20, "Low", "Approve")
            _seed_case_and_rec(conn, "T02", "Low", 25, "Low", "Approve")
            _seed_case_and_rec(conn, "T03", "Low", 30, "Low", "Approve")
            _seed_case_and_rec(conn, "T04", "Low", 45, "Medium", "Approve")
            # 3 Medium GT: 2 predicted Medium, 1 predicted High (Medium recall = 66.7%)
            _seed_case_and_rec(conn, "T05", "Medium", 50, "Medium", "Request More Information")
            _seed_case_and_rec(conn, "T06", "Medium", 55, "Medium", "Request More Information")
            _seed_case_and_rec(conn, "T07", "Medium", 75, "High", "Request More Information")
            # 3 High GT: 3 predicted High (High recall = 100.0%)
            _seed_case_and_rec(conn, "T08", "High", 80, "High", "Reject")
            _seed_case_and_rec(conn, "T09", "High", 85, "High", "Reject")
            _seed_case_and_rec(conn, "T10", "High", 90, "High", "Reject")

            # Accept 7, override 3 (all 60 seconds elapsed each => avg = 60.0s)
            for cid, action in [
                ("T01", "Approve"),
                ("T02", "Approve"),
                ("T03", "Approve"),
                ("T04", "Approve"),
                ("T05", "Request More Information"),
                ("T06", "Request More Information"),
                ("T07", "Request More Information"),
            ]:
                submit_decision(
                    conn, cid, 2, ROLE_REVIEWER, action,
                    reason="Justification for restricted case." if cid == "T07" else None,
                    case_opened_at="2026-12-23T10:00:00+00:00",
                    decided_at="2026-12-23T10:01:00+00:00",
                )
            for cid in ("T08", "T09", "T10"):
                submit_decision(
                    conn, cid, 2, ROLE_REVIEWER, "Request More Information",
                    reason="Overriding AI to gather more proof.",
                    case_opened_at="2026-12-23T10:00:00+00:00",
                    decided_at="2026-12-23T10:01:00+00:00",
                )

            report = build_summary_report(conn)

            assert report["total_decisions"] == 10
            assert report["override_count"] == 3
            assert report["override_rate"] == 30.0
            assert report["avg_review_seconds"] == 60.0
            assert len(report["override_reasons"]) == 3
            assert report["status_counts"]["Decided"] == 10

            gt = report["ground_truth"]
            # Hand calculation: 3 + 2 + 3 = 8 exact matches out of 10 = 80.0%
            assert gt["total_compared"] == 10
            assert gt["exact_matches"] == 8
            assert gt["accuracy"] == 80.0
            assert gt["recall"]["Low"] == 75.0
            assert gt["recall"]["Medium"] == 66.7
            assert gt["recall"]["High"] == 100.0
            assert gt["confusion"]["Low"]["Medium"] == 1
            assert gt["confusion"]["Medium"]["High"] == 1

    # RBAC: Reviewer denied, Admin sees summary page
    rev = app.test_client()
    _login(rev, "reviewer", "ReviewPass123!")
    assert rev.get("/admin/reports").status_code == 403

    admin = app.test_client()
    _login(admin, "admin", "AdminPass123!")
    html = admin.get("/admin/reports").get_data(as_text=True)
    assert "30.0%" in html
    assert "80.0%" in html
    assert "60.0 s" in html


def test_synthetic_dataset_imports_cleanly_with_balanced_labels(app_ctx) -> None:
    app, _ = app_ctx
    csv_path = BASE_DIR / "data" / "synthetic_cases.csv"
    assert csv_path.exists()
    csv_text = csv_path.read_text(encoding="utf-8")

    with app.app_context():
        with transaction() as conn:
            res = import_cases_from_csv(conn, csv_text, actor_id=1)
            assert res.created_count == 45
            assert len(res.rejected_rows) == 0

            counts = {
                row["ground_truth_risk"]: row["cnt"]
                for row in conn.execute(
                    "SELECT ground_truth_risk, COUNT(*) AS cnt FROM cases GROUP BY ground_truth_risk"
                ).fetchall()
            }
            assert counts == {"Low": 15, "Medium": 15, "High": 15}
