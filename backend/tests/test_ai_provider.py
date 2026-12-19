import pytest

from app.ai_provider import (
    HeuristicProvider,
    OnlineAgentProvider,
    _extract_json,
    _validate,
    get_provider,
    validate_online_url,
)
from app.schemas import ExplainOut


def test_extract_json_fences():
    raw = '```json\n{"summary": "ok", "line_explanations": [{"line": 1, "explanation": "x"}], "concepts": [], "notes": ""}\n```'
    data = _extract_json(raw)
    assert data and data["summary"] == "ok"
    assert _validate(data, ExplainOut)


def test_heuristic_fallback_explain():
    provider = HeuristicProvider()
    payload, status = provider.generate_json("CODE:\nprint(1)\nJSON schema:", ExplainOut)
    assert status == "fallback"
    assert "line_explanations" in payload


def test_online_only_url_validation():
    assert validate_online_url("https://api.groq.com/openai/v1/") == "https://api.groq.com/openai/v1"
    for bad in [
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "https://localhost/v1",
        "https://192.168.1.5/v1",
        "http://api.openai.com/v1",
    ]:
        with pytest.raises(ValueError):
            validate_online_url(bad)


def test_multi_provider_headers_and_fallback():
    p_ollama = OnlineAgentProvider("ollama", "https://ollama.com", "qwen3-coder:480b-cloud", "k-ol")
    assert p_ollama._headers()["Authorization"] == "Bearer k-ol"

    p_openai = OnlineAgentProvider("openai", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile", "k-gq")
    assert p_openai._headers()["Authorization"] == "Bearer k-gq"
    assert p_openai._openai_chat_url() == "https://api.groq.com/openai/v1/chat/completions"

    p_gemini = OnlineAgentProvider("gemini", "https://generativelanguage.googleapis.com/v1beta", "gemini-2.5-flash", "k-gm")
    assert p_gemini._headers()["x-goog-api-key"] == "k-gm"

    p_claude = OnlineAgentProvider("anthropic", "https://api.anthropic.com/v1", "claude-3-5-haiku-latest", "k-an")
    assert p_claude._headers()["x-api-key"] == "k-an"
    assert p_claude._headers()["anthropic-version"] == "2023-06-01"

    # Missing API key falls back cleanly to heuristic
    fallback = get_provider("openai", "https://api.openai.com/v1", "gpt-4o-mini", "")
    assert fallback.model_name == "heuristic-fallback"
