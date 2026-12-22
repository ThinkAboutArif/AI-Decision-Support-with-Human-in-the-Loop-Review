"""Unit tests for the shared recommendation schema and validator (FR-15, FR-16)."""

import json

import pytest

from app.ai.schema import (
    RECOMMENDATION_JSON_SCHEMA,
    REQUIRED_FIELDS,
    validate_recommendation,
)


def _valid_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "summary": "Short medical leave with doctor note provided.",
        "risk_score": 25,
        "risk_level": "Low",
        "recommended_action": "Approve",
        "reasons_for": ["Supporting document provided", "Short duration"],
        "reasons_against": ["Falls near a quiz week"],
        "missing_information": [],
        "confidence": "High",
    }
    payload.update(overrides)
    return payload


def test_fr15_strict_schema_requirements_for_groq() -> None:
    assert RECOMMENDATION_JSON_SCHEMA["additionalProperties"] is False
    assert set(RECOMMENDATION_JSON_SCHEMA["required"]) == set(REQUIRED_FIELDS)
    assert set(RECOMMENDATION_JSON_SCHEMA["properties"]) == set(REQUIRED_FIELDS)


def test_fr16_valid_response_passes_validation() -> None:
    result = validate_recommendation(json.dumps(_valid_payload()))

    assert result["risk_score"] == 25
    assert result["risk_level"] == "Low"
    assert result["recommended_action"] == "Approve"
    assert result["confidence"] == "High"


@pytest.mark.parametrize(
    "raw_text",
    [
        "",
        "   ",
        "not json at all",
        'Here is your JSON: ' + json.dumps(_valid_payload()),
        "[]",
    ],
)
def test_fr16_malformed_json_rejected(raw_text: str) -> None:
    with pytest.raises(ValueError):
        validate_recommendation(raw_text)


def test_fr16_missing_required_field_rejected() -> None:
    payload = _valid_payload()
    del payload["missing_information"]

    with pytest.raises(ValueError, match="missing required fields"):
        validate_recommendation(json.dumps(payload))


def test_fr16_extra_unexpected_field_rejected() -> None:
    payload = _valid_payload(extra_field="unexpected")

    with pytest.raises(ValueError, match="unexpected fields"):
        validate_recommendation(json.dumps(payload))


@pytest.mark.parametrize("bad_score", [-1, 101, 45.5, "50", True, False, None])
def test_fr16_invalid_risk_score_rejected(bad_score: object) -> None:
    with pytest.raises(ValueError, match="risk_score"):
        validate_recommendation(json.dumps(_valid_payload(risk_score=bad_score)))


@pytest.mark.parametrize(
    "field_name,bad_value",
    [
        ("summary", ""),
        ("risk_level", "Severe"),
        ("recommended_action", "Auto-Approve"),
        ("confidence", "Very High"),
        ("reasons_for", "not a list"),
        ("reasons_against", [123]),
        ("missing_information", {"item": "missing"}),
    ],
)
def test_fr16_invalid_field_values_and_types_rejected(field_name: str, bad_value: object) -> None:
    with pytest.raises(ValueError):
        validate_recommendation(json.dumps(_valid_payload(**{field_name: bad_value})))
