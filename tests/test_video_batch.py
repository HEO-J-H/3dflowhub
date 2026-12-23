import guides
import visuals


def test_many_pages_one_ai_judgement(monkeypatch):
    calls = []
    monkeypatch.setattr(guides, "_search_videos", lambda q, n=6: [{"id": q[:3], "title": q, "author": ""}])
    monkeypatch.setattr(guides, "videos_fit", lambda items: calls.append(len(items)) or {i["key"]: "bad" not in i["video"] for i in items})
    got = guides.find_videos_many({"a": ["aaa ok", "bad x"], "b": ["bbb ok"]})
    assert calls == [3]
    assert [v["id"] for v in got["a"]] == ["aaa"] and [v["id"] for v in got["b"]] == ["bbb"]


def test_backfill_keeps_guides_for_later_when_ai_fails(monkeypatch, tmp_path):
    import compare, manual, recipes, refs
    for m, f in ((manual, "load_all"), (compare, "load_all"), (recipes, "load_all"), (refs, "load")):
        monkeypatch.setattr(m, f, lambda *a: [])
    monkeypatch.setattr(guides, "GUIDE_DIR", tmp_path)
    monkeypatch.setattr(guides, "load_all", lambda: [{"id": "g", "tool": "Blender", "name": "Bevel"}])
    monkeypatch.setattr(visuals.core, "background_ok", lambda n=0: True)
    monkeypatch.setattr(guides, "find_videos_many", lambda pages, n=2: None)
    assert visuals.backfill(5) == [] and not list(tmp_path.glob("*"))
    monkeypatch.setattr(guides, "find_videos_many", lambda pages, n=2: {"g": [{"id": "x", "title": "Bevel"}]})
    assert visuals.backfill(5) == ["g"]
    assert '"vid_fit": true' in (tmp_path / "g.json").read_text(encoding="utf-8")
