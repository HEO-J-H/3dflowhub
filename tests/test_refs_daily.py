import core
import monetize


def test_ref_group():
    g = monetize.ref_group
    assert g("") == "직접 접속" and g("Google") == "구글 검색" and g("www.google.co.kr") == "구글 검색"
    assert g("m.search.naver.com") == "네이버 검색" and g("cafe.naver.com/x") == "다른 사이트"
    assert g("gemini.google.com") == "AI 답변" and g("chatgpt.com") == "AI 답변" and g("www.bing.com") == "다른 검색"
    assert g("3dflowhub.kr/ai-setup") == "사이트 안 이동" and g("github.com/HEO-J-H/3dflowhub") == "다른 사이트"


def test_fetch_daily_refs(monkeypatch):
    calls = []

    class R:
        def raise_for_status(self): pass
        def json(self): return {"stats": [{"name": "", "count": 3}, {"name": "Google", "count": 2}, {"name": "3dflowhub.kr", "count": 4}, {"name": "velog.io", "count": 1}]}
    import requests
    monkeypatch.setattr(requests, "get", lambda u, params, **k: calls.append(params) or R())
    monkeypatch.setattr(monetize, "GC_TOKEN", "t")
    monkeypatch.setattr(core, "_load_json", lambda p, d: {"goatcounter_code": "x"})
    d = monetize.fetch_daily_refs({}, days=2)
    assert len(d) == 2 and calls[0]["start"].endswith("T15:00:00Z") and calls[0]["end"].endswith("T14:00:00Z")  # 한국 0시~23시대
    old, new = sorted(d)
    assert d[old]["done"] and "done" not in d[new] and d[new]["sites"] == {"velog.io": 1}
    monetize.fetch_daily_refs(d, days=2)
    assert len(calls) == 3  # 지난 날은 다시 안 받음
    assert monetize.refs_line(d[new]).startswith("밖에서 6회 (직접 접속 3 · 구글 검색 2") and "이동 4회" in monetize.refs_line(d[new])
