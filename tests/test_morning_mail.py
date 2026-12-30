from datetime import datetime

import core
import morning_mail as mm

AT8 = datetime(2026, 12, 31, 8, 5, tzinfo=mm.KST)


def test_once_a_day_after_8_and_stops_after_3_failures(monkeypatch):
    sent, ok = [], [False]
    monkeypatch.setattr(mm, "compose", lambda now: ("S", "B"))
    monkeypatch.setattr(core, "send_mail", lambda s, b: (sent.append(s), ok[0])[1])
    cfg, st = {"email_per_day": 1}, {"mail_date": "2026-12-30", "mail_count": 1}
    assert not mm.run(cfg, st, AT8.replace(hour=7)) and not sent
    assert not mm.run({"email_per_day": 0}, st, AT8) and not sent
    for _ in range(5):
        assert not mm.run(cfg, st, AT8)
    assert len(sent) == mm.MAX_TRIES  # 로그인 실패를 되풀이하지 않음
    ok[0] = True
    nxt = AT8.replace(year=2027, month=1, day=1)
    assert mm.run(cfg, st, nxt) and not mm.run(cfg, st, nxt)


def test_compose_from_saved_data(monkeypatch):
    import alerts
    monkeypatch.setattr(alerts, "collect", lambda *a, **k: 1 / 0)
    import notify
    monkeypatch.setattr(notify, "_runs", lambda: [])
    subject, body = mm.compose(AT8)
    assert "12/31" in subject and "어제 방문" in body and "점검하지 못했어요" in body and "3일 안에 할 일" in body
