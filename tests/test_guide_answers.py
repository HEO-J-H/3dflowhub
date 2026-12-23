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
