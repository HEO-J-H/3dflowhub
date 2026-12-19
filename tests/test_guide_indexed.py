import build_site as b


def test_only_unique_or_checked_guides_indexed():
    assert b.guide_indexed({"id": "x", "tool": "AI 3D"})
    assert b.guide_indexed({"id": "x", "tool": "Maya", "checked_at": "2026-12-13"})
    assert not b.guide_indexed({"id": "x", "tool": "Maya"})


def test_doc_url_reads_plain_string():
    import guides
    assert guides._doc_url({"doc": "https://docs.blender.org/x"}) == "https://docs.blender.org/x"
    assert guides._doc_url({"doc": {"url": "https://a.b"}}) == "https://a.b"
    assert guides._doc_url({"doc": ""}) is None


def test_fix_indexed_only_verified_or_searched():
    import build_site as b
    url = f"{b.BASE_URL}/fix/a/"
    assert b.fix_indexed({"id": "a", "verified": True}, set())
    assert b.fix_indexed({"id": "a", "checked_at": "2026-12-01"}, set())
    assert b.fix_indexed({"id": "a"}, {url})
    assert not b.fix_indexed({"id": "a"}, set())


def test_queries_for_page(monkeypatch, tmp_path):
    import core, gsc
    monkeypatch.setattr(gsc, "GSC_PATH", tmp_path / "g.json")
    core._save_json(gsc.GSC_PATH, {"page_queries": [
        {"key": "https://3dflowhub.kr/learn/a/", "query": "블렌더 커브 메쉬 변환", "impressions": 20},
        {"key": "https://3dflowhub.kr/learn/a/", "query": "curve to mesh", "impressions": 3},
        {"key": "https://3dflowhub.kr/learn/b/", "query": "x", "impressions": 50}]})
    assert gsc.queries_for("/learn/a/") == ["블렌더 커브 메쉬 변환", "curve to mesh"]
    assert gsc.queries_for("/learn/c/") == []
