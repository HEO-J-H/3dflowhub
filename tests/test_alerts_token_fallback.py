from datetime import date, timedelta

import alerts
import core


def test_saved_expiry_prevents_false_unknown_alert(monkeypatch):
    monkeypatch.setattr(core, "CLOUD", True)
    far = str(date.today() + timedelta(days=60))
    titles = [a["title"] for a in alerts.collect({"gh_pat_expires": far}, runs=[], last_run=None)]
    assert not any("확인 불가" in t for t in titles)
    titles = [a["title"] for a in alerts.collect({}, runs=[], last_run=None)]
    assert any("확인 불가" in t for t in titles)  # 정말 모르면 여전히 알림
