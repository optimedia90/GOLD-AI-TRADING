from app.llm_provider import get_llm_status


def test_local_llm_is_explicitly_unconfigured_by_default(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)

    result = get_llm_status()

    assert result["status"] == "not_configured"
    assert result["provider"] is None


def test_ollama_requires_an_explicit_model_name(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)

    result = get_llm_status()

    assert result["status"] == "model_required"
    assert result["provider"] == "ollama"


def test_ollama_rejects_non_loopback_endpoint(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen-local")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://example.com:11434")

    result = get_llm_status()

    assert result["status"] == "invalid_configuration"
