import build_site
import guides


def test_doc_part_reads_the_feature_section():
    doc = "intro " * 1000 + "MergeDown merges the subtool. Split Hidden splits. " * 20 + "tail " * 2000
    part = guides.doc_part(doc, "Split and Merge SubTools")
    assert "MergeDown" in part and len(part) <= 5010
    assert guides.doc_part("short", "x") == "short"


def test_answers_go_to_faq_schema():
    f = build_site.guide_faq({"tool": "Blender", "name": "X", "answers": [{"q": "어떻게?", "a": "이렇게"}], "mistakes": []})
    assert f["mainEntity"][0]["name"] == "어떻게?"


def test_near_guide_with_answers_not_picked_again(monkeypatch):
    g = {"id": "a", "tool": "Blender", "doc": "https://docs.blender.org/x.html", "doc_verdict": "ok",
         "improved_at": "2099-01-01T00:00:00+00:00", "title": "t", "name": "n"}
    monkeypatch.setattr(guides, "load_all", lambda: [g])
    monkeypatch.setattr(guides.gsc, "near_queries", lambda p, n=5: ["q"])
    monkeypatch.setattr(guides.gsc, "queries_for", lambda p, n=5: ["q"])
    monkeypatch.setattr(guides.core, "curation_state", lambda: {})
    assert guides.improve_order() == [g]
    g["answers"] = []
    assert guides.improve_order() == []


def test_missing_answers_retried_once(monkeypatch, tmp_path):
    g = {"id": "a", "tool": "Blender", "name": "Bevel", "title": "t", "doc": "https://docs.blender.org/x.html", "steps": ["1", "2", "3", "4"]}
    monkeypatch.setattr(guides, "GUIDE_DIR", tmp_path)
    monkeypatch.setattr(guides, "improve_order", lambda: [g])
    monkeypatch.setattr(guides, "_doc_text", lambda *a: "Bevel " * 100)
    monkeypatch.setattr(guides.gsc, "near_queries", lambda p, n=5: ["bevel"])
    monkeypatch.setattr(guides.gsc, "queries_for", lambda p, n=5: [])
    monkeypatch.setattr(guides.core, "background_ok", lambda n=0: True)
    monkeypatch.setattr(guides.core, "llm", lambda *a, **k: '{"verdict": "ok", "steps": ["1", "2", "3", "4"]}')
    assert guides.improve(1) == []
    saved = guides.core._load_json(tmp_path / "a.json", {})
    assert saved["improve_miss"] and "answers" not in saved
    g.update(saved)
    assert guides.improve(1) == ["t"]
    saved = guides.core._load_json(tmp_path / "a.json", {})
    assert saved["answers"] == [] and "improve_miss" not in saved


def test_wrong_doc_does_not_rewrite_guide(monkeypatch, tmp_path):
    g = {"id": "a", "tool": "Blender", "name": "Mesh Symmetry", "title": "t", "doc": "https://docs.blender.org/x.html", "steps": ["Edit Mode"] * 4}
    monkeypatch.setattr(guides, "GUIDE_DIR", tmp_path)
    monkeypatch.setattr(guides, "improve_order", lambda: [g])
    monkeypatch.setattr(guides, "_doc_text", lambda *a: "Symmetry " * 100)
    monkeypatch.setattr(guides.gsc, "near_queries", lambda p, n=5: [])
    monkeypatch.setattr(guides.gsc, "queries_for", lambda p, n=5: [])
    monkeypatch.setattr(guides.core, "background_ok", lambda n=0: True)
    monkeypatch.setattr(guides.core, "llm", lambda *a, **k: '{"verdict": "not_found", "steps": ["Sculpt", "Sculpt", "Sculpt", "Sculpt"]}')
    guides.improve(1)
    saved = guides.core._load_json(tmp_path / "a.json", {})
    assert saved["steps"] == ["Edit Mode"] * 4 and saved["doc_verdict"] == "not_found"


def test_raw_search_words_are_not_questions(monkeypatch, tmp_path):
    g = {"id": "a", "tool": "Blender", "name": "Bevel", "title": "t", "doc": "https://docs.blender.org/x.html", "steps": ["1", "2", "3", "4"]}
    monkeypatch.setattr(guides, "GUIDE_DIR", tmp_path)
    monkeypatch.setattr(guides, "improve_order", lambda: [g])
    monkeypatch.setattr(guides, "_doc_text", lambda *a: "Bevel " * 100)
    monkeypatch.setattr(guides.gsc, "near_queries", lambda p, n=5: ["bevel"])
    monkeypatch.setattr(guides.gsc, "queries_for", lambda p, n=5: [])
    monkeypatch.setattr(guides.core, "background_ok", lambda n=0: True)
    a = "Edit Mode에서 Ctrl+B를 누르고 마우스를 움직입니다."
    monkeypatch.setattr(guides.core, "llm", lambda *x, **k: guides.json.dumps(
        {"verdict": "ok", "answers": [{"q": "blender bevel", "a": a}, {"q": "모서리를 깎으려면?", "a": a}]}))
    guides.improve(1)
    assert [x["q"] for x in guides.core._load_json(tmp_path / "a.json", {})["answers"]] == ["모서리를 깎으려면?"]


def test_drifted_detects_topic_change():
    old = ["Content Browser에서 텍스처를 가져온다", "Texture Editor에서 Compression Settings와 sRGB를 정한다", "Save를 누른다"]
    assert guides.drifted(old, ["Config 디렉터리로 이동", "DefaultDeviceProfiles.ini 를 연다", "LODBias 값을 고친다"])
    assert guides.drifted(old, old + ["pxr 모듈을 import 한다"])
    assert not guides.drifted(old, ["Content Browser에서 텍스처를 가져온다", "Texture Editor의 Details에서 Compression Settings와 sRGB를 정한다", "Save"])


def test_shortcut_ref_only_blender():
    import guides
    ref = guides.shortcut_ref("Blender")
    obj = next(l for l in ref.splitlines() if l.startswith("[Object Mode]"))
    assert "K=Insert Keyframe Menu" in obj and "Alt+C=" not in obj  # Alt+C 변환은 옛 2.7 키
    assert guides.shortcut_ref("Maya") == ""
