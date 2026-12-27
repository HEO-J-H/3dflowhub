"""IndexNow: 새 글뿐 아니라 방금 고친 가이드와 핵심 페이지도 알린다."""
from datetime import datetime, timezone

import requests

import build_site
import guides


def test_improved_guides_and_hubs_are_sent(monkeypatch):
    now, old = datetime.now(timezone.utc).isoformat(), "2026-10-01T00:00:00+00:00"
    gs = [{"id": "fixed", "at": old, "improved_at": now}, {"id": "stale", "at": old, "improved_at": old}]
    sent = {}

    class R:
        status_code = 200
    monkeypatch.setattr(guides, "load_all", lambda: gs)
    monkeypatch.setattr(build_site, "load_posts", lambda: [])
    monkeypatch.setattr(build_site, "guide_indexed", lambda g: True)
    monkeypatch.setattr(build_site, "learn_url", lambda g: f"learn/{g['id']}/")
    monkeypatch.setattr(requests, "post", lambda url, json, **k: sent.update(json) or R())
    build_site.indexnow_submit()
    urls = sent["urlList"]
    assert any(u.endswith("/learn/fixed/") for u in urls) and not any("stale" in u for u in urls)
    assert any(u.endswith("/ai-setup/mcp/") for u in urls)
