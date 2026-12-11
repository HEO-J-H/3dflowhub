import guides, core


def test_extra_topics_drop_vague_ai3d_tool(monkeypatch):
    monkeypatch.setattr(core, "load_strategy", lambda: {"guide_topics": [
        ["AI 3D", "x", "AI Camera", "AI 카메라", None], ["가우시안 스플래팅", "x", "quiet", "q", None], ["Blender", "AI 결과물 다듬기", "Decimate", "줄이기", None]]})
    assert [t[0] for t in guides.extra_topics()] == ["Blender"]
