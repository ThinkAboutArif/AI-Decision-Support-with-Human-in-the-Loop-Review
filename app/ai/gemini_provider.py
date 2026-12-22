"""Google Gemini LLM provider adapter implementing the shared LLMProvider interface."""

import time
from typing import Any, Optional

from google import genai
from google.genai import types

from app.ai.base import AIRequest, AIResponse, LLMProvider
from app.ai.errors import ErrorCategory, ProviderError, redact_secret


class GeminiProvider(LLMProvider):
    """Gemini API implementation kept as configurable backup or alternative provider."""

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-3.5-flash-lite",
        client: Optional[Any] = None,
    ) -> None:
        super().__init__(provider_name="gemini", model_name=model_name)
        self._api_key = api_key
        self._client = client

    def _get_client(self, timeout_seconds: int) -> Any:
        if self._client is not None:
            return self._client
        return genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=timeout_seconds * 1000),
        )

    def _map_exception(self, exc: Exception) -> ProviderError:
        safe_msg = redact_secret(str(exc), self._api_key)
        lower_msg = safe_msg.lower()
        code = getattr(exc, "code", None)

        if code == 429 or "resource_exhausted" in lower_msg or "quota" in lower_msg:
            category = (
                ErrorCategory.DAILY_QUOTA
                if any(token in lower_msg for token in ("per day", "daily", "rpd"))
                else ErrorCategory.RATE_LIMIT
            )
            return ProviderError(category, self.provider_name, safe_msg, status_code=code)

        if code in (401, 403) or "api key" in lower_msg or "unauthenticated" in lower_msg:
            return ProviderError(ErrorCategory.AUTH, self.provider_name, safe_msg, status_code=code)

        if code == 404 or "not found" in lower_msg:
            return ProviderError(ErrorCategory.INVALID_MODEL, self.provider_name, safe_msg, status_code=code)

        if "timeout" in lower_msg or "timed out" in lower_msg or "deadline" in lower_msg:
            return ProviderError(ErrorCategory.TIMEOUT, self.provider_name, safe_msg, status_code=code)

        if isinstance(code, int) and code >= 500:
            return ProviderError(ErrorCategory.OUTAGE, self.provider_name, safe_msg, status_code=code)

        return ProviderError(ErrorCategory.NETWORK, self.provider_name, safe_msg, status_code=code)

    def generate(self, request: AIRequest) -> AIResponse:
        client = self._get_client(request.timeout_seconds)
        config_kwargs: dict[str, Any] = {"temperature": request.temperature}
        if request.json_schema is not None:
            config_kwargs["response_mime_type"] = "application/json"
        if request.system_prompt:
            config_kwargs["system_instruction"] = request.system_prompt

        started = time.monotonic()
        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=request.prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )
        except Exception as exc:
            raise self._map_exception(exc) from exc

        latency_ms = int((time.monotonic() - started) * 1000)
        text = redact_secret((getattr(response, "text", None) or "").strip(), self._api_key)

        return AIResponse(
            raw_text=text,
            provider_name=self.provider_name,
            model_name=self.model_name,
            latency_ms=latency_ms,
        )
