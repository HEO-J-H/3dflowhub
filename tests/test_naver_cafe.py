from datetime import datetime, timezone

import core
import naver_cafe as nc


_CFG = nc._cfg()


def test_auto_mode_approves_drafts(monkeypatch, tmp_path):
    monkeypatch.setattr(nc, "STATE_PATH", tmp_path / "cafe.json")
    monkeypatch.setattr(nc, "_cfg", lambda: {**_CFG, "auto": True})
    monkeypatch.delenv("NAVER_REFRESH_TOKEN", raising=False)
    nc.run()
    assert all(x["status"] == "approved" for x in nc.state()["queue"])


def test_drafts_and_schedule(monkeypatch, tmp_path):
    monkeypatch.setattr(nc, "STATE_PATH", tmp_path / "cafe.json")
    monkeypatch.delenv("NAVER_REFRESH_TOKEN", raising=False)
    assert "연결 전" in nc.run()
    q = nc.state()["queue"]
    assert len(q) == nc.DRAFTS_AHEAD
    assert all("3dflowhub.kr/learn/" in x["content"] and x["subject"].startswith("[3ds Max") for x in q)
    nc.refill_drafts()
    assert len(nc.state()["queue"]) == nc.DRAFTS_AHEAD  # 이미 3개면 더 만들지 않음
    mon_21 = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)   # 월 21시 KST
    tue_21 = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    mon_10 = datetime(2026, 11, 30, 1, tzinfo=timezone.utc)
    assert nc.due(mon_21) and not nc.due(tue_21) and not nc.due(mon_10)


def test_post_only_approved(monkeypatch, tmp_path):
    monkeypatch.setattr(nc, "STATE_PATH", tmp_path / "cafe.json")
    monkeypatch.setattr(nc, "_cfg", lambda: {**_CFG, "auto": False})
    for k in ("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "NAVER_REFRESH_TOKEN"):
        monkeypatch.setenv(k, "x")
    sent = []
    monkeypatch.setattr(nc, "post", lambda item: sent.append(item) or "https://cafe.naver.com/3dmaxs/1")
    mon_21 = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    assert "승인된 초안 없음" in nc.run(mon_21) and not sent
    nc.set_status(nc.state()["queue"][0]["id"], "approved")
    assert "게시 완료" in nc.run(mon_21) and len(sent) == 1
    assert nc.run(mon_21).startswith("게시 시각 아님")  # 하루 한 편
