import docmap


def test_best_prefers_matching_section(monkeypatch):
    idx = [("Skin", "https://docs.blender.org/manual/en/latest/addons/rigify/rig_types/skin.html"),
           ("Skin Modifier", "https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/skin.html"),
           ("Fixed Joint 2D", "https://docs.unity3d.com/Manual/2d-physics/joints/fixed-joint-2d.html")]
    monkeypatch.setitem(docmap.INDEXES, "Blender", lambda: idx)
    assert docmap.best("Blender", "Skin modifier")[2].endswith("/modifiers/generate/skin.html")
    assert docmap.best("Blender", "Fixed Joint") is None
