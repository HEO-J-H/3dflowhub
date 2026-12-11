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
    monkeypatch.setattr(aisetup, "PINNED", [{"id": "p"}])
    assert aisetup.refresh() == 1 and [x["id"] for x in aisetup.load()] == ["a", "p"]  # 고정 항목은 뒤에 붙음


def test_license_risk():
    assert aisetup.license_risk({"license": "MIT"}) == ""
    assert "표시 없음" in aisetup.license_risk({"license": "NONE"})
    kr = lambda r: "THIS AGREEMENT DOES NOT APPLY IN THE EUROPEAN UNION, UNITED KINGDOM AND SOUTH KOREA"
    assert "한국" in aisetup.license_risk({"license": "NOASSERTION", "repo": "x/y"}, kr)
    assert "비상업" in aisetup.license_risk({"license": "OTHER", "repo": "x/y"}, lambda r: "Non-Commercial use only")


def test_license_risk_generated_assets_allowed():
    t = lambda r: "Non-Commercial Software License (With Unrestricted Commercial Use of Generated Assets)"
    assert "결과물은 상업 사용 허용" in aisetup.license_risk({"license": "OTHER", "repo": "x/y"}, t)
