

def test_ai_setup_re():
    import core
    assert core.AI_SETUP_RE.search("Blender MCP 1.4 released")
    assert core.AI_SETUP_RE.search("Autodesk adds agentic AI to Maya")
    assert not core.AI_SETUP_RE.search("Blender 5.1 released with new Cycles features")
