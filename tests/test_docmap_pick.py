import docmap


def test_pick_sends_guide_context_and_finds_abbreviation(monkeypatch):
    monkeypatch.setitem(docmap.INDEXES, "3ds Max", lambda: [("Volume Select Modifier", "https://x/a/v.htm"), ("Skin", "https://x/a/s.htm")])
    seen = []
    monkeypatch.setattr(docmap.core, "llm", lambda p, **k: seen.append(p) or '{"r": {"0": 0}}')
    assert docmap.pick("3ds Max", ["Vol. Select"], ["영역으로 부분 선택"]) == [("Volume Select Modifier", "https://x/a/v.htm")]
    assert "영역으로 부분 선택" in seen[0]
    assert docmap.candidates("3ds Max", "Vol") == [("Volume Select Modifier", "https://x/a/v.htm")]
