from answerpatch.llm import configured, generate_grounded_answer, GenerationError


def test_provider_is_optional(monkeypatch):
    monkeypatch.delenv("ANSWERPATCH_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("ANSWERPATCH_LLM_MODEL", raising=False)
    assert configured() is False
    try:
        generate_grounded_answer("Question?", [])
    except GenerationError as exc:
        assert "not configured" in str(exc)
    else:
        raise AssertionError("Expected missing provider configuration to fail clearly")
