import build_site
import core


def test_ai3d_hub(monkeypatch, tmp_path):
    monkeypatch.setattr(build_site, "OUT", tmp_path)
    monkeypatch.setattr(build_site, "visible_guides", lambda: [])  # 가이드가 모두 숨겨져도 깨진 링크 없이
    n = build_site.build_ai3d_hub()
    html = (tmp_path / "ai-3d" / "index.html").read_text(encoding="utf-8")
    lic = {x["name"] for x in core._load_json(core.ROOT / "content" / "ai3d_licenses.json", {})["items"]}
    assert set(build_site.AI3D_LOCAL) <= lic and n >= 10
    assert "적용 안 됨" in html and "Tripo" in html and "FAQPage" in html
    assert 'href="../learn/blender-' not in html
    for k, *_ in build_site.AI3D_TEST:  # 실험 그림이 실제로 있고 페이지에 들어간다
        assert (core.ROOT / "static" / "ai3d" / f"polygon-{k}.webp").exists() and f"polygon-{k}.webp" in html
