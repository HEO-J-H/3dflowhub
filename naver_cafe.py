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
    vid = (g.get("videos") or [None])[0]
    body.append(f'<p>옵션 전체 설명·응용 예제{"·영상" if vid else ""}·자주 하는 실수는 여기 정리해 두었어요.<br>'
                f'<a href="{url}">{html.escape(head)} 가이드 전체 보기</a></p>')
    body.append("<p style=\"color:#888\">3dflowhub — 3D 툴 기초부터 최신 소식까지 한국어로 정리하는 곳 (https://3dflowhub.kr)</p>")
    return {"id": g["id"], "subject": subject[:100], "content": "".join(body), "url": url}


def refill_drafts() -> int:
    """대기 초안이 DRAFTS_AHEAD 개보다 적으면 아직 안 올린 가이드로 채움 (영상 있고 단계가 충분한 것부터)."""
    import guides
    c, s = _cfg(), state()
    used = {x["id"] for x in s["queue"]}
    waiting = [x for x in s["queue"] if x["status"] in ("draft", "approved")]
    cands = [g for g in guides.load_all() if g.get("tool") == c["tool"] and g["id"] not in used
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


def set_status(item_id: str, status: str) -> None:
    s = state()
    for x in s["queue"]:
        if x["id"] == item_id:
            x["status"] = status
    _save(s)


# ── 게시 ────────────────────────────────────────────────────────────
def access_token() -> str:
    r = requests.post("https://nid.naver.com/oauth2.0/token", timeout=20, params={
        "grant_type": "refresh_token", "client_id": os.environ["NAVER_CLIENT_ID"],
        "client_secret": os.environ["NAVER_CLIENT_SECRET"], "refresh_token": os.environ["NAVER_REFRESH_TOKEN"]})
    tok = r.json().get("access_token")
    if not tok:
        raise RuntimeError(f"네이버 토큰 갱신 실패: {r.json().get('error_description') or r.text[:120]}")
    return tok


def _ms949(t: str) -> str:
    """MS949(CP949)로 표현할 수 없는 글자(이모지 등)를 뺌."""
    t = t.replace("—", "-").replace("–", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    return "".join(ch for ch in t if _cp949_ok(ch))


def _cp949_ok(ch: str) -> bool:
    try:
        ch.encode("cp949")
        return True
    except UnicodeEncodeError:
        return False


def post(item: dict) -> str:
    """카페 글쓰기 API — 제목·본문은 UTF-8 로 URL 인코딩해서 보내야 한글이 깨지지 않음 (네이버 문서)."""
    c = _cfg()
    # 인코딩 실험 (2026-11-30): 폼 방식은 UTF-8 한 번=MS949로 읽혀 깨짐, UTF-8 두 번=999, MS949 한 번=UTF-8로 읽혀 깨짐.
    # → 퍼센트 인코딩을 쓰지 않는 multipart/form-data 로 보냄 (각 칸을 UTF-8 글자 그대로 — 네이버 이미지 첨부 예제와 같은 방식)
    parts = {"subject": (None, _ms949(item["subject"]).encode("utf-8"), "text/plain; charset=UTF-8"),
             "content": (None, _ms949(item["content"]).encode("utf-8"), "text/plain; charset=UTF-8")}
    r = requests.post(f"https://openapi.naver.com/v1/cafe/{c['club']}/menu/{c['menu']}/articles", files=parts, timeout=30,
                      headers={"Authorization": f"Bearer {access_token()}"})
    if not r.ok:
        raise RuntimeError(f"카페 게시 실패 {r.status_code}: {r.text[:200]}")
    res = (r.json().get("message") or {}).get("result") or {}
    return res.get("articleUrl") or f"https://cafe.naver.com/{c['club']}/{res.get('articleId', '')}"


def due(now: datetime | None = None) -> bool:
    """정해진 요일·시각이 지났고, 오늘 아직 안 올렸으면 True."""
    c = _cfg()
    k = (now or datetime.now(timezone.utc)).astimezone(KST)
    if k.weekday() not in c["days"] or k.hour < c["hour"]:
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
    for x in s["queue"]:  # 인코딩 수정 전(2026-11-30) 실패한 첫 글은 한 번 더 시도
        if x["status"] in ("failed", "approved") and "999" in x.get("error", ""):  # 인코딩 실험 중 실패분은 다시 처음부터
            x["tries"] = 0
            x["status"] = "approved"
            x["error"] = "인코딩 변경 후 다시 시도"  # 한 번만 되돌림 (계속 되돌리면 무한 재시도)
    item = next((x for x in s["queue"] if x["status"] == "approved"), None)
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
    item.update(status="posted", posted_at=datetime.now(KST).isoformat(timespec="seconds"), article=link)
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


# ── 한글 인코딩 시험 (이 PC 에서 사장님이 실행) — 짧은 시험 글 3개를 올려 어느 방식이 맞는지 확인 ──
def encoding_test(menu: str | None = None) -> None:
    """방식마다 '[시험 A] 한글 테스트' 같은 짧은 글을 올림. 한글이 제대로 보이는 글자를 알려 주면 그 방식으로 고정.
    지금까지(2026-11-30): 폼+UTF-8 한 번=깨짐, 폼+UTF-8 두 번(quote)=999, 폼+MS949=깨짐, multipart 날글자=깨짐."""
    from urllib.parse import quote_plus
    c = _cfg()
    url = f"https://openapi.naver.com/v1/cafe/{c['club']}/menu/{menu or c['menu']}/articles"
    hdr = {"Authorization": f"Bearer {access_token()}"}
    body = "<p>한글 본문 테스트입니다. 3ds Max</p>"
    for k in "ABC":
        subj = f"[시험 {k}] 한글 테스트"
        if k == "A":  # 네이버 자바 예제와 같은 이중 인코딩 (공백은 +)
            r = requests.post(url, timeout=30, headers={**hdr, "Content-Type": "application/x-www-form-urlencoded"},
                              data="subject=" + quote_plus(quote_plus(subj)) + "&content=" + quote_plus(quote_plus(body)))
        elif k == "B":  # multipart 인데 값은 UTF-8 퍼센트 인코딩 한 번
            r = requests.post(url, timeout=30, headers=hdr, files={"subject": (None, quote(subj)), "content": (None, quote(body))})
        else:  # multipart + 이중 인코딩
            r = requests.post(url, timeout=30, headers=hdr, files={"subject": (None, quote(quote(subj))), "content": (None, quote(quote(body)))})
        res = (r.json().get("message") or {}).get("result", {}) if r.ok else {}
        print(k, r.status_code, res.get("articleUrl") or res.get("articleId") or r.text[:150])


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


# ── 한글 인코딩 시험 (이 PC 에서 사장님이 실행) — 짧은 시험 글 4개를 올려 어느 방식이 맞는지 확인 ──
def encoding_test(menu: str | None = None) -> None:
    """방식마다 '[시험 A] 한글 테스트' 같은 짧은 글을 올림. 카페에서 한글이 제대로 보이는 글자(A~D)를 알려 주면 그 방식으로 고정.
    다 보고 나면 시험 글은 지워 주세요."""
    from urllib.parse import quote_plus
    c = _cfg()
    url = f"https://openapi.naver.com/v1/cafe/{c['club']}/menu/{menu or c['menu']}/articles"
    tok = access_token()
    s, b = "한글 테스트", "<p>한글 본문 테스트입니다. 3ds Max·Blender</p>"
    modes = {
        "A": ("form", "subject=" + quote_plus(quote_plus(s)) + "&content=" + quote_plus(quote_plus(b))),
        "B": ("form", "subject=" + quote(quote(s, safe=""), safe="") + "&content=" + quote(quote(b, safe=""), safe="")),
        "C": ("form", "subject=" + quote(quote(s).encode("cp949") if False else quote(s)) + "&content=" + quote(quote(b))),
        "D": ("multi", None),
    }
    for k, (kind, data) in modes.items():
        subj = f"[시험 {k}] {s}"
        if kind == "form":
            data = data.replace(quote_plus(quote_plus(s)), quote_plus(quote_plus(subj))) if k == "A" else \
                data.replace(quote(quote(s, safe=""), safe=""), quote(quote(subj, safe=""), safe="")) if k == "B" else \
                data.replace(quote(quote(s)), quote(quote(subj)))
            r = requests.post(url, data=data, timeout=30, headers={"Authorization": f"Bearer {tok}",
                                                                    "Content-Type": "application/x-www-form-urlencoded"})
        else:
            r = requests.post(url, timeout=30, headers={"Authorization": f"Bearer {tok}"},
                              files={"subject": (None, quote(subj)), "content": (None, quote(b))})
        print(k, r.status_code, (r.json().get("message") or {}).get("result", {}).get("articleUrl", "") if r.ok else r.text[:120])
