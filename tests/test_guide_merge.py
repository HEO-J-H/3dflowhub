import build_site
import guides


def test_topic_key():
    k = guides.topic_key
    assert k("V-Ray", "V-Ray Light Mtl") == k("V-Ray", "VRayLightMtl")
    assert k("3ds Max", "ProOptimizer modifier") == k("3ds Max", "ProOptimizer")
    assert k("DaVinci Resolve", "Smart Bin") == k("DaVinci Resolve", "Smart Bins")
    assert k("3ds Max", "Noise modifier") != k("3ds Max", "Noise map")
    assert k("V-Ray", "V-Ray Toon") != k("V-Ray", "V-Ray Toon Mtl")


def test_pending_skips_same_topic(monkeypatch, tmp_path):
    monkeypatch.setattr(guides, "GUIDE_DIR", tmp_path)
    monkeypatch.setattr(guides, "load_all", lambda: [{"id": "x", "tool": "V-Ray", "name": "VRayLightMtl"}])
    monkeypatch.setattr(guides, "CATALOG", [("V-Ray", "g", "V-Ray Light Mtl", "t", None), ("V-Ray", "g", "V-Ray Dirt", "t", None)])
    monkeypatch.setattr(guides, "extra_topics", lambda: [])
    assert [t[2] for t in guides.pending()] == ["V-Ray Dirt"]


def test_merged_redirect(monkeypatch, tmp_path):
    monkeypatch.setattr(build_site, "OUT", tmp_path)
    keep, old = {"id": "a", "title": "A"}, {"id": "b", "title": "B", "merged_into": "a"}
    assert build_site.build_merged([keep], [keep, old]) == 1
    assert "/learn/a/" in (tmp_path / "learn" / "b" / "index.html").read_text(encoding="utf-8")
