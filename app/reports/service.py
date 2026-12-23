"""Evaluation summary calculations: counts, override rate, agreement, review time (FR-46 to FR-49)."""

from datetime import datetime
import sqlite3
from typing import Any, Optional

from app.cases.service import ALLOWED_RISK_LEVELS, ALLOWED_STATUSES
from app.review.service import ALLOWED_OUTCOMES


def _parse_iso_seconds(start_iso: Optional[str], end_iso: Optional[str]) -> Optional[float]:
    if not start_iso or not end_iso:
        return None
    try:
        start_dt = datetime.fromisoformat(start_iso)
        end_dt = datetime.fromisoformat(end_iso)
    except ValueError:
        return None
    elapsed = (end_dt - start_dt).total_seconds()
    return elapsed if elapsed >= 0 else None


def build_summary_report(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compute evaluation metrics across cases, recommendations, and decisions."""
    # FR-46: counts by status
    status_counts = {s: 0 for s in ALLOWED_STATUSES}
    for row in conn.execute("SELECT status, COUNT(*) AS cnt FROM cases GROUP BY status").fetchall():
        if row["status"] in status_counts:
            status_counts[row["status"]] = int(row["cnt"])

    # Use the latest decision per case for outcome/override/time analysis.
    decision_rows = conn.execute(
        """
        SELECT
            d.decision_id,
            d.case_id,
            d.decision_outcome,
            d.accepted_ai,
            d.is_override,
            d.reason,
            d.case_opened_at,
            d.decided_at,
            r.risk_level AS ai_risk_level
        FROM decisions d
        LEFT JOIN recommendations r
            ON r.recommendation_id = (
                SELECT r2.recommendation_id
                FROM recommendations r2
                WHERE r2.case_id = d.case_id
                ORDER BY r2.recommendation_id DESC
                LIMIT 1
            )
        WHERE d.decision_id = (
            SELECT d2.decision_id
            FROM decisions d2
            WHERE d2.case_id = d.case_id
            ORDER BY d2.decision_id DESC
            LIMIT 1
        )
        ORDER BY d.decided_at DESC
        """
    ).fetchall()

    outcome_counts = {o: 0 for o in ALLOWED_OUTCOMES}
    total_decisions = len(decision_rows)
    override_count = 0
    override_reasons: list[dict[str, Any]] = []
    override_by_risk: dict[str, dict[str, Any]] = {
        lvl: {"total": 0, "overrides": 0, "rate": 0.0} for lvl in ALLOWED_RISK_LEVELS
    }
    elapsed_samples: list[float] = []

    for row in decision_rows:
        outcome = row["decision_outcome"]
        if outcome in outcome_counts:
            outcome_counts[outcome] += 1

        is_ovr = bool(row["is_override"])
        if is_ovr:
            override_count += 1
            override_reasons.append(
                {
                    "case_id": row["case_id"],
                    "risk_level": row["ai_risk_level"] or "None",
                    "decision_outcome": outcome,
                    "reason": row["reason"] or "—",
                    "decided_at": row["decided_at"],
                }
            )

        lvl = row["ai_risk_level"]
        if lvl in override_by_risk:
            override_by_risk[lvl]["total"] += 1
            if is_ovr:
                override_by_risk[lvl]["overrides"] += 1

        elapsed = _parse_iso_seconds(row["case_opened_at"], row["decided_at"])
        if elapsed is not None:
            elapsed_samples.append(elapsed)

    override_rate = round((override_count / total_decisions) * 100.0, 1) if total_decisions else 0.0
    for lvl, bucket in override_by_risk.items():
        if bucket["total"]:
            bucket["rate"] = round((bucket["overrides"] / bucket["total"]) * 100.0, 1)

    avg_review_seconds = (
        round(sum(elapsed_samples) / len(elapsed_samples), 1) if elapsed_samples else None
    )

    # FR-48: agreement of latest system-derived AI risk_level vs ground_truth_risk
    gt_rows = conn.execute(
        """
        SELECT c.case_id, c.ground_truth_risk, r.risk_level AS ai_risk_level
        FROM cases c
        JOIN recommendations r
            ON r.recommendation_id = (
                SELECT r2.recommendation_id
                FROM recommendations r2
                WHERE r2.case_id = c.case_id
                ORDER BY r2.recommendation_id DESC
                LIMIT 1
            )
        WHERE c.ground_truth_risk IS NOT NULL
        """
    ).fetchall()

    confusion: dict[str, dict[str, int]] = {
        actual: {pred: 0 for pred in ALLOWED_RISK_LEVELS} for actual in ALLOWED_RISK_LEVELS
    }
    total_compared = len(gt_rows)
    exact_matches = 0
    for row in gt_rows:
        actual = row["ground_truth_risk"]
        pred = row["ai_risk_level"]
        if actual in confusion and pred in confusion[actual]:
            confusion[actual][pred] += 1
            if actual == pred:
                exact_matches += 1

    accuracy = round((exact_matches / total_compared) * 100.0, 1) if total_compared else 0.0
    recall: dict[str, Optional[float]] = {}
    for actual in ALLOWED_RISK_LEVELS:
        actual_total = sum(confusion[actual].values())
        recall[actual] = (
            round((confusion[actual][actual] / actual_total) * 100.0, 1)
            if actual_total
            else None
        )

    return {
        "status_counts": status_counts,
        "outcome_counts": outcome_counts,
        "total_decisions": total_decisions,
        "override_count": override_count,
        "override_rate": override_rate,
        "override_by_risk": override_by_risk,
        "override_reasons": override_reasons,
        "avg_review_seconds": avg_review_seconds,
        "review_time_count": len(elapsed_samples),
        "ground_truth": {
            "total_compared": total_compared,
            "exact_matches": exact_matches,
            "accuracy": accuracy,
            "recall": recall,
            "confusion": confusion,
        },
        "risk_levels": ALLOWED_RISK_LEVELS,
    }
