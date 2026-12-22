"""Shared recommendation JSON Schema and application-level validator (FR-15, FR-16)."""

import json
from typing import Any

RECOMMENDATION_SCHEMA_NAME = "leave_recommendation"

ALLOWED_RISK_LEVELS = ("Low", "Medium", "High")
ALLOWED_ACTIONS = ("Approve", "Reject", "Request More Information")
ALLOWED_CONFIDENCE_LEVELS = ("Low", "Medium", "High")

REQUIRED_FIELDS = (
    "summary",
    "risk_score",
    "risk_level",
    "recommended_action",
    "reasons_for",
    "reasons_against",
    "missing_information",
    "confidence",
)

# Strict JSON Schema compatible with Groq structured outputs (strict: true).
RECOMMENDATION_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "risk_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "risk_level": {"type": "string", "enum": list(ALLOWED_RISK_LEVELS)},
        "recommended_action": {"type": "string", "enum": list(ALLOWED_ACTIONS)},
        "reasons_for": {"type": "array", "items": {"type": "string"}},
        "reasons_against": {"type": "array", "items": {"type": "string"}},
        "missing_information": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string", "enum": list(ALLOWED_CONFIDENCE_LEVELS)},
    },
    "required": list(REQUIRED_FIELDS),
    "additionalProperties": False,
}


def _validate_string_list(data: dict[str, Any], field_name: str) -> list[str]:
    value = data[field_name]
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"Field '{field_name}' must be a list of strings.")
    return value


def validate_recommendation(raw_text: str) -> dict[str, Any]:
    """Parse and strictly validate a raw AI response against SRS Section 7.2.

    Raises ValueError with a concise message if the response is invalid.
    """
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise ValueError("AI response is empty.")

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError("AI response is not valid JSON.") from exc

    if not isinstance(parsed, dict):
        raise ValueError("AI response JSON must be an object.")

    missing = [field for field in REQUIRED_FIELDS if field not in parsed]
    if missing:
        raise ValueError(f"AI response is missing required fields: {', '.join(missing)}.")

    extra = [field for field in parsed if field not in REQUIRED_FIELDS]
    if extra:
        raise ValueError(f"AI response contains unexpected fields: {', '.join(sorted(extra))}.")

    summary = parsed["summary"]
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Field 'summary' must be a non-empty string.")

    risk_score = parsed["risk_score"]
    # bool is a subclass of int in Python, so reject it explicitly.
    if isinstance(risk_score, bool) or not isinstance(risk_score, int):
        raise ValueError("Field 'risk_score' must be an integer between 0 and 100.")
    if not (0 <= risk_score <= 100):
        raise ValueError("Field 'risk_score' must be between 0 and 100.")

    risk_level = parsed["risk_level"]
    if risk_level not in ALLOWED_RISK_LEVELS:
        raise ValueError(f"Field 'risk_level' must be one of {ALLOWED_RISK_LEVELS}.")

    recommended_action = parsed["recommended_action"]
    if recommended_action not in ALLOWED_ACTIONS:
        raise ValueError(f"Field 'recommended_action' must be one of {ALLOWED_ACTIONS}.")

    confidence = parsed["confidence"]
    if confidence not in ALLOWED_CONFIDENCE_LEVELS:
        raise ValueError(f"Field 'confidence' must be one of {ALLOWED_CONFIDENCE_LEVELS}.")

    reasons_for = _validate_string_list(parsed, "reasons_for")
    reasons_against = _validate_string_list(parsed, "reasons_against")
    missing_information = _validate_string_list(parsed, "missing_information")

    return {
        "summary": summary.strip(),
        "risk_score": risk_score,
        "risk_level": risk_level,
        "recommended_action": recommended_action,
        "reasons_for": reasons_for,
        "reasons_against": reasons_against,
        "missing_information": missing_information,
        "confidence": confidence,
    }
