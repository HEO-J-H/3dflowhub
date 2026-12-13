import build_site as b


def test_only_unique_or_checked_guides_indexed():
    assert b.guide_indexed({"id": "x", "tool": "AI 3D"})
    assert b.guide_indexed({"id": "x", "tool": "Maya", "checked_at": "2026-12-13"})
    assert not b.guide_indexed({"id": "x", "tool": "Maya"})
