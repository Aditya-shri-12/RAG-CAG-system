"""Protocol and models for pluggable LLM inference backends."""

from typing import Protocol

from pydantic import BaseModel


class GenerationResult(BaseModel):
    """Normalized LLM generation output with token usage telemetry."""

    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = "mock"


class InferenceBackend(Protocol):
    """Contract for mock, local (Ollama/llama.cpp), API, or vLLM/SGLang inference."""

    async def generate(
        self,
        messages: list[dict[str, str]],
        prefix_key: str | None = None,
        max_tokens: int = 512,
    ) -> GenerationResult: ...
