"""Pure business rules for Restricted cases and risk level checks (FR-23, FR-24, AC-12)."""

import json
from typing import Any, Mapping, Optional


def _parse_missing_information(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return [text]
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    return []


def restricted_reasons(
    recommendation: Optional[Mapping[str, Any]],
    selected_outcome: Optional[str] = None,
) -> list[str]:
    """Return human-readable reasons why a case is Restricted under FR-24."""
    reasons: list[str] = []
    if recommendation is not None:
        if recommendation.get("risk_level") == "High":
            reasons.append("High risk level")
        if recommendation.get("confidence") == "Low":
            reasons.append("Low AI confidence")
        if _parse_missing_information(recommendation.get("missing_information")):
            reasons.append("Missing information listed by AI")
    if selected_outcome == "Reject":
        reasons.append("Reject decision selected")
    return reasons


def is_restricted(
    recommendation: Optional[Mapping[str, Any]],
    selected_outcome: Optional[str] = None,
) -> bool:
    """Return True if any of the four FR-24 Restricted conditions holds."""
    return bool(restricted_reasons(recommendation, selected_outcome=selected_outcome))
