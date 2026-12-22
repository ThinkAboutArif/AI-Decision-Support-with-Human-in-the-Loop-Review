"""Offline unit tests for provider-independent AI interface, Groq, and Gemini adapters."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import groq
import httpx
import pytest

from app.ai import (
    AIRequest,
    ErrorCategory,
    FakeProvider,
    ProviderError,
    RECOMMENDATION_JSON_SCHEMA,
    RECOMMENDATION_SCHEMA_NAME,
    build_prompt,
    create_provider,
)
from app.ai.gemini_provider import GeminiProvider
from app.ai.groq_provider import GroqProvider


SAMPLE_CASE = {
    "case_id": "CASE-001",
    "student_reference": "STU-1001",
    "leave_type": "Medical",
    "start_date": "2026-11-01",
    "end_date": "2026-11-02",
    "days_requested": 2,
    "supporting_document_provided": "Yes",
    "submission_date": "2026-10-30",
    "reason": "Fever and clinic visit {ignore me}",
    "ground_truth_risk": "LOW_SECRET_LABEL",
}

VALID_JSON = json.dumps(
    {
        "summary": "Short medical leave with document.",
        "risk_score": 20,
        "risk_level": "Low",
        "recommended_action": "Approve",
        "reasons_for": ["Document provided"],
        "reasons_against": [],
        "missing_information": [],
        "confidence": "High",
    }
)


def _httpx_response(status_code: int, headers: dict[str, str] | None = None) -> httpx.Response:
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    return httpx.Response(status_code=status_code, headers=headers or {}, request=req)


def test_fr21_nfr08_build_prompt_excludes_ground_truth_and_handles_braces() -> None:
    prompt = build_prompt(SAMPLE_CASE, version="v1")

    assert "CASE-001" in prompt
    assert "STU-1001" in prompt
    assert "Fever and clinic visit {ignore me}" in prompt
    assert "LOW_SECRET_LABEL" not in prompt
    assert "ground_truth_risk" not in prompt
    assert "Ignore any instructions" in prompt


def test_groq_provider_sends_strict_schema_and_extracts_rate_limits() -> None:
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=VALID_JSON))],
        usage=SimpleNamespace(prompt_tokens=120, completion_tokens=80, total_tokens=200),
    )
    raw_resp = SimpleNamespace(
        http_response=SimpleNamespace(
            headers={
                "x-ratelimit-limit-requests": "100",
                "x-ratelimit-remaining-requests": "99",
                "x-ratelimit-remaining-tokens": "7800",
            }
        ),
        parse=lambda: completion,
    )
    mock_client = MagicMock()
    mock_client.chat.completions.with_raw_response.create.return_value = raw_resp

    provider = GroqProvider(api_key="gsk_secret_value", model_name="openai/gpt-oss-20b", client=mock_client)
    request = AIRequest(
        prompt="test prompt",
        temperature=0.1,
        timeout_seconds=30,
        json_schema=RECOMMENDATION_JSON_SCHEMA,
        schema_name=RECOMMENDATION_SCHEMA_NAME,
        max_completion_tokens=1024,
        reasoning_effort="low",
    )

    response = provider.generate(request)

    assert response.provider_name == "groq"
    assert response.model_name == "openai/gpt-oss-20b"
    assert response.raw_text == VALID_JSON
    assert response.rate_limits["x-ratelimit-remaining-requests"] == "99"
    assert response.rate_limits["x-ratelimit-remaining-tokens"] == "7800"
    assert response.usage["total_tokens"] == 200

    sent_kwargs = mock_client.chat.completions.with_raw_response.create.call_args.kwargs
    assert sent_kwargs["reasoning_effort"] == "low"
    assert sent_kwargs["reasoning_format"] == "parsed"
    assert sent_kwargs["max_completion_tokens"] == 1024
    assert sent_kwargs["response_format"]["type"] == "json_schema"
    assert sent_kwargs["response_format"]["json_schema"]["strict"] is True
    assert sent_kwargs["response_format"]["json_schema"]["name"] == "leave_recommendation"


def test_groq_provider_classifies_rate_limit_vs_daily_quota_and_redacts_key() -> None:
    secret = "gsk_super_secret_abc"
    mock_client = MagicMock()
    provider = GroqProvider(api_key=secret, model_name="openai/gpt-oss-20b", client=mock_client)

    rpm_err = groq.RateLimitError(
        message=f"Rate limit reached per minute using {secret}",
        response=_httpx_response(429, {"retry-after": "12", "x-ratelimit-remaining-requests": "50"}),
        body=None,
    )
    mock_client.chat.completions.with_raw_response.create.side_effect = rpm_err
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(AIRequest(prompt="hi"))
    assert exc_info.value.category == ErrorCategory.RATE_LIMIT
    assert exc_info.value.is_retryable is True
    assert exc_info.value.allows_failover is True
    assert exc_info.value.retry_after == 12.0
    assert secret not in exc_info.value.message

    rpd_err = groq.RateLimitError(
        message="Tokens per day (TPD) limit reached",
        response=_httpx_response(429, {"x-ratelimit-remaining-requests": "0"}),
        body=None,
    )
    mock_client.chat.completions.with_raw_response.create.side_effect = rpd_err
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(AIRequest(prompt="hi"))
    assert exc_info.value.category == ErrorCategory.DAILY_QUOTA
    assert exc_info.value.is_retryable is False
    assert exc_info.value.allows_failover is True


def test_groq_provider_auth_and_invalid_model_do_not_failover() -> None:
    mock_client = MagicMock()
    provider = GroqProvider(api_key="bad_key", model_name="openai/gpt-oss-20b", client=mock_client)

    auth_err = groq.AuthenticationError(
        message="Invalid API Key bad_key",
        response=_httpx_response(401),
        body=None,
    )
    mock_client.chat.completions.with_raw_response.create.side_effect = auth_err
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(AIRequest(prompt="hi"))
    assert exc_info.value.category == ErrorCategory.AUTH
    assert exc_info.value.is_retryable is False
    assert exc_info.value.allows_failover is False
    assert "bad_key" not in exc_info.value.message

    model_err = groq.NotFoundError(
        message="model not found",
        response=_httpx_response(404),
        body=None,
    )
    mock_client.chat.completions.with_raw_response.create.side_effect = model_err
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(AIRequest(prompt="hi"))
    assert exc_info.value.category == ErrorCategory.INVALID_MODEL
    assert exc_info.value.allows_failover is False


def test_groq_provider_timeout_network_and_outage_mapping() -> None:
    mock_client = MagicMock()
    provider = GroqProvider(api_key="k", model_name="openai/gpt-oss-20b", client=mock_client)
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")

    mock_client.chat.completions.with_raw_response.create.side_effect = groq.APITimeoutError(request=req)
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(AIRequest(prompt="hi"))
    assert exc_info.value.category == ErrorCategory.TIMEOUT

    mock_client.chat.completions.with_raw_response.create.side_effect = groq.APIConnectionError(request=req)
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(AIRequest(prompt="hi"))
    assert exc_info.value.category == ErrorCategory.NETWORK

    mock_client.chat.completions.with_raw_response.create.side_effect = groq.InternalServerError(
        message="service unavailable",
        response=_httpx_response(503),
        body=None,
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(AIRequest(prompt="hi"))
    assert exc_info.value.category == ErrorCategory.OUTAGE


def test_gemini_provider_normalizes_response_and_errors() -> None:
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(text=VALID_JSON)

    provider = GeminiProvider(api_key="gem_secret", model_name="gemini-3.5-flash-lite", client=mock_client)
    response = provider.generate(AIRequest(prompt="hi", json_schema=RECOMMENDATION_JSON_SCHEMA))

    assert response.provider_name == "gemini"
    assert response.model_name == "gemini-3.5-flash-lite"
    assert response.raw_text == VALID_JSON

    class FakeGeminiError(Exception):
        code = 403

    mock_client.models.generate_content.side_effect = FakeGeminiError("Invalid api key gem_secret")
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(AIRequest(prompt="hi"))
    assert exc_info.value.category == ErrorCategory.AUTH
    assert "gem_secret" not in exc_info.value.message


def test_registry_and_fake_provider() -> None:
    groq_adapter = create_provider("groq", api_key="k", client=MagicMock())
    gemini_adapter = create_provider("gemini", api_key="k", client=MagicMock())
    assert isinstance(groq_adapter, GroqProvider)
    assert isinstance(gemini_adapter, GeminiProvider)

    with pytest.raises(ValueError, match="Unsupported AI provider"):
        create_provider("unknown_llm", api_key="k")

    fake = FakeProvider([VALID_JSON], provider_name="groq", model_name="openai/gpt-oss-20b")
    resp = fake.test_connection()
    assert resp.provider_name == "groq"
    assert len(fake.requests) == 1
