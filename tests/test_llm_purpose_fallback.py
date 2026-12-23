import core


def test_fallback_calls_are_recorded_by_purpose(monkeypatch):
    seen = []
    monkeypatch.setattr(core, "LLM_API_KEY", "")
    monkeypatch.setattr(core, "fallback_providers", lambda: [{"name": "gemini2", "endpoint": "e", "key": "k", "model": "m", "left": 5}])
    monkeypatch.setattr(core, "_llm_call", lambda *a, **k: "ok")
    monkeypatch.setattr(core, "_record_purpose", lambda day: seen.append(day))
    assert core.llm("x") == "ok" and len(seen) == 1
