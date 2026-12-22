"""Abstract provider interface and normalized request/response models."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class AIRequest:
    """Normalized request passed to any LLMProvider implementation."""

    prompt: str
    system_prompt: Optional[str] = None
    temperature: float = 0.1
    timeout_seconds: int = 30
    json_schema: Optional[dict[str, Any]] = None
    schema_name: str = "leave_recommendation"
    max_completion_tokens: int = 1024
    reasoning_effort: Optional[str] = None


@dataclass(frozen=True)
class AIResponse:
    """Normalized response returned by any LLMProvider implementation."""

    raw_text: str
    provider_name: str
    model_name: str
    latency_ms: int = 0
    rate_limits: dict[str, str] = field(default_factory=dict)
    usage: dict[str, int] = field(default_factory=dict)


class LLMProvider(ABC):
    """Common interface implemented by Groq, Gemini, fake, and future providers."""

    def __init__(self, provider_name: str, model_name: str) -> None:
        self.provider_name = provider_name
        self.model_name = model_name

    @abstractmethod
    def generate(self, request: AIRequest) -> AIResponse:
        """Send a recommendation request and return a normalized AIResponse."""

    def test_connection(self, timeout_seconds: int = 15) -> AIResponse:
        """Send a minimal connectivity probe and return the normalized response."""
        probe = AIRequest(
            prompt="Reply with exactly: OK",
            temperature=0.0,
            timeout_seconds=timeout_seconds,
            json_schema=None,
            max_completion_tokens=64,
            reasoning_effort="low",
        )
        return self.generate(probe)
