"""네이버 카페(3dmaxs) 자동 게시 — 네이버 공식 '카페 글쓰기 API' 사용 (브라우저 자동 조작 아님).

흐름
  1. 3ds Max 기초 가이드에서 아직 안 올린 것을 골라 카페용 짧은 소개 글 초안을 만든다 (AI 사용 없음).
     사이트 글을 통째로 복사하지 않고 요약·핵심 단계 3개·원문 링크만 → 중복 콘텐츠 방지.
  2. 정해진 요일·시각(기본 월·수·금 20시 KST)에 한 편씩 올린다. 같은 가이드는 다시 올리지 않는다.
  3. 처음에는 '승인 모드'(config cafe_auto=false): 현황판 홍보 탭에서 사장님이 승인한 초안만 올린다.

필요한 GitHub Secrets (사장님이 등록 — 채팅에 붙이지 말 것)
  NAVER_CLIENT_ID, NAVER_CLIENT_SECRET : developers.naver.com 애플리케이션 (네이버 로그인 + 카페 권한)
  NAVER_REFRESH_TOKEN                  : `python naver_cafe.py --auth` 를 이 PC 에서 실행해 받은 값

설정(config.json): cafe_club_id(10475888=3dmaxs), cafe_menu_id(97='초보 3DS MAX'), cafe_auto, cafe_days(0=월…6=일), cafe_hour
"""
from __future__ import annotations

import html
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

import requests

import core

KST = timezone(timedelta(hours=9))
STATE_PATH = core.ROOT / "memory" / "cafe.json"
SITE = "https://3dflowhub.kr"
DRAFTS_AHEAD = 3


def _cfg() -> dict:
    c = core.load_config()
    return {"club": str(c.get("cafe_club_id", "10475888")), "menu": str(c.get("cafe_menu_id", "97")),
            "auto": bool(c.get("cafe_auto", False)), "days": c.get("cafe_days", [0, 2, 4]),
            "hour": int(c.get("cafe_hour", 20)), "tool": c.get("cafe_tool", "3ds Max")}


def state() -> dict:
    return core._load_json(STATE_PATH, {"queue": []})


def _save(s: dict) -> None:
    # 상태(승인·게시)가 바뀌는 파일 — 병합하면 원격 우선 규칙 때문에 바뀐 상태가 되돌아감 → 'at' 이 최신인 쪽 하나를 씀 (core.SNAPSHOT_FILES)
    s["at"] = datetime.now(timezone.utc).isoformat()
    core._save_json(STATE_PATH, s)


def enabled() -> bool:
    return all(os.getenv(k) for k in ("NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET", "NAVER_REFRESH_TOKEN"))


# ── 초안 ────────────────────────────────────────────────────────────
def draft_for(g: dict) -> dict:
    """가이드 → 카페 글 (제목·본문 HTML). 사이트 글 전체가 아니라 요약 + 단계 3개 + 링크."""
    import build_site
    url = f"{SITE}/{build_site.learn_url(g)}?utm_source=naver_cafe&utm_medium=community&utm_campaign=3dmaxs"
    steps = [s.split(". ", 1)[-1] if s[:3].strip(". ").isdigit() else s for s in (g.get("steps") or [])][:3]
    head = g["title"].split(" — ")[0]
    subject = f"[{g['tool']} 기초] {head} — {g['title'].split(' — ', 1)[-1]}" if " — " in g["title"] else f"[{g['tool']} 기초] {head}"
    body = [f"<p>{html.escape(g.get('summary', ''))}</p>"]
    if g.get("when"):
        body.append("<p><b>이럴 때 씁니다</b><br>" + "<br>".join("· " + html.escape(w) for w in g["when"][:3]) + "</p>")
    if steps:
        body.append("<p><b>따라 하기 (핵심 3단계)</b><br>" + "<br>".join(f"{i}. {html.escape(s)}" for i, s in enumerate(steps, 1)) + "</p>")
    tip = next((m for m in g.get("mistakes") or [] if "→" in m), "")
    if tip:  # 실무 팁 한 줄 — 자주 하는 실수와 해결
        a, b = [x.strip() for x in tip.split("→", 1)]
        body.append(f"<p><b>💡 실무 팁</b><br>{html.escape(a)} → {html.escape(b)}</p>")
    vid = (g.get("videos") or [None])[0]
    body.append(f'<p>옵션 전체 설명·응용 예제{"·영상" if vid else ""}·자주 하는 실수는 여기 정리해 두었어요.<br>'
                f'<a href="{url}">{html.escape(head)} 가이드 전체 보기</a></p>')
    try:  # 처음 배우는 사람을 위한 로드맵으로 — 카페(네이버 검색) → 사이트 입구 (2026-12-07)
        import roadmaps
        rm = next((x for x in roadmaps.load_all() if x.get("tool") == g["tool"]), None)
        if rm:
            body.append(f'<p>{html.escape(g["tool"])}를 처음부터 배운다면: <a href="{SITE}/learn/roadmap/{rm["id"]}/?utm_source=naver_cafe">{html.escape(g["tool"])} 독학 로드맵 (4주 순서)</a></p>')
    except Exception:  # noqa: BLE001
        pass
    body.append(f"<p>여러분은 {html.escape(head)} 어떤 작업에 주로 쓰세요? 막혔던 경험이나 나만의 팁을 댓글로 나눠 주세요 🙂</p>")
    body.append("<p style=\"color:#888\">3dflowhub — 3D 툴 기초부터 최신 소식까지 한국어로 정리하는 곳 (https://3dflowhub.kr)</p>")
    return {"id": g["id"], "subject": subject[:100], "content": "".join(body), "url": url}


