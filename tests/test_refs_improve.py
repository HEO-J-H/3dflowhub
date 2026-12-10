import json

import core
import refs


def test_improve_fixes_saves_only_complete(tmp_path, monkeypatch):
    monkeypatch.setattr(refs, "FIX_DIR", tmp_path)
    monkeypatch.setattr(core, "background_ok", lambda *a: True)
    base = {"kind": "fix", "tool": "Blender", "error": "e", "title": "t", "summary": "s", "causes": ["c"], "steps": ["a"]}
    monkeypatch.setattr(refs, "load", lambda k: [dict(base, id="good"), dict(base, id="bad")])
    good = {"causes": ["1", "2", "3"], "steps": ["1", "2", "3", "4"], "variants": ["v1", "v2"], "faq": [{"q": "q", "a": "a"}]}
    monkeypatch.setattr(refs, "_ask", lambda p, tokens=0: good if '"good"' in p or "good" in p.split("JSON:")[0] else {})
    seq = iter([good, {}])
    monkeypatch.setattr(refs, "_ask", lambda p, tokens=0: next(seq))
    assert refs.improve_fixes(2) == ["good"]
    g = json.loads((tmp_path / "good.json").read_text(encoding="utf-8"))
    b = json.loads((tmp_path / "bad.json").read_text(encoding="utf-8"))
    assert len(g["causes"]) == 3 and g["faq"] and g["improved_at"]
    assert b["causes"] == ["c"] and b["improved_at"]  # 모자란 답은 내용 그대로, 다시 시도 안 함


def test_fix_needs_work_retries_failed_once():
    import refs
    assert refs.fix_needs_work({"summary": "짧음"})
    assert refs.fix_needs_work({"summary": "짧음", "improved_at": "x"})  # 형식 실패 1번 → 한 번 더
    assert not refs.fix_needs_work({"summary": "짧음", "improved_at": "x", "improve_tries": 2})
    assert not refs.fix_needs_work({"summary": "짧음", "variants": ["a", "b"]})
