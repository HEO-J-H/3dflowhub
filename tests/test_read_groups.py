import monetize


def test_read_groups():
    pages = {"by_section": {"learn": 158, "(홈)": 150, "p": 106, "ai-setup": 74, "ai-made": 70, "radar": 44, "c": 65, "page": 15, "about": 5},
             "by_kind": {"guides": 99}}
    g = monetize.read_groups(pages)
    assert g["🧊 AI 3D"] == 188 and g["📚 가이드 글"] == 99 and g["🗂 가이드 목록"] == 59 and g["🗂 소식 목록"] == 80
    assert list(g)[-1] == "그 밖" and g["그 밖"] == 5
    assert sum(g.values()) == sum(pages["by_section"].values())  # 빠지거나 두 번 세지 않음
    assert monetize.read_groups({}) == {}
