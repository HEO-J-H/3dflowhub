import json

import core
import showcase


def test_collect_auto_keeps_only_noted_items(tmp_path, monkeypatch):
    monkeypatch.setattr(showcase, "AUTO_PATH", tmp_path / "auto.json")
    a = {"id": "sf-1", "kind": "sketchfab", "title": "Robot", "artist": "Kim", "artist_url": "", "url": "u",
         "embed": "https://sketchfab.com/models/1/embed", "thumb": "", "info": "hard surface"}
    b = {**a, "id": "yt-2", "kind": "youtube", "artist": ""}  # 작가 이름 없으면 제외
    c = {**a, "id": "sf-3"}  # 해설 없으면 제외
    monkeypatch.setattr(showcase, "_sketchfab", lambda n=6: [a, c])
    monkeypatch.setattr(showcase, "_github_web", lambda: [])
    monkeypatch.setattr(showcase, "_youtube", lambda week: [b])
    monkeypatch.setattr(core, "llm", lambda *x, **k: json.dumps({"notes": {"sf-1": "베벨 처리를 보세요", "yt-2": "x"}}))
    monkeypatch.setattr(showcase, "PINNED", [])  # 고정 작품은 따로 붙음
    assert showcase.collect_auto() == 1
    items = showcase.auto_items()
    assert [i["id"] for i in items] == ["sf-1"] and items[0]["note"] == "베벨 처리를 보세요"
    assert showcase.collect_auto() == 0  # 이미 있는 작품은 다시 넣지 않음


def test_showcase_page_noindex_until_enough(tmp_path, monkeypatch):
    import build_site
    monkeypatch.setattr(showcase, "AUTO_PATH", tmp_path / "auto.json")
    monkeypatch.setattr(showcase, "PATH", tmp_path / "sc.json")
    monkeypatch.setattr(build_site, "OUT", tmp_path)
    build_site.build_showcase()
    assert "noindex" in (tmp_path / "showcase" / "index.html").read_text(encoding="utf-8")
    item = {"id": "sf-x", "kind": "sketchfab", "title": "T", "artist": "A", "artist_url": "", "url": "https://s/x",
            "embed": "https://sketchfab.com/models/x/embed", "thumb": "", "note": "볼 포인트"}
    core._save_json(showcase.AUTO_PATH, {"items": [{**item, "id": f"sf-{n}"} for n in range(showcase.INDEX_MIN)]})
    build_site.build_showcase()
    html = (tmp_path / "showcase" / "index.html").read_text(encoding="utf-8")
    assert "noindex" not in html and "data-embed=" in html and "<iframe" not in html.split("<script>")[0]


def test_check_alive_drops_after_two_fails():
    a = {"id": "a", "url": "dead"}
    b = {"id": "b", "url": "ok"}
    chk = lambda u: u == "ok"
    once = showcase.check_alive([a, b], chk)
    assert [i["id"] for i in once] == ["a", "b"] and once[0]["fails"] == 1  # 하루 실패는 유지
    assert [i["id"] for i in showcase.check_alive(once, chk)] == ["b"]  # 이틀 연속 실패면 내림


def test_idea_marks_license():
    assert showcase._idea({"license": "mit"}, "x").startswith("[코드 적용 가능")
    assert showcase._idea({"license": "noassertion"}, "x").startswith("[글감·링크만")
    assert showcase._idea({"license": "mit"}, "") == ""


def test_not_demo_filters_video_and_social():
    assert showcase._not_demo("https://www.youtube.com/watch?v=1")
    assert showcase._not_demo("https://m.youtube.com/@x")
    assert not showcase._not_demo("https://koerye.github.io/foliage/")  # github.io 데모는 통과
    assert not showcase._not_demo("https://notyoutube.com/")


def test_preview_image_skips_repo_card_and_badges(monkeypatch):
    import requests

    class R:
        def __init__(self, text, ok=True):
            self.text, self.ok = text, ok
    pages = {"https://demo": '<meta property="og:image" content="https://opengraph.githubassets.com/1/a/b">',
             "https://api.github.com/repos/a/b/readme": "![b](https://img.shields.io/x.svg) ![shot](docs/shot.png)"}
    monkeypatch.setattr(requests, "get", lambda u, **k: R(pages.get(u, "")))
    assert showcase._preview_image("https://demo", "a/b") == "https://raw.githubusercontent.com/a/b/HEAD/docs/shot.png"
