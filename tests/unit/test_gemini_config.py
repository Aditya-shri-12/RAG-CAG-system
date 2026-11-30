"""Unit tests for Gemini provider configuration and safe fallback."""

from veritasroute.adapters.openai_compat import DeterministicMockLLM, OpenAICompatBackend
from veritasroute.api.app import _build_llm
from veritasroute.config import Settings


def test_gemini_provider_wiring_and_empty_key_fallback() -> None:
    no_key = _build_llm(Settings(llm_provider="gemini", gemini_api_key="", llm_api_key=""))
    assert isinstance(no_key, DeterministicMockLLM)

    with_key = _build_llm(
        Settings(llm_provider="gemini", gemini_api_key="test-gemini-key")
    )
    assert isinstance(with_key, OpenAICompatBackend)
    assert with_key.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert with_key.api_key == "test-gemini-key"
    assert with_key.model == "gemini-flash-lite-latest"
    assert with_key.send_prefix_header is False
    assert "gemini-flash-lite-latest" in with_key.fallback_models


def test_settings_threshold_validation() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(gate_query_sim_threshold=1.5)

    with pytest.raises(ValidationError):
        Settings(gate_support_threshold=-0.1)

    valid = Settings(gate_query_sim_threshold=0.85, gate_support_threshold=0.40)
    assert valid.gate_query_sim_threshold == 0.85
