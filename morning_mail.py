"""아침 브리핑 메일 — 한국 시간 8시 이후 첫 자동 실행에 하루 한 통 (GitHub 예약은 늦어질 수 있음).
내용: 어제 방문·검색 유입, 새 AI 3D 소식 3개, 확인할 문제, 3일 안에 할 일. AI 호출 없이 저장된 자료만 쓴다."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import core

KST = ZoneInfo("Asia/Seoul")
MAX_TRIES = 3  # 로그인 거절이 10분마다 되풀이되면 메일 계정이 잠길 수 있어 하루 3번까지만


def due(now: datetime, state: dict) -> bool:
    if now.hour < 8 or state.get("morning_sent") == now.date().isoformat():
        return False
    return state.get("mail_date") != now.date().isoformat() or state.get("mail_count", 0) < MAX_TRIES


def _news(now: datetime, n: int = 3) -> list[dict]:
    since = (now - timedelta(hours=24)).timestamp()
    out, cur = [], core.curation_state()
    for f in core.POSTS_DIR.glob("*.json"):
        p = core._load_json(f, {})
        try:
            at = datetime.fromisoformat(p["collected_at"]).timestamp()
        except (KeyError, ValueError, TypeError):
            continue
        if p.get("domain") == "AI 3D" and p.get("title_ko") and at >= since and cur.get(f.stem) != "hide":
            out.append({"title": p["title_ko"], "url": f"{core.SITE_URL}p/{f.stem}.html", "at": at})
    return sorted(out, key=lambda x: -x["at"])[:n]


def compose(now: datetime) -> tuple[str, str]:
    import manager
    perf = core._load_json(core.ROOT / "memory" / "performance.json", {})
    pages, refs = perf.get("pages") or {}, perf.get("refs_daily") or {}
    daily = pages.get("daily") or {}
    y, b = ((now.date() - timedelta(days=k)).isoformat() for k in (1, 2))
    groups = (refs.get(y) or {}).get("groups") or {}
    search = {k: v for k, v in groups.items() if "검색" in k}
    lines = [f"■ 어제 방문 {daily.get(y, '-')}회 (그제 {daily.get(b, '-')}회) · 최근 30일 {pages.get('pv_30d', '-')}회",
             f"  검색으로 온 방문 {sum(search.values())}회" + (" — " + ", ".join(f"{k} {v}" for k, v in search.items()) if search else ""), ""]
    news = _news(now)
    lines += ["■ 새 AI 3D 소식"] + ([s for x in news for s in (f"  - {x['title']}", f"    {x['url']}")] or ["  새 소식이 없어요."]) + [""]
    try:
        import alerts
        import notify
        bad = [a for a in alerts.collect(runs=notify._runs()) if a.get("level") in ("error", "warning")]
        lines += ["■ 확인할 문제"] + ([f"  - {a['title']}" for a in bad[:5]] or ["  없어요."]) + [""]
    except Exception as e:  # noqa: BLE001 — 점검이 실패해도 메일은 보내되 '문제 없음'으로 보이지 않게
        lines += ["■ 확인할 문제", f"  점검하지 못했어요 ({type(e).__name__})", ""]
    limit = (now.date() + timedelta(days=3)).isoformat()
    todo = [t for t in manager.claude_todo() if t.get("due") and t["due"] <= limit]
    lines += ["■ 3일 안에 할 일"] + ([f"  - {t['due'][5:]} {t['title']} → Claude에게 \"{t['proposal']}\"" for t in todo[:5]] or ["  없어요."])
    lines += ["", core.SITE_URL]
    return f"아침 브리핑 {now.month}/{now.day} · 어제 방문 {daily.get(y, '-')}회", "\n".join(lines)


def run(cfg: dict, state: dict, now: datetime | None = None) -> bool:
    now = now or datetime.now(KST)
    if cfg.get("email_per_day", 0) <= 0 or not due(now, state):
        return False
    today = now.date().isoformat()
    if state.get("mail_date") != today:
        state["mail_date"], state["mail_count"] = today, 0
    state["mail_count"] += 1
    if not core.send_mail(*compose(now)):
        return False
    state["morning_sent"] = today
    return True
