from datetime import date, timedelta

import alerts


def _keys(cfg):
    return {a["key"]: a for a in alerts.collect(cfg, [], {}, None)}


def test_domain_and_adsense_alerts():
    a = _keys({"domain_expires": "2099-01-01", "adsense_reapply_after": "2099-01-01"})
    assert a["domain"]["level"] == "info" and a["adsense"]["level"] == "info"
    b = _keys({"domain_expires": "2000-01-01", "adsense_reapply_after": "2000-01-01"})
    assert b["domain"]["level"] == "error" and b["adsense"]["level"] == "warning"
    assert "adsense" not in _keys({"adsense_reapply_after": "2000-01-01", "adsense_reapplied": True})
    assert "adsense" not in _keys({"adsense_reapply_after": str(date.today() + timedelta(days=1)), "adsense_reapplied": True})
