import aisetup
import manager
import showcase


def test_idea_candidates_from_both_lists(monkeypatch):
    monkeypatch.setattr(showcase, "auto_items", lambda: [{"title": "w", "url": "u", "idea": "가이드 주제"}, {"title": "x", "url": "u", "idea": ""}])
    monkeypatch.setattr(aisetup, "load", lambda: [{"repo": "o/r", "url": "g", "idea": "비교 글"}])
    got = manager._idea_candidates()
    assert [(g["from"], g["idea"]) for g in got] == [("AI로 만든 3D 웹·툴", "가이드 주제"), ("AI 작업 환경", "비교 글")]
