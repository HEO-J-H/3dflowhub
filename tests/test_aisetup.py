import aisetup
import core


def test_refresh_keeps_only_described_3d_items(tmp_path, monkeypatch):
    monkeypatch.setattr(aisetup, "PATH", tmp_path / "a.json")
    monkeypatch.setattr(core, "background_ok", lambda *a: True)
    area = next(iter(aisetup.AREAS))
    c = lambda i: {"id": i, "area": area, "repo": "o/" + i, "url": "u", "stars": 1, "pushed": "", "license": "MIT", "desc": ""}
    monkeypatch.setattr(aisetup, "candidates", lambda: [c("a"), c("b"), c("c")])
    monkeypatch.setattr(aisetup, "describe", lambda p: {"a": {"what": "블렌더 조작", "need": "x", "level": "쉬움"},
                                                       "c": {"what": "저장소 안내 참고"}})  # b 는 AI가 거름, c 는 설명 없음
    assert aisetup.refresh() == 1 and [x["id"] for x in aisetup.load()] == ["a"]
