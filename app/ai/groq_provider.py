"""Groq LLM provider adapter with strict JSON Schema outputs and rate-limit tracking."""

import time
from typing import Any, Mapping, Optional

import groq
from groq import Groq

from app.ai.base import AIRequest, AIResponse, LLMProvider
from app.ai.errors import ErrorCategory, ProviderError, redact_secret

RATE_LIMIT_HEADERS = (
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-requests",
    "x-ratelimit-reset-tokens",
    "retry-after",
)


def _extract_rate_limits(headers: Optional[Mapping[str, Any]]) -> dict[str, str]:
    if not headers:
        return {}
    lowered = {str(k).lower(): str(v) for k, v in headers.items()}
    return {name: lowered[name] for name in RATE_LIMIT_HEADERS if name in lowered}


def _parse_retry_after(headers: Optional[Mapping[str, Any]]) -> Optional[float]:
    if not headers:
        return None
    for key, val in headers.items():
        if str(key).lower() == "retry-after":
            try:
                return float(val)
            except (TypeError, ValueError):
                return None
    return None


def _is_daily_quota_error(message: str, headers: Optional[Mapping[str, Any]]) -> bool:
    lower_msg = message.lower()
    if any(token in lower_msg for token in ("per day", "daily", "rpd", "tpd")):
        return True
    if headers:
        lowered = {str(k).lower(): str(v) for k, v in headers.items()}
        if lowered.get("x-ratelimit-remaining-requests") == "0":
            return True
    return False


class GroqProvider(LLMProvider):
    """Groq API implementation supporting strict JSON Schema structured outputs."""

    def __init__(
        self,
        api_key: str,
        model_name: str = "openai/gpt-oss-20b",
        client: Optional[Any] = None,
    ) -> None:
        super().__init__(provider_name="groq", model_name=model_name)
        self._api_key = api_key
        self._client = client if client is not None else Groq(api_key=api_key)

    def _build_kwargs(self, request: AIRequest) -> dict[str, Any]:
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})

        kwargs: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": request.temperature,
            "max_completion_tokens": request.max_completion_tokens,
            "timeout": request.timeout_seconds,
        }

        if self.model_name.startswith("openai/gpt-oss"):
            kwargs["reasoning_effort"] = request.reasoning_effort or "low"
            kwargs["reasoning_format"] = "parsed"

        if request.json_schema is not None:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema_name,
                    "strict": True,
                    "schema": request.json_schema,
                },
            }
        return kwargs

    def _map_exception(self, exc: Exception) -> ProviderError:
        safe_msg = redact_secret(str(exc), self._api_key)
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None)
        status_code = getattr(exc, "status_code", None)
        retry_after = _parse_retry_after(headers)

        if isinstance(exc, groq.RateLimitError):
            category = (
                ErrorCategory.DAILY_QUOTA
                if _is_daily_quota_error(safe_msg, headers)
                else ErrorCategory.RATE_LIMIT
            )
            return ProviderError(category, self.provider_name, safe_msg, retry_after, status_code)

        if isinstance(exc, (groq.AuthenticationError, groq.PermissionDeniedError)):
            return ProviderError(ErrorCategory.AUTH, self.provider_name, safe_msg, status_code=status_code)

        if isinstance(exc, groq.NotFoundError):
            return ProviderError(ErrorCategory.INVALID_MODEL, self.provider_name, safe_msg, status_code=status_code)

        if isinstance(exc, groq.APITimeoutError):
            return ProviderError(ErrorCategory.TIMEOUT, self.provider_name, safe_msg)

        if isinstance(exc, groq.APIConnectionError):
            return ProviderError(ErrorCategory.NETWORK, self.provider_name, safe_msg)

        if isinstance(exc, groq.APIStatusError):
            if status_code is not None and status_code >= 500:
                return ProviderError(ErrorCategory.OUTAGE, self.provider_name, safe_msg, status_code=status_code)
            if "model" in safe_msg.lower() and ("not found" in safe_msg.lower() or "decommission" in safe_msg.lower()):
                return ProviderError(ErrorCategory.INVALID_MODEL, self.provider_name, safe_msg, status_code=status_code)
            return ProviderError(ErrorCategory.INVALID_RESPONSE, self.provider_name, safe_msg, status_code=status_code)

        return ProviderError(ErrorCategory.NETWORK, self.provider_name, safe_msg)

    def generate(self, request: AIRequest) -> AIResponse:
        kwargs = self._build_kwargs(request)
        started = time.monotonic()
        try:
            completions = self._client.chat.completions
            if hasattr(completions, "with_raw_response"):
                raw_resp = completions.with_raw_response.create(**kwargs)
                headers = getattr(getattr(raw_resp, "http_response", None), "headers", None)
                completion = raw_resp.parse()
            else:
                headers = None
                completion = completions.create(**kwargs)
        except Exception as exc:
            raise self._map_exception(exc) from exc

        latency_ms = int((time.monotonic() - started) * 1000)
        content = ""
        if getattr(completion, "choices", None):
            message = completion.choices[0].message
            content = (getattr(message, "content", None) or "").strip()

        usage: dict[str, int] = {}
        raw_usage = getattr(completion, "usage", None)
        if raw_usage is not None:
            for field_name in ("prompt_tokens", "completion_tokens", "total_tokens"):
                value = getattr(raw_usage, field_name, None)
                if isinstance(value, int):
                    usage[field_name] = value

        return AIResponse(
            raw_text=redact_secret(content, self._api_key),
            provider_name=self.provider_name,
            model_name=self.model_name,
            latency_ms=latency_ms,
            rate_limits=_extract_rate_limits(headers),
            usage=usage,
        )
