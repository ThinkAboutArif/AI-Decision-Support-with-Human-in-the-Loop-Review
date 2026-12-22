"""Scriptable fake LLM provider for offline unit and integration tests."""

from typing import Iterable, Union

from app.ai.base import AIRequest, AIResponse, LLMProvider

ScriptedItem = Union[str, AIResponse, Exception]


class FakeProvider(LLMProvider):
    """Test double that returns scripted responses or raises scripted exceptions."""

    def __init__(
        self,
        responses: Iterable[ScriptedItem],
        provider_name: str = "fake",
        model_name: str = "fake-model",
    ) -> None:
        super().__init__(provider_name=provider_name, model_name=model_name)
        self._queue: list[ScriptedItem] = list(responses)
        self.requests: list[AIRequest] = []

    def generate(self, request: AIRequest) -> AIResponse:
        self.requests.append(request)
        if not self._queue:
            raise RuntimeError(f"FakeProvider '{self.provider_name}' ran out of scripted responses.")

        item = self._queue.pop(0)
        if isinstance(item, Exception):
            raise item
        if isinstance(item, AIResponse):
            return item
        return AIResponse(
            raw_text=str(item),
            provider_name=self.provider_name,
            model_name=self.model_name,
            latency_ms=5,
        )
