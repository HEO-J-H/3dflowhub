from pathlib import Path


def test_tabs_come_first():
    """할 일·알림이 탭보다 위에 쌓이면 탭을 찾으려고 스크롤하게 됨 (12/23 사장님)."""
    s = (Path(__file__).parent.parent / "app.py").read_text(encoding="utf-8")
    tabs = s.index("t_home, t_do, t_seo, t_ai, t_cfg = st.tabs(")
    for call in ("    do_now_box(todo_items", "    show_alerts(alert_items)", "    claude_box(ask_items)"):
        assert s.index(call) > tabs
    assert "position:sticky;top:60px" in s
