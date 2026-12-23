"""
3dflowhub 수익화 학습 — 성과(조회수·유입·키워드·광고수익) 수집 → 노션 기록 → evolve 가 학습
================================================================================================
이 PC 전용 (티스토리 로그인 세션 필요):  python monetize.py
  1) 티스토리 관리 통계 API(/manage/v2/statistics/blog/*) 에서 글별 조회수, 검색 키워드, 유입 경로 수집
  2) 노션 각 글의 Views(조회수) 속성 갱신 → GitHub Actions 의 evolve 가 노션에서 읽어 '보상 신호'로 학습
  3) memory/performance.json 에 일별 스냅샷 저장 (대시보드 표시용) + 광고수익(revenue.csv)과 결합해 RPM 계산

애드센스 정책 준수: 자기 광고 클릭 유도·자동 클릭·광고 근처 버튼 배치 등은 절대 하지 않는다.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import core

PERF_PATH = core.ROOT / "memory" / "performance.json"
REVENUE_CSV = core.ROOT / "memory" / "revenue.csv"
STATS = f"https://{core.TISTORY_BLOG_NAME}.tistory.com/manage/v2/statistics/blog/"


def fetch_tistory_stats(days: int = 30) -> dict:
    """로그인된 브라우저 세션으로 티스토리 통계 JSON 수집."""
    from playwright.sync_api import sync_playwright

    import tistory_publisher as tp
    start = date.today().replace(day=1).isoformat()
    out: dict = {}
    with sync_playwright() as p:
        ctx = tp._launch(p, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(f"https://{core.TISTORY_BLOG_NAME}.tistory.com/manage/statistics/blog", wait_until="domcontentloaded")
        if "login" in page.url:
            ctx.close()
            raise SystemExit("티스토리 로그인이 필요합니다: 티스토리_로그인.bat")

        def get(path: str):
            r = ctx.request.get(STATS + path)
            return r.json().get("data", {}).get("result") if r.ok else None

        out["count"] = get("count")
        out["inflow"] = get(f"inflow?granularity=month&metric=pv&startDate={start}")
        out["keywords"] = get(f"keyword?granularity=month&metric=pv&startDate={start}") or []
        # 글별 누적 조회수: 최근 N일 일간 topEntry 를 합산 (월 단위는 이번 달만 집계되므로)
        views: dict[str, dict] = {}
        for i in range(days):
            day = (date.today() - timedelta(days=i)).isoformat()
            for e in get(f"topEntry?metric=pv&startDate={day}&granularity=day") or []:
                if not isinstance(e, dict) or not e.get("permalink"):
                    continue
                v = views.setdefault(e["permalink"], {"title": e.get("title", ""), "created": e.get("created", ""),
                                                      "views": 0})
                v["views"] += e.get("count", 0)
        out["posts"] = views
        ctx.close()
    return out


def revenue_summary() -> dict:
    if not REVENUE_CSV.exists():
        return {"total": 0.0, "last30": 0.0}
    rev = pd.read_csv(REVENUE_CSV, parse_dates=["date"])
    recent = rev[rev["date"] >= pd.Timestamp(date.today() - timedelta(days=30))]
    return {"total": float(rev["revenue"].sum()), "last30": float(recent["revenue"].sum())}


def sync_views_to_notion(posts: dict) -> int:
    """노션 페이지(TistoryURL 일치)의 Views 속성 갱신."""
    client = core._notion()
    if client is None:
        return 0
    n = 0
    for url, info in posts.items():
        res = core._query_db(client, {"page_size": 1, "filter": {"property": "TistoryURL", "url": {"equals": url}}})
        for p in res.get("results", []):
            client.pages.update(page_id=p["id"], properties={"Views": {"number": info["views"]}})
            n += 1
    return n


GC_TOKEN = os.getenv("GOATCOUNTER_TOKEN", "")


def fetch_pages_stats(days: int = 30) -> dict | None:
    """GitHub Pages 방문 통계 (GoatCounter API). 설정이 없으면 None. CI 에서도 동작 (로그인 불필요)."""
    import requests
    code = (core._load_json(core.CONFIG_PATH, {}).get("goatcounter_code") or "").strip()
    if not (code and GC_TOKEN):
        return None
    api = f"https://{code}.goatcounter.com/api/v0"
    h = {"Authorization": f"Bearer {GC_TOKEN}", "Content-Type": "application/json"}
    start = f"{date.today() - timedelta(days=days)}T00:00:00Z"  # RFC3339

    def get(path: str, **params) -> dict:
        r = requests.get(f"{api}{path}", params={"start": start, **params}, headers=h, timeout=20)
        r.raise_for_status()  # 401/429/5xx 를 0건으로 오인해 기존 통계를 덮어쓰지 않도록
        return r.json()

    total = get("/stats/total")
    refs = get("/stats/toprefs", limit=10)
    posts, rows, exclude = {}, [], []
    for _ in range(20):  # hits 는 한 번에 최대 100개 → 'more' 동안 이어받기 (최대 2,000 경로)
        page = get("/stats/hits", limit=100, **({"exclude_paths": ",".join(map(str, exclude))} if exclude else {}))
        batch = page.get("hits") or []
        rows += batch
        exclude += [r.get("path_id") for r in batch if r.get("path_id") is not None]
        if not page.get("more") or not batch:
            break
    reports = [{"path": r.get("path", ""), "title": r.get("title", ""), "count": int(r.get("count", 0))}
               for r in rows if str(r.get("path", "")).lstrip("/").startswith("report/")]
    if reports:  # 사이트 '오류 제보' 창에서 보낸 것 — selfheal 이 현황판 할 일로 올림
        core._save_json(core.ROOT / "memory" / "reports.json", {"at": datetime.now().isoformat(timespec="seconds"),
                                                                 "items": reports})
    fb: dict[str, dict] = {}
    for r in rows:  # 👍👎 — 'fb/up/<경로>' 이벤트를 페이지별로 합침 (qa.feedback_targets 가 씀)
        m = re.match(r"/?fb/(up|down)(/.*)$", str(r.get("path", "")))
        if m:
            d = fb.setdefault(m.group(2), {"up": 0, "down": 0, "title": r.get("title", "")})
            d[m.group(1)] += int(r.get("count", 0))
    if fb:
        core._save_json(core.ROOT / "memory" / "feedback.json", {"at": datetime.now().isoformat(timespec="seconds"), "pages": fb})
    rows = [r for r in rows if not str(r.get("path", "")).lstrip("/").startswith(("report/", "fb/"))]
    learn: dict[str, dict] = {}
    by_kind = {"news": 0, "guides": 0, "roundups": 0, "other": 0}  # 콘텐츠 종류별 조회수 (자동 모드 배분 판단용)
    by_section: dict[str, int] = {}
    other_top: list[dict] = []
    for row in rows:
        path, n = row.get("path", ""), int(row.get("count", 0))
        m = re.search(r"/p/([^/]+)\.html$", path)
        g = re.search(r"/learn/([^/]+)/?$", path)
        if m:
            posts[m.group(1)] = {"title": row.get("title", ""), "views": n}
            by_kind["news"] += n
        elif g:
            learn[g.group(1)] = {"title": row.get("title", ""), "views": n}
            by_kind["guides"] += n
        elif "/guide/" in path:
            by_kind["roundups"] += n
        else:
            by_kind["other"] += n
        sec = path.strip("/").split("/")[0] or "(홈)"  # 구역별(learn·fix·ai-setup·showcase …) — '기타'가 무엇인지 보이게 (2026-12-08)
        by_section[sec] = by_section.get(sec, 0) + n
        if not (m or g):
            other_top.append({"path": path, "title": row.get("title", ""), "views": n})
    daily = {str(d.get("day", ""))[:10]: int(d.get("daily", 0)) for d in total.get("stats") or [] if d.get("day")}
    return {"at": datetime.now().isoformat(timespec="seconds"), "pv_30d": int(total.get("total", 0)),
            "daily": daily,  # 날짜별 조회수 (현황판 수집 추이 차트에 함께 표시)
            "posts": posts, "learn": learn, "by_kind": by_kind,
            "by_section": dict(sorted(by_section.items(), key=lambda kv: -kv[1])),
            "other_top": sorted(other_top, key=lambda x: -x["views"])[:20],
            "refs": [(r.get("name") or "(직접)", r.get("count", 0)) for r in refs.get("stats", [])]}


REF_GROUPS = [("AI 답변", r"chatgpt|openai|perplexity|gemini|claude\.ai|copilot"), ("네이버 검색", r"search\.naver"),
              ("구글 검색", r"^google$|(^|//|\.)google\.[a-z.]+(/|$)"), ("다른 검색", r"bing|duckduckgo|search\.daum|search\.brave|yahoo|zum\.com|yandex|ecosia"),
              ("사이트 안 이동", r"^(https?://)?((www\.)?3dflowhub\.kr|heo-j-h\.github\.io/3dflowhub)")]
SEARCH_GROUPS = ("구글 검색", "네이버 검색", "다른 검색", "AI 답변")


def ref_group(name: str) -> str:
    if not name or name == "(직접)":
        return "직접 접속"
    return next((g for g, rx in REF_GROUPS if re.search(rx, name, re.I)), "다른 사이트")


def fetch_daily_refs(old: dict, days: int = 7, keep: int = 120) -> dict:
    """하루 단위 유입 경로 {날짜(한국): {groups: {구글 검색: n…}, sites: {다른 사이트 이름: n}, done}} (12/23 사장님 요청).
    오늘은 매번 새로, 지난 날은 하루가 끝난 뒤 한 번만 받아 확정. 하루라도 실패하면 그날은 전 값을 두고 다음에 다시."""
    import time
    import requests
    code = (core._load_json(core.CONFIG_PATH, {}).get("goatcounter_code") or "").strip()
    out = dict(old or {})
    if not (code and GC_TOKEN):
        return out
    now = datetime.now(ZoneInfo("Asia/Seoul"))
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for i in range(days):
        d0 = today - timedelta(days=i)
        key = d0.strftime("%Y-%m-%d")
        if (out.get(key) or {}).get("done"):
            continue
        fmt = lambda t: t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            r = requests.get(f"https://{code}.goatcounter.com/api/v0/stats/toprefs", timeout=20,
                             params={"start": fmt(d0), "end": fmt(d0 + timedelta(hours=23)), "limit": 100},  # 끝 시각도 포함해 세므로 23시까지
                             headers={"Authorization": f"Bearer {GC_TOKEN}", "Content-Type": "application/json"})
            r.raise_for_status()
            rows = r.json().get("stats") or []
        except (requests.RequestException, ValueError) as e:
            core.log.info("하루 유입 경로 못 받음 %s: %s", key, str(e)[:120])
            break
        groups: dict[str, int] = {}
        sites: dict[str, int] = {}
        for x in rows:
            name, n = str(x.get("name") or ""), int(x.get("count", 0))
            g = ref_group(name)
            groups[g] = groups.get(g, 0) + n
            if g == "다른 사이트":
                sites[name[:80]] = sites.get(name[:80], 0) + n
        out[key] = {"groups": groups, "sites": sites, **({"done": True} if i else {})}
        time.sleep(0.3)  # GoatCounter 는 초당 4회까지
    return {k: out[k] for k in sorted(out)[-keep:]}


def refs_line(day: dict | None) -> str:
    """'밖에서 20회 — 직접 접속 18 · 구글 검색 1 …' (사이트 안 이동은 따로)."""
    g = dict((day or {}).get("groups") or {})
    if not g:
        return ""
    inner = g.pop("사이트 안 이동", 0)
    parts = " · ".join(f"{k} {v}" for k, v in sorted(g.items(), key=lambda kv: -kv[1]))
    return f"밖에서 {sum(g.values())}회" + (f" ({parts})" if parts else "") + f" · 사이트 안 이동 {inner}회"


READ_GROUPS = {"🧊 AI 3D": ("ai-3d", "ai-setup", "ai-made", "radar"), "🏠 홈": ("(홈)",), "📰 소식 글": ("p",), "🗂 소식 목록": ("c", "page"),
               "🏆 공모전·게임 잼": ("events",), "⚖️ 툴 비교": ("compare",), "🧭 도구별 정리": ("guide",), "🛠 오류 해결": ("fix",)}


def read_groups(pages: dict) -> dict[str, int]:
    """'무엇이 읽히나' — 주소 구역을 사이트 메뉴 이름으로 묶음 (12/23: '홈·기타' 하나가 73%라 아무것도 안 보였음). 합계는 구역 합계와 같음."""
    sec = dict(pages.get("by_section") or {})
    if not sec:
        return {}
    learn = sec.pop("learn", 0)
    body = min(learn, (pages.get("by_kind") or {}).get("guides", 0))
    out = {"📚 가이드 글": body, "🗂 가이드 목록": learn - body}
    for name, keys in READ_GROUPS.items():
        out[name] = sum(sec.pop(k, 0) for k in keys)
    out = dict(sorted(((k, v) for k, v in out.items() if v), key=lambda kv: -kv[1]))
    if sum(sec.values()):
        out["그 밖"] = sum(sec.values())
    return out


def sync_pages_views_to_notion() -> int:
    """GitHub Pages 조회수를 티스토리 조회수와 합쳐 노션 Views 로 기록."""
    client = core._notion()
    if client is None:
        return 0
    perf = core._load_json(PERF_PATH, {})
    tistory_by_title = {v["title"]: v["views"] for v in (perf.get("latest") or {}).get("posts", {}).values()}
    n = 0
    for f in core.POSTS_DIR.glob("*.json"):
        p = core._load_json(f, {})
        pv = (perf.get("pages") or {}).get("posts", {}).get(f.stem, {}).get("views", 0)
        if p.get("notion_id") and pv:
            total = pv + tistory_by_title.get(p.get("title_ko", ""), 0)
            client.pages.update(page_id=p["notion_id"], properties={"Views": {"number": total}})
            n += 1
    return n


def collect_pages() -> dict | None:
    """GitHub Pages 성과만 수집 (CI 의 evolve 단계에서 호출)."""
    stats = fetch_pages_stats()
    if stats is None:
        return None
    perf = core._load_json(PERF_PATH, {"snapshots": []})
    perf["pages"] = stats
    perf["refs_daily"] = fetch_daily_refs(perf.get("refs_daily") or {})
    perf["pages_snapshots"] = (perf.get("pages_snapshots", []) + [{"at": stats["at"], "pv_30d": stats["pv_30d"]}])[-120:]
    core._save_json(PERF_PATH, perf)
    stats["notion_updated"] = sync_pages_views_to_notion()
    return stats


def collect() -> dict:
    try:
        collect_pages()
    except Exception as e:  # GoatCounter 미설정·오류여도 티스토리 수집은 계속
        print("Pages 통계 수집 실패:", str(e)[:150])
    stats = fetch_tistory_stats()
    pv30 = sum(p["views"] for p in stats["posts"].values())
    rev = revenue_summary()
    snapshot = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "pv_total": (stats.get("count") or {}).get("pv", {}).get("total", 0),
        "pv_30d_posts": pv30,
        "revenue_30d": rev["last30"],
        "rpm_30d": round(rev["last30"] / pv30 * 1000, 1) if pv30 else 0.0,  # 1,000뷰당 수익
        "inflow": stats.get("inflow"),
        "keywords": stats.get("keywords")[:30],
        "posts": stats["posts"],
    }
    perf = core._load_json(PERF_PATH, {"snapshots": []})
    perf["latest"] = snapshot
    perf["snapshots"] = (perf["snapshots"] + [{k: snapshot[k] for k in ("at", "pv_total", "pv_30d_posts",
                                                                     "revenue_30d", "rpm_30d")}])[-120:]
    core._save_json(PERF_PATH, perf)
    snapshot["notion_updated"] = sync_views_to_notion(stats["posts"])
    return snapshot


if __name__ == "__main__":
    s = collect()
    print(json.dumps({k: s[k] for k in ("pv_total", "pv_30d_posts", "revenue_30d", "rpm_30d", "notion_updated")},
                     ensure_ascii=False))
