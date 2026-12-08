import linkcheck


def test_dead_after_two_fails_and_recovers(tmp_path, monkeypatch):
    monkeypatch.setattr(linkcheck, "PATH", tmp_path / "lc.json")
    monkeypatch.setattr(linkcheck, "urls", lambda: ["https://a", "https://b"])
    up = {"https://a": False, "https://b": True}
    linkcheck.run(check=lambda u: up[u])
    assert linkcheck.dead() == set()  # 한 번 실패는 아직 살림
    linkcheck.run(check=lambda u: up[u])
    assert linkcheck.dead() == {"https://a"}
    assert linkcheck.keep([{"url": "https://a"}, {"url": "https://b"}]) == [{"url": "https://b"}]
    up["https://a"] = True
    linkcheck.run(check=lambda u: up[u])
    assert linkcheck.dead() == set()  # 다시 열리면 돌아옴