def refill_drafts() -> int:
    """대기 초안이 DRAFTS_AHEAD 개보다 적으면 아직 안 올린 가이드로 채움 (영상 있고 단계가 충분한 것부터)."""
    import guides
    c, s = _cfg(), state()
    used = {x["id"] for x in s["queue"]}
    waiting = [x for x in s["queue"] if x["status"] in ("draft", "approved")]
    cands = [g for g in guides.load_all() if g.get("tool") == c["tool"] and g["id"] not in used
             and not lost_chars(json.dumps(g, ensure_ascii=False))  # 간체가 섞인 가이드는 카페 글로 만들지 않음
             and len(g.get("steps") or []) >= 3 and g.get("summary")]
    cands.sort(key=lambda g: (not g.get("videos"), not g.get("reviewed"), g.get("at", "")))
    added = 0
    for g in cands[:max(0, DRAFTS_AHEAD - len(waiting))]:
        s["queue"].append({**draft_for(g), "status": "approved" if c["auto"] else "draft",
                           "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        added += 1
    if added:
        _save(s)
    return added


# 주간 특집 (2026-12-01 카페 살리기): 화요일 = 이번 주 3D 소식 요약, 목요일 = 마감 임박 공모전 — 기초 가이드(월·수·금)와 겹치지 않게
WEEKLY = {1: "news", 3: "events"}


def weekly_item(kind: str, now: datetime | None = None) -> dict | None:
    """3dflowhub 가 이미 모은 데이터로 카페 글을 만듦 (AI 안 씀)."""
    k = (now or datetime.now(timezone.utc)).astimezone(KST)
    day = k.strftime("%Y-%m-%d")
    menu = str(core.load_config().get("cafe_weekly_menu", "51"))  # 자유게시판
    utm = "?utm_source=naver_cafe&utm_medium=community&utm_campaign=3dmaxs_weekly"
    if kind == "news":
        import build_site
        since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        ps = [p for p in build_site.load_posts() if (p.get("collected_at") or "") >= since and not build_site.is_thin(p)]
        ps.sort(key=lambda p: (not p.get("pick"), p.get("domain") != "3D DCC"))
        ps = ps[:6]
        if len(ps) < 3:
            return None
        rows = "".join(f"<p><b>{html.escape(p['title_ko'])}</b><br>{html.escape((p.get('summary') or '')[:120])}<br>"
                       f'<a href="{SITE}/p/{p["id"]}.html{utm}">자세히 보기</a></p>' for p in ps)
        return {"id": f"weekly-news-{day}", "kind": kind, "menu": menu,
                "subject": f"[이번 주 3D 소식] {k:%m월 %d일} — {ps[0]['title_ko'][:30]} 외 {len(ps) - 1}건",
                "content": "<p>이번 주 3D·게임엔진·AI 3D 소식 중 실무에 도움이 될 만한 것만 골랐어요.</p>" + rows
                           + f'<p>지난 소식 전체: <a href="{SITE}/weekly/{utm}">3dflowhub 주간 요약</a></p>'}
    if kind == "events":
        import events
        today = k.date()
        xs = [x for x in events.load_all() if 0 <= (datetime.fromisoformat(x["deadline"]).date() - today).days <= 21][:8]
        if len(xs) < 2:
            return None
        rows = "".join(f"<p><b>D-{(datetime.fromisoformat(x['deadline']).date() - today).days} · {html.escape(x['title'])}</b><br>"
                       f"{html.escape(x['kind'])} · 마감 {x['deadline'][5:].replace('-', '/')}"
                       + (f" · {html.escape(x['prize'])}" if x.get("prize") else "")
                       + f'<br><a href="{html.escape(x["url"])}">공모 안내 보기</a></p>' for x in xs)
        return {"id": f"weekly-events-{day}", "kind": kind, "menu": menu,
                "subject": f"[마감 임박 공모전·게임 잼] {k:%m월 %d일} 기준 {len(xs)}건",
                "content": "<p>3D·영상·게임 관련 공모전과 게임 잼 중 3주 안에 마감되는 것들이에요. 포트폴리오 만들 기회로 써 보세요.</p>" + rows
                           + f'<p>전체 일정: <a href="{SITE}/events/{utm}">3dflowhub 공모전·게임 잼</a></p>'}
    return None


def set_status(item_id: str, status: str) -> None:
    s = state()
    for x in s["queue"]:
        if x["id"] == item_id:
            x["status"] = status
    _save(s)


# ── 게시 ────────────────────────────────────────────────────────────
def access_token() -> str:
    r = requests.post("https://nid.naver.com/oauth2.0/token", timeout=20, params={
        "grant_type": "refresh_token", "client_id": os.environ["NAVER_CLIENT_ID"].strip().strip('"'),
        "client_secret": os.environ["NAVER_CLIENT_SECRET"].strip().strip('"'),
        "refresh_token": os.environ["NAVER_REFRESH_TOKEN"].strip().strip('"')})
    tok = r.json().get("access_token")
    if not tok:
        raise RuntimeError(f"네이버 토큰 갱신 실패: {r.json().get('error_description') or r.text[:120]}")
    return tok


def _ms949(t: str) -> str:
    """MS949(CP949)로 표현할 수 없는 글자(이모지 등)를 뺌."""
    t = t.replace("—", "-").replace("–", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    return "".join(ch for ch in t if _cp949_ok(ch))


def lost_chars(t: str) -> str:
    """카페(MS949)에서 사라질 한자 — 중국어 간체 등. 이모지는 빠져도 뜻이 안 깨지므로 셈하지 않음 (2026-12-08)."""
    return "".join(ch for ch in t if "㐀" <= ch <= "鿿" and not _cp949_ok(ch))


def _cp949_ok(ch: str) -> bool:
    try:
        ch.encode("cp949")
        return True
    except UnicodeEncodeError:
        return False


def _cafe_html(t: str) -> str:
    """카페 API 가 받는 형태로: <p> 문단만 남기고 다른 태그(<b>·<br>·<a>)는 뺌 — 태그가 있으면 999 (2026-12-05 2차 시험:
    HTML 뺀 글만 성공, 짧은 <p> 글은 성공). 링크는 주소 글자로 남기면 카페가 자동으로 링크로 바꿈. <br> 은 문단 나눔으로."""
    import re as _re
    t = _re.sub(r"<br\s*/?>", "</p><p>", t)
    t = _re.sub(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', lambda m: f"{m.group(2)} {m.group(1)}", t)
    t = _re.sub(r"<(?!/?p>)[^>]+>", "", t)          # <p>, </p> 말고 모든 태그 제거
    t = _re.sub(r"<p>\s*</p>", "", t)
    return t


def post(item: dict) -> str:
    """카페 글쓰기 API — 제목·본문은 UTF-8 로 URL 인코딩해서 보내야 한글이 깨지지 않음 (네이버 문서)."""
    c = _cfg()
    # 인코딩 (2026-11-30 시험 A 로 확인): 네이버 자바 예제처럼 UTF-8 '이중' 인코딩, 공백은 + (quote_plus 두 번), 폼 방식
    # (폼+한 번=깨짐, quote 두 번·multipart=깨짐/999 — 시험 글 A 만 한글 정상)
    from urllib.parse import quote_plus
    data = ("subject=" + quote_plus(quote_plus(_ms949(item["subject"])))
            + "&content=" + quote_plus(quote_plus(_cafe_html(_ms949(item["content"])))))
    r = requests.post(f"https://openapi.naver.com/v1/cafe/{c['club']}/menu/{item.get('menu') or c['menu']}/articles", data=data, timeout=30,
                      headers={"Authorization": f"Bearer {access_token()}",
                               "Content-Type": "application/x-www-form-urlencoded"})
    if not r.ok:
        raise RuntimeError(f"카페 게시 실패 {r.status_code}: {r.text[:200]}")
    res = (r.json().get("message") or {}).get("result") or {}
    return res.get("articleUrl") or f"https://cafe.naver.com/{c['club']}/{res.get('articleId', '')}"


def due(now: datetime | None = None) -> bool:
    """정해진 요일·시각이 지났고, 오늘 아직 안 올렸으면 True."""
    c = _cfg()
    k = (now or datetime.now(timezone.utc)).astimezone(KST)
    if (k.weekday() not in c["days"] and k.weekday() not in WEEKLY) or k.hour < c["hour"]:
        return False
    today = k.strftime("%Y-%m-%d")
    return not any(str(x.get("posted_at", "")).startswith(today) for x in state()["queue"])


def run(now: datetime | None = None) -> str:
    """자동 실행(evolve)에서 매번 호출 — 초안 채우기 + 때가 되면 승인된 것 한 편 게시."""
    added = refill_drafts()
    if _cfg()["auto"]:  # 자동 모드: 남아 있던 승인 대기 초안도 바로 승인 (사장님 요청 2026-11-30)
        s = state()
        if any(x["status"] == "draft" for x in s["queue"]):
            for x in s["queue"]:
                if x["status"] == "draft":
                    x["status"] = "approved"
            _save(s)
    if core.load_config().get("cafe_paused"):  # 한글 깨짐 원인을 찾을 때까지 게시 멈춤 (2026-11-30)
        return "게시 멈춤 (cafe_paused)"
    if not enabled():
        return f"카페 연결 전 (초안 {added}개 추가) — NAVER_* Secrets 등록 필요"
    if not due(now):
        return f"게시 시각 아님 (초안 {added}개 추가)"
    s = state()
    # (11/30 인코딩 실험용 '실패분 되돌리기'는 실패→되돌림이 매 실행 반복돼 무한 재시도가 되어 제거, 2026-12-05)
    wd = (now or datetime.now(timezone.utc)).astimezone(KST).weekday()
    if wd in WEEKLY:
        w = weekly_item(WEEKLY[wd], now)
        if not w:
            return "특집 글 재료 부족 — 오늘은 건너뜀"
        old = next((x for x in s["queue"] if x["id"] == w["id"]), None)
        item = old or {**w, "status": "approved", "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if not old:
            s["queue"].append(item)
        if item["status"] != "approved":
            return "특집 글 이미 처리됨"
    else:
        for x in s["queue"]:  # 간체 등이 섞여 글자가 빠질 초안은 보류하고 알림 (사람이 손본 뒤 다시 승인)
            if x["status"] == "approved" and not x.get("kind") and lost_chars(x["subject"] + x["content"]):
                x["status"] = "held"
                core.send_mail(f"카페 글 보류: {x['subject'][:40]}", f"카페에서 표시되지 않는 글자({lost_chars(x['subject'] + x['content'])[:20]})가 있어 보류했습니다.\n현황판 홍보 탭에서 고친 뒤 승인해 주세요.")
        item = next((x for x in s["queue"] if x["status"] == "approved" and not x.get("kind")), None)
    if not item:
        return "승인된 초안 없음 — 현황판 홍보 탭에서 승인"
    try:
        link = post(item)
    except Exception as e:  # noqa: BLE001
        item["tries"] = item.get("tries", 0) + 1
        item["status"] = "approved" if item["tries"] < 3 else "failed"  # 일시 오류면 다음 실행에서 다시, 3번 실패하면 멈춤
        item["error"] = str(e)[:300]
        _save(s)
        if item["status"] == "failed":
            core.send_mail(f"카페 게시 실패: {item['subject'][:40]}", f"3번 시도했지만 실패했습니다.\n\n이유: {e}\n\n현황판 홍보 탭에서 확인하세요.")
        return f"실패({item['tries']}/3): {e}"
    item.update(status="posted", posted_at=(now or datetime.now(timezone.utc)).astimezone(KST).isoformat(timespec="seconds"), article=link)
    item.pop("error", None)  # 앞선 실패 이유는 지움 (현황판에 실패로 보이지 않게)
    _save(s)
    core.send_mail(f"카페에 글이 올라갔어요: {item['subject'][:40]}", f"{item['subject']}\n\n{link}\n\n글자가 깨지지 않았는지 한 번 확인해 주세요.")
    return f"게시 완료: {item['subject']} → {link}"


# ── 처음 한 번: 리프레시 토큰 받기 (이 PC 에서 사장님이 실행) ──────────────
def auth() -> None:
    """브라우저로 네이버 로그인·동의 → 이 PC 로 돌아온 코드로 토큰 발급 → 리프레시 토큰을 화면에 표시.
    애플리케이션의 Callback URL 에 http://localhost:8765/callback 을 넣어 두어야 함."""
    import webbrowser
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from urllib.parse import parse_qs, urlparse
    cid, csec = os.getenv("NAVER_CLIENT_ID") or input("Client ID: ").strip(), os.getenv("NAVER_CLIENT_SECRET") or input("Client Secret: ").strip()
    st, redirect, got = secrets.token_urlsafe(16), "http://localhost:8765/callback", {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = parse_qs(urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>3dflowhub: 네이버 연결 완료 — 이 창을 닫고 터미널을 보세요</h2>".encode())

        def log_message(self, *a):
            pass

    webbrowser.open("https://nid.naver.com/oauth2.0/authorize?" + urlencode(
        {"response_type": "code", "client_id": cid, "redirect_uri": redirect, "state": st}))
    HTTPServer(("localhost", 8765), H).handle_request()
    if got.get("state") != st or not got.get("code"):
        sys.exit("동의가 취소되었거나 응답이 올바르지 않습니다")
    t = requests.post("https://nid.naver.com/oauth2.0/token", timeout=20, params={
        "grant_type": "authorization_code", "client_id": cid, "client_secret": csec, "code": got["code"], "state": st}).json()
    if not t.get("refresh_token"):
        sys.exit(f"토큰 발급 실패: {t}")
    print("\n✅ 연결 성공. 아래 값을 GitHub → Settings → Secrets → Actions 에 NAVER_REFRESH_TOKEN 으로 등록하세요 (채팅에 붙이지 마세요):\n")
    print(t["refresh_token"])


# ── 한글 인코딩 시험 (이 PC 에서 사장님이 실행) — 짧은 시험 글 3개를 올려 어느 방식이 맞는지 확인 ──
def encoding_test(menu: str | None = None) -> None:
    """2차 시험 (2026-12-05): 짧은 글은 방식 A(UTF-8 이중 인코딩)로 성공했는데 실제 글은 999 — 무엇 때문인지 좁히기.
    같은 방식 A 로 실제 초안을 조금씩 바꿔 4개 올림: 전체 / 링크 뺌 / HTML 뺌 / 앞부분만. 성공·실패를 화면에 표시."""
    import re as _re
    from urllib.parse import quote_plus
    for k, label in (("NAVER_CLIENT_ID", "Client ID"), ("NAVER_CLIENT_SECRET", "Client Secret"), ("NAVER_REFRESH_TOKEN", "리프레시 토큰")):
        os.environ[k] = input(f"{label} 붙여넣기(마우스 오른쪽 클릭 또는 Ctrl+V) 후 Enter: ").strip().strip('"')
    c = _cfg()
    url = f"https://openapi.naver.com/v1/cafe/{c['club']}/menu/{menu or c['menu']}/articles"
    hdr = {"Authorization": f"Bearer {access_token()}", "Content-Type": "application/x-www-form-urlencoded"}
    item = next((x for x in state()["queue"] if not x.get("kind")), None)
    full = _ms949(item["content"])
    variants = {"1-전체": full,
                "2-링크뺌": _re.sub(r"<a [^>]*>(.*?)</a>", lambda m: m.group(1), full),
                "3-HTML뺌": _re.sub(r"<[^>]+>", " ", full),
                "4-앞부분": full[:400]}
    print(f"원래 글 길이: {len(full)}자")
    for k, body in variants.items():
        subj = f"[시험 {k}] 지울 글"
        data = "subject=" + quote_plus(quote_plus(subj)) + "&content=" + quote_plus(quote_plus(body))
        r = requests.post(url, data=data, timeout=30, headers=hdr)
        res = (r.json().get("message") or {}).get("result", {}) if r.ok else {}
        print(k, f"{len(body)}자", "성공" if r.ok else f"실패 {r.status_code}", res.get("articleUrl") or res.get("articleId") or r.text[:120])

if __name__ == "__main__":
    if "--auth" in sys.argv:
        auth()
    elif "--test" in sys.argv:
        encoding_test()
    elif "--dry" in sys.argv:
        refill_drafts()
        for x in state()["queue"][:3]:
            print(x["status"], x["subject"], "\n", x["content"][:400], "\n")
    else:
        print(run())
