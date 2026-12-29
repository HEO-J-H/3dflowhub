"""
3dflowhub GitHub Pages 사이트 생성기
====================================
content/posts/*.json (노션과 같은 내용) → _site/ 정적 사이트

  python build_site.py              # _site/ 생성
  python build_site.py --backfill   # 노션에 있는데 JSON 이 없는 글을 노션 블록에서 복원 후 생성

구성
  /                         최신 글 + 카테고리 게시판 목록
  /c/<도메인>/              도메인 게시판 (세부 카테고리 탭)
  /c/<도메인>/<세부>/       세부 카테고리 게시판
  /p/<id>.html              글 (대표 이미지·영상·요약·본문·에디터 코멘트·FAQ·관련 글·원문)
  /search.json /feed.xml /sitemap.xml /robots.txt

배포: .github/workflows/pages.yml (저장소 Settings → Pages → Source: GitHub Actions, Python 3.12)
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, quote, unquote

from urllib.parse import urlparse

import core

ROOT = Path(__file__).parent
OUT = ROOT / "_site"
SITE_TITLE = "3dflowhub"
SITE_DESC = ("AI로 3D 작업하는 법을 한국어로 정리합니다. 3D 생성 AI·가우시안 스플래팅 소식, 블렌더·언리얼 MCP 같은 "
             "AI 3D 작업 환경 만들기, AI로 만든 3D 웹·툴을 매일 모으고, 3ds Max·Blender·Houdini·언리얼 기초 기능도 "
             "영상과 따라 하기로 익힙니다.")
BASE_URL = "https://3dflowhub.kr"  # 커스텀 도메인 연결 시 변경
PAGE_SIZE = 30
TOPIC_SLUG = {"업데이트·출시": "update", "튜토리얼·팁": "tutorial", "플러그인·스크립트": "plugin",
              "작품·제작 사례": "showcase", "업계 소식": "news", "연구·논문": "research", "리뷰·비교": "review"}
CONTACT_EMAIL = "hjh1014@naver.com"  # 광고·제휴 문의 연락처


def norm_adsense(v: str) -> str:
    """'pub-123…' 처럼 앞의 ca- 를 빼고 넣어도 동작하게 (예전엔 광고 스크립트가 아예 안 들어갔음)."""
    v = (v or "").strip()
    return "ca-" + v if re.fullmatch(r"pub-\d{10,20}", v) else v


def verify_code(v: str) -> str:
    """서치콘솔·서치어드바이저가 주는 <meta …content="코드"> 를 통째로 붙여넣어도 코드만 꺼냄."""
    m = re.search(r"""content=["']([^"']+)""", v or "")
    return (m.group(1) if m else (v or "")).strip()


def site_cfg() -> dict:
    """config.json 의 사이트 수익화/분석 설정 (대시보드 💰 탭에서 입력 → GitHub 반영)."""
    c = core._load_json(core.CONFIG_PATH, {})
    return {"goatcounter": (c.get("goatcounter_code") or "").strip(),
            "adsense": norm_adsense(c.get("adsense_client") or os.getenv("ADSENSE_CLIENT", "")),
            "google_verify": (c.get("google_site_verification") or "").strip(),
            "naver_verify": (c.get("naver_site_verification") or "").strip(),
            "base_url": (c.get("site_base_url") or BASE_URL).rstrip("/"),
            "newsletter": (c.get("newsletter_buttondown") or "").strip()}


def newsletter_box(root: str = "") -> str:
    """동의 기반 뉴스레터 구독 칸 (Buttondown, 이중 동의). 설정이 없으면 표시하지 않음."""
    user = site_cfg()["newsletter"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,40}", user):
        return ""
    return (f'<form class="nl" action="https://buttondown.com/api/emails/embed-subscribe/{e(user)}" method="post" '
            f'target="_blank"><b>📬 주간 3D 소식·기초 가이드 받아보기</b>'
            f'<span>매주 한 번, 구독 확인한 분께만 보냅니다. 언제든 메일 하단에서 수신거부할 수 있어요.</span>'
            f'<div><input type="email" name="email" required placeholder="이메일 주소" aria-label="이메일 주소">'
            f'<button type="submit">구독</button></div>'
            f'<small>구독하면 <a href="{root}privacy/">개인정보처리방침</a>에 동의하는 것으로 봅니다 '
            f'(수집: 이메일 · 목적: 뉴스레터 발송 · 보관: 수신거부 시까지).</small></form>')


def head_scripts() -> str:
    cfg, out = site_cfg(), []
    for name, key in (("google-site-verification", "google_verify"), ("naver-site-verification", "naver_verify")):
        code = verify_code(cfg[key])
        if re.fullmatch(r"[A-Za-z0-9_\-]{10,100}", code):  # 검색엔진 소유 확인 (구글 서치콘솔·네이버 서치어드바이저)
            out.append(f'<meta name="{name}" content="{code}">')
    if re.fullmatch(r"[a-z0-9-]{2,50}", cfg["goatcounter"]):  # 방문 통계 (쿠키 없음)
        out.append(f'<script data-goatcounter="https://{cfg["goatcounter"]}.goatcounter.com/count" '
                   f'async src="//gc.zgo.at/count.js"></script>')
    if re.fullmatch(r"ca-pub-\d{10,20}", cfg["adsense"]):  # 애드센스 자동 광고 (승인 후)
        out.append(f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client='
                   f'{cfg["adsense"]}" crossorigin="anonymous"></script>')
    return "\n".join(out)


def mail_link(subject: str = "[3dflowhub] 광고·제휴 문의", text: str | None = None) -> str:
    """스팸 수집기 대응: 주소를 HTML 엔티티로 인코딩한 mailto 링크 (브라우저에서는 정상 표시·클릭)."""
    enc = "".join(f"&#{ord(c)};" for c in CONTACT_EMAIL)
    return f'<a href="mailto:{enc}?subject={quote(subject)}">{e(text) if text else enc}</a>'

def _asset_ver(name: str) -> str:
    """정적 파일 내용이 바뀌면 주소 뒤 ?v= 가 바뀌어 브라우저가 예전 파일을 쓰지 않음."""
    try:
        return hashlib.md5((Path(__file__).parent / "static" / name).read_bytes()).hexdigest()[:8]
    except OSError:
        return "0"


ASSET_VER = {n: _asset_ver(n) for n in ("search.js", "user.js")}


def feedback_html() -> str:
    """페이지 끝 '도움이 됐나요? 👍 👎' — static/user.js 가 기록 (로그인·개인정보 없음)."""
    return ('<div class="fb" role="group" aria-label="이 페이지가 도움이 됐나요?"><span>이 페이지가 도움이 됐나요?</span>'
            '<button type="button" data-v="up" aria-label="도움이 됐어요">👍</button>'
            '<button type="button" data-v="down" aria-label="아쉬워요">👎</button><span class="fb-msg" aria-live="polite"></span></div>'
            + CAFE_ASK)


CAFE_URL = "https://cafe.naver.com/3dmaxs"
# 가이드·오류 해결·비교 페이지 끝: 막히면 카페에서 묻기 (2004년부터 운영한 3ds Max 카페 — 사이트 ↔ 카페 연결, 2026-12-01)
CAFE_ASK = (f'<p class="cafe-ask">막히는 부분이 있나요? <a href="{CAFE_URL}" target="_blank" rel="noopener">3ds Max 클럽(네이버 카페)</a>에 '
            '질문을 남겨 주세요 — 2004년부터 3D 실무자들이 모인 곳이에요.</p>')


def report_button(subject: str, text: str = "오류 제보") -> str:
    """오류 제보 버튼 — 누르면 종류 선택·메모 창이 열리고 '접수됨' 안내 (static/user.js). 메일은 창 안의 보조 수단."""
    enc = "".join(f"&#{ord(c)};" for c in CONTACT_EMAIL)
    return (f'<button type="button" class="rep" data-subject="{e(subject)}" data-mail="{enc}">{e(text)}</button>')

# 도메인 주소·아이콘 (대시보드에서 추가한 분야 포함 — core.DOMAIN_META)
DOMAIN_SLUG = {d: m["slug"] for d, m in core.DOMAIN_META.items()}
DOMAIN_ICON = {d: m["icon"] for d, m in core.DOMAIN_META.items()}
e = html.escape


def rfc822(iso: str | None) -> str:
    from email.utils import format_datetime
    try:
        dt = datetime.fromisoformat((iso or "").replace("Z", "+00:00"))
        if dt.tzinfo is None:
            from datetime import timezone
            dt = dt.replace(tzinfo=timezone.utc)
        return format_datetime(dt)
    except ValueError:
        return format_datetime(datetime.now().astimezone())


def board_domains() -> list[str]:
    """사이트 게시판 대상: 수집 중인 분야 + 글이 남아 있는 보관 분야."""
    return list(core.DOMAINS) + [d for d in core.ARCHIVED_DOMAINS if d not in core.DOMAINS]


def slug(name: str) -> str:
    s = re.sub(r"[\s/·]+", "-", name.strip())
    s = re.sub(r"[^\w\-가-힣]", "", s)
    return s.strip("-").lower() or "etc"


SLUG_MAP: dict[tuple[str, str], str] = {}  # (도메인, 카테고리) → 폴더명 (build 시작 때 채움)


def assign_slugs(pairs) -> None:
    SLUG_MAP.clear()
    used: dict[str, set] = {}
    for d, c in sorted(pairs):
        base, n = slug(c), 1
        taken = used.setdefault(d, {"page"})  # 'page' 는 페이지네이션 폴더명 → 도구 슬러그로 쓰지 않음
        name = base
        while name.lower() in taken:  # Windows 대소문자 무시 파일시스템까지 고려
            n += 1
            name = f"{base}-{n}"
        taken.add(name.lower())
        SLUG_MAP[(d, c)] = name


def cat_url(domain: str, sub: str | None = None) -> str:
    base = f"c/{DOMAIN_SLUG.get(domain, slug(domain))}/"
    return base + (f"{quote(SLUG_MAP.get((domain, sub)) or slug(sub))}/" if sub else "")


# ─────────────────────────── 데이터 ───────────────────────────
def load_posts() -> list[dict]:
    posts = []
    for f in sorted(core.POSTS_DIR.glob("*.json")):
        p = core._load_json(f, None)
        if isinstance(p, dict) and p.get("title_ko"):
            p.setdefault("id", f.stem)
            if p.get("domain") not in core.DOMAIN_META:  # 정보가 전혀 없는 도메인만 대체 (보관 분야는 유지)
                p["domain"] = "3D DCC"
            posts.append(p)
    cur = core.curation_state()  # 대시보드 에디터 선택: 숨김은 제외, 추천은 표시
    posts = [p for p in posts if cur.get(p["id"]) != "hide"
             and p.get("category") not in core.OFF_TOPIC_CATEGORIES  # 예전에 들어온 주제 밖 글도 내림 (12/21)
             and core.off_topic_reason(f"{p.get('title_ko', '')} {p.get('title', '')} {p.get('summary', '')}")
             not in core.OFF_TOPIC_NEWS_WORDS]
    for p in posts:
        p["pick"] = cur.get(p["id"]) == "pick"
    posts.sort(key=lambda p: p.get("collected_at") or "", reverse=True)
    # 여러 글이 같은 이미지를 쓰면 사이트 로고/기본 썸네일 → 숨김
    freq: dict[str, int] = defaultdict(int)
    for p in posts:
        freq[(p.get("media") or {}).get("image") or ""] += 1
    for p in posts:
        m = p.get("media") or {}
        if m.get("image") and (freq[m["image"]] >= 3 or core.is_generic_image(m["image"])):
            p["media"] = {**m, "image": ""}
    return posts


def _text(rich: list) -> str:
    return "".join(t.get("plain_text", "") for t in rich or [])


def _retry(fn, *a, **k):
    """노션 429(rate limit) 시 지수 백오프 재시도."""
    for i in range(6):
        try:
            return fn(*a, **k)
        except Exception as ex:
            if "rate limit" not in str(ex).lower() or i == 5:
                raise
            time.sleep(2 ** i)


def backfill_from_notion(limit: int = 500) -> int:
    """노션 페이지 블록에서 글을 복원해 JSON 으로 저장 (이미 있으면 건너뜀)."""
    client = core._notion()
    if client is None:
        return 0
    existing = {core._load_json(f, {}).get("url") for f in core.POSTS_DIR.glob("*.json")}
    n, cursor = 0, None
    while n < limit:
        body = {"page_size": 50, **({"start_cursor": cursor} if cursor else {})}
        res = _retry(core._query_db, client, body)
        for page in res["results"]:
            pr = page["properties"]
            url = pr["URL"]["url"]
            if not url or url in existing:
                continue
            item = {
                "title_ko": _text(pr["Name"]["title"]), "title": "", "url": url,
                "domain": (pr["Domain"]["select"] or {}).get("name", "3D DCC"),
                "category": (pr.get("Category", {}).get("select") or {}).get("name", ""),
                "tags": [t["name"] for t in pr["Tags"]["multi_select"]],
                "summary": _text(pr["Summary"]["rich_text"]),
                "collected_at": (pr["CollectedAt"]["date"] or {}).get("start", ""),
                "notion_id": page["id"], "insight": "", "sections": [], "faq": [],
                "media": {"image": ((pr.get("Thumbnail", {}).get("files") or [{}])[0].get("external") or {}).get("url", ""),
                          "video": pr.get("Video", {}).get("url") or ""},
            }
            heading = None
            time.sleep(0.4)  # 노션 3 req/s 제한
            for b in _retry(client.blocks.children.list, block_id=page["id"], page_size=100)["results"]:
                t = b["type"]
                if t == "callout":
                    item["insight"] = _text(b["callout"]["rich_text"])
                elif t == "heading_2":
                    heading = _text(b["heading_2"]["rich_text"])
                elif t == "paragraph" and heading and "자주 묻는" not in heading:
                    item["sections"].append({"heading": heading, "body": _text(b["paragraph"]["rich_text"])})
                elif t == "toggle":
                    time.sleep(0.4)
                    kids = _retry(client.blocks.children.list, block_id=b["id"])["results"]
                    a = " ".join(_text(k[k["type"]].get("rich_text", [])) for k in kids if k["type"] == "paragraph")
                    item["faq"].append({"q": _text(b["toggle"]["rich_text"]).removeprefix("Q. "), "a": a})
            if item["sections"]:
                core.save_post_json(item)
                existing.add(url)
                n += 1
        if not res.get("has_more"):
            break
        cursor = res["next_cursor"]
    return n


# ─────────────────────────── 템플릿 ───────────────────────────
CSS = """
/* 3dflowhub — Human Interface 원칙(명료함·콘텐츠 우선·깊이)을 따른 디자인 시스템 */
:root{
  --bg:#f5f5f7;--surface:#ffffff;--surface-2:#fbfbfd;--text:#1d1d1f;--text-2:#424245;--muted:#6e6e73;
  --line:rgba(0,0,0,.08);--accent:#0071e3;--accent-2:#5e5ce6;--accent-soft:rgba(0,113,227,.08);
  --glass:rgba(255,255,255,.72);--shadow:0 1px 2px rgba(0,0,0,.04),0 8px 24px rgba(0,0,0,.06);
  --shadow-lift:0 2px 4px rgba(0,0,0,.05),0 16px 40px rgba(0,0,0,.10);
  --r-lg:20px;--r:14px;--r-sm:10px;--hero:linear-gradient(135deg,#eef4ff 0%,#f6efff 50%,#fff4ec 100%);
}
@media (prefers-color-scheme:dark){:root{
  --bg:#000000;--surface:#1c1c1e;--surface-2:#141416;--text:#f5f5f7;--text-2:#d2d2d7;--muted:#98989d;
  --line:rgba(255,255,255,.10);--accent:#2997ff;--accent-2:#7d7aff;--accent-soft:rgba(41,151,255,.14);
  --glass:rgba(22,22,24,.72);--shadow:0 1px 2px rgba(0,0,0,.4),0 8px 24px rgba(0,0,0,.35);
  --shadow-lift:0 2px 4px rgba(0,0,0,.5),0 16px 40px rgba(0,0,0,.5);
  --hero:linear-gradient(135deg,#0b1a33 0%,#1a1033 50%,#2a1608 100%);
}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--text);
  font:17px/1.6 -apple-system,BlinkMacSystemFont,"SF Pro Text","Pretendard","Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif;
  letter-spacing:-.01em;-webkit-font-smoothing:antialiased;word-break:keep-all;overflow-wrap:anywhere}
a{color:inherit;text-decoration:none}a:hover{color:var(--accent)}
:focus-visible{outline:3px solid var(--accent);outline-offset:2px;border-radius:8px}
img{display:block}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
.skip{position:absolute;left:-999px;top:8px;background:var(--surface);padding:8px 14px;border-radius:10px;z-index:20}
.skip:focus{left:12px}

/* 헤더: 반투명 재질 (콘텐츠 우선) */
header{position:sticky;top:0;z-index:10;background:var(--glass);
  -webkit-backdrop-filter:saturate(180%) blur(20px);backdrop-filter:saturate(180%) blur(20px);border-bottom:1px solid var(--line)}
.top{display:flex;align-items:center;gap:20px;height:56px}
.logo{display:flex;align-items:center;gap:10px;min-height:44px;flex:none;white-space:nowrap}
.logo .mark{flex:none;border-radius:8px;box-shadow:0 2px 8px rgba(94,92,230,.35);transition:transform .35s ease}
.logo:hover .mark{transform:rotate(-8deg) scale(1.06)}
.logo .word{font:800 21px/1 -apple-system,BlinkMacSystemFont,"SF Pro Display","Pretendard",system-ui,sans-serif;letter-spacing:-.04em}
.logo .w3d{background:linear-gradient(135deg,#0a84ff,#5e5ce6 55%,#bf5af2);-webkit-background-clip:text;background-clip:text;color:transparent;margin-right:1px}
.logo .wflow{color:var(--text)}.logo .whub{color:var(--muted);font-weight:600}
.logo:hover .wflow{color:var(--text)}
.topnav{display:flex;gap:2px;min-width:0}
.dd{position:relative}.dd summary{list-style:none;cursor:pointer;white-space:nowrap;font-size:15px;color:var(--text-2);
  padding:0 12px;height:40px;display:flex;align-items:center;gap:4px;border-radius:10px;user-select:none}
.dd summary::-webkit-details-marker,.mnav summary::-webkit-details-marker{display:none}
.dd summary:after{content:"";width:6px;height:6px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:rotate(45deg) translateY(-2px);margin-left:4px;opacity:.6}
.dd summary:hover,.dd[open] summary,.dd summary.on{color:var(--text);background:var(--accent-soft)}
.dd summary.on{font-weight:600}
.ddm{position:absolute;top:calc(100% + 8px);left:0;min-width:300px;padding:8px;background:var(--surface);border:1px solid var(--line);
  border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.28);z-index:50;animation:ddin .14s ease-out}
@keyframes ddin{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
.ddm a,.msec a{display:flex;gap:12px;align-items:center;min-height:52px;padding:8px 12px;border-radius:10px;color:var(--text)}
.ddm a:hover,.ddm a:focus-visible,.msec a:hover,.ddm a.on,.msec a.on{background:var(--accent-soft)}
.mi{font-size:20px;width:28px;text-align:center;flex:none}.ddm b,.msec b{display:block;font-size:15px;font-weight:600}
.ddm small,.msec small{display:block;font-size:13px;color:var(--muted);margin-top:1px}
.iconbtn{flex:none;display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:10px;
  font-size:19px;color:var(--text-2)}.iconbtn:hover{background:var(--accent-soft);color:var(--text)}
.mnav{display:none}.mnav summary{list-style:none;cursor:pointer;height:40px;padding:0 12px;border-radius:10px;display:flex;
  align-items:center;gap:6px;font-size:15px;border:1px solid var(--line);color:var(--text);white-space:nowrap}
.mnav .sheet{position:fixed;top:56px;left:0;width:100vw;height:calc(100vh - 56px);height:calc(100dvh - 56px);background:var(--bg);z-index:60;overflow-y:auto;animation:ddin .16s ease-out}
.sheet-in{max-width:640px;margin:0 auto;padding:12px 16px 40px}.msec{padding:8px 0;border-bottom:1px solid var(--line)}
.msec h2{font-size:13px;color:var(--muted);font-weight:600;margin:10px 12px 4px;letter-spacing:.02em}
.search{margin-left:auto;flex:0 1 280px;position:relative}
.search input{width:100%;height:36px;padding:0 14px 0 34px;border:1px solid var(--line);border-radius:10px;
  background:var(--surface-2);color:var(--text);font-size:15px}
.search:before{content:"⌕";position:absolute;left:12px;top:50%;transform:translateY(-52%);color:var(--muted);font-size:17px}
nav.domains{display:flex;gap:8px;overflow-x:auto;padding:8px 0 12px;scrollbar-width:none}nav.domains::-webkit-scrollbar{display:none}
nav.domains a{display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 14px;border-radius:999px;white-space:nowrap;
  font-size:14px;font-weight:500;background:var(--surface);border:1px solid var(--line)}
nav.domains a.on{background:var(--text);color:var(--bg);border-color:var(--text)}

/* 타이포 위계 */
h1{font-size:34px;line-height:1.15;letter-spacing:-.03em;margin:40px 0 8px;font-weight:700}
h2.sec{font-size:24px;letter-spacing:-.02em;margin:48px 0 16px;display:flex;align-items:baseline;justify-content:space-between}
h2.sec a{font-size:15px;font-weight:500;color:var(--accent)}
.desc{color:var(--muted);margin:0 0 16px;font-size:17px}

/* 히어로 */
.hero{margin:24px 0 8px;padding:56px 40px;border-radius:28px;background:var(--hero);position:relative;overflow:hidden}
.hero>*:not(.hero-mosaic){position:relative;z-index:1}
.hero-mosaic{position:absolute;inset:0;z-index:0;overflow:hidden;opacity:.22;pointer-events:none;
  -webkit-mask-image:linear-gradient(90deg,transparent 0%,#000 45%,#000 100%);mask-image:linear-gradient(90deg,transparent 0%,#000 45%,#000 100%)}
.hm-track{display:grid;grid-template-rows:repeat(3,1fr);grid-auto-flow:column;grid-auto-columns:220px;gap:8px;height:100%;
  width:max-content;animation:hm-pan 90s linear infinite}
.hm-track img{width:220px;height:100%;object-fit:cover;border-radius:10px}
@keyframes hm-pan{from{transform:translateX(0)}to{transform:translateX(-50%)}}
.hero h1{font-size:clamp(32px,5vw,52px);margin:0 0 12px}
.hero p{font-size:clamp(17px,2vw,21px);color:var(--text-2);max-width:640px;margin:0 0 24px}
.hero .stats{display:flex;gap:28px;flex-wrap:wrap;color:var(--muted);font-size:15px}
.hero .stats b{display:block;font-size:28px;color:var(--text);letter-spacing:-.02em}
.btn{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0 20px;border-radius:999px;font-weight:600;font-size:16px}
.btn.primary{background:var(--accent);color:#fff}.btn.primary:hover{color:#fff;filter:brightness(1.08)}
.btn.ghost{color:var(--accent)}.hero .actions{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:28px}

/* 카드 */
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:20px}
.card{display:flex;flex-direction:column;background:var(--surface);border-radius:var(--r-lg);overflow:hidden;
  box-shadow:var(--shadow);transition:transform .25s ease,box-shadow .25s ease}
.card:hover{transform:translateY(-3px);box-shadow:var(--shadow-lift);color:inherit}
.card .img{aspect-ratio:16/9;background:var(--accent-soft);overflow:hidden}
.card .img img{width:100%;height:100%;object-fit:cover;transition:transform .6s cubic-bezier(.2,.7,.2,1)}
.card:hover .img img,.gcard:hover img,.evcard:hover .img img{transform:scale(1.06)}
.gcard img{transition:transform .6s cubic-bezier(.2,.7,.2,1)}
/* 80.lv 식 비주얼 월: 큰 그림 하나 + 작은 그림, 제목은 그림 위 */
.wall{display:grid;grid-template-columns:repeat(4,1fr);grid-auto-rows:170px;gap:12px;margin-bottom:8px}
.wall-item{position:relative;overflow:hidden;border-radius:var(--r-lg);background:var(--accent-soft);color:#fff}
.wall-item.big{grid-column:span 2;grid-row:span 2}
.wall-item img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .8s cubic-bezier(.2,.7,.2,1),filter .4s}
.wall-item:hover img{transform:scale(1.07);filter:brightness(1.05)}
.wall-cap{position:absolute;left:0;right:0;bottom:0;padding:28px 14px 12px;font-weight:700;font-size:15px;line-height:1.35;
  background:linear-gradient(transparent,rgba(0,0,0,.78));display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.wall-item.big .wall-cap{font-size:22px;padding:60px 20px 18px}
.wall-cap small{display:block;font-size:12px;font-weight:600;opacity:.8;margin-bottom:2px}
@media (prefers-color-scheme:dark){.hero-mosaic{opacity:.13}}  /* 다크 모드에선 그림이 진해 보여 글씨가 어수선 → 더 옅게 */
@media (max-width:820px){.hero-mosaic{opacity:.09}.wall{grid-template-columns:repeat(2,1fr);grid-auto-rows:140px}.hm-track{grid-auto-columns:150px}.hm-track img{width:150px}}
/* 스크롤하면 부드럽게 나타남 (user.js 가 .rv → .in) */
.rv{opacity:0;transform:translateY(18px);transition:opacity .6s ease,transform .6s cubic-bezier(.2,.7,.2,1)}
.rv.in{opacity:1;transform:none}
@media (prefers-reduced-motion:reduce){.hm-track{animation:none}.rv{opacity:1;transform:none;transition:none}
  .card .img img,.wall-item img,.gcard img{transition:none}.card:hover .img img,.wall-item:hover img,.gcard:hover img{transform:none}}
.card .img.ph{display:flex;align-items:center;justify-content:center;font-size:40px;
  background:linear-gradient(135deg,var(--accent-soft),rgba(94,92,230,.12))}
.card .body{padding:16px 18px 18px;display:flex;flex-direction:column;gap:6px;flex:1}
.card .kicker{font-size:12px;font-weight:600;letter-spacing:.02em;color:var(--accent);text-transform:uppercase}
.card .t{font-size:18px;font-weight:600;line-height:1.35;letter-spacing:-.015em}
.card .s{color:var(--muted);font-size:14px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.card .meta{margin-top:auto;color:var(--muted);font-size:13px;padding-top:6px}
.cards.lead-grid{grid-template-columns:2fr 1fr 1fr}.cards.lead-grid .card:first-child{grid-row:span 2}
.cards.lead-grid .card:first-child .t{font-size:24px}
.rank{counter-reset:r;display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:4px 24px;
  background:var(--surface);border-radius:var(--r-lg);padding:8px 20px;box-shadow:var(--shadow)}
.rank a{counter-increment:r;display:flex;gap:14px;align-items:center;min-height:64px;padding:10px 0;border-bottom:1px solid var(--line)}
.rank a:before{content:counter(r);font-size:22px;font-weight:700;color:var(--accent);width:24px;text-align:center;flex:none}
.rank .t{font-weight:600;font-size:15px;line-height:1.35}.rank .k{color:var(--muted);font-size:12px}

/* 도메인 타일 */
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}
.tile{background:var(--surface);border-radius:var(--r-lg);padding:22px;box-shadow:var(--shadow)}
.tile .ic{font-size:32px}.tile h3{margin:8px 0 4px;font-size:20px;letter-spacing:-.02em}
.tile .n{color:var(--muted);font-size:14px}.tile .tools{display:flex;flex-wrap:wrap;gap:6px;margin:14px 0 4px}
.tile .tools a{font-size:13px;padding:6px 10px;border-radius:8px;background:var(--surface-2);border:1px solid var(--line)}

/* 분야 카드 (처음 디자인의 목록형 카드) */
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px}
.box{background:var(--surface);border-radius:var(--r-lg);padding:20px 22px;box-shadow:var(--shadow);display:flex;flex-direction:column}
.box h3{margin:0 0 12px;font-size:20px;letter-spacing:-.02em;display:flex;align-items:center;gap:8px}
.box h3 small{margin-left:auto;font-size:14px;font-weight:500;color:var(--muted)}
.box ul{list-style:none;margin:0;padding:0}.box li{display:flex;justify-content:space-between;align-items:center;
  min-height:36px;border-bottom:1px solid var(--line);font-size:15px}.box li:last-child{border-bottom:0}
.box li a{display:flex;align-items:center;min-height:44px}
.box li .n{color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums}
.box .more{margin-top:12px;font-size:14px;font-weight:600;color:var(--accent)}
.links{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}
.links a{background:var(--surface);border-radius:var(--r);padding:16px 18px;box-shadow:var(--shadow);display:flex;flex-direction:column;gap:4px}
.links b{font-size:16px}.links span{color:var(--muted);font-size:14px}
nav.domains .mob,nav.domains .sep{display:none}

/* 탭·칩·게시판 목록 */
.tabs{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}
.tabs a{display:inline-flex;align-items:center;min-height:36px;font-size:14px;padding:0 14px;border-radius:999px;
  background:var(--surface);border:1px solid var(--line);font-weight:500}
.tabs a.on{background:var(--accent);border-color:var(--accent);color:#fff}
.chips{margin-top:-6px}.chips a{min-height:32px;font-size:13px;background:transparent}
.chips a.on{background:var(--accent-soft);color:var(--accent);border-color:transparent}
.tabs .n{opacity:.6;margin-left:6px;font-variant-numeric:tabular-nums}
.board{background:var(--surface);border-radius:var(--r-lg);overflow:hidden;box-shadow:var(--shadow)}
.row{display:grid;grid-template-columns:112px 1fr auto;gap:18px;align-items:center;padding:14px 18px;border-top:1px solid var(--line);min-height:88px}
.row:first-child{border-top:0}.row:hover{background:var(--surface-2)}
.row img,.row .ph{width:112px;height:63px;object-fit:cover;border-radius:var(--r-sm);background:var(--accent-soft)}
.row .t{font-weight:600;line-height:1.4}.row .s{color:var(--muted);font-size:14px;display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical;overflow:hidden}
.row .side{text-align:right;display:flex;flex-direction:column;gap:2px;align-items:flex-end}
.badge{font-size:12px;font-weight:600;color:var(--accent);background:var(--accent-soft);padding:3px 8px;border-radius:6px;white-space:nowrap}
.date{color:var(--muted);font-size:13px;font-variant-numeric:tabular-nums}
.pager{display:flex;flex-wrap:wrap;gap:6px;justify-content:center;margin:28px 0}
.pager a{min-width:40px;min-height:40px;display:inline-flex;align-items:center;justify-content:center;border-radius:10px;background:var(--surface);border:1px solid var(--line)}
.pager a.on{background:var(--accent);color:#fff;border-color:var(--accent)}
button.rep{background:none;border:0;padding:12px 4px;margin:-12px -4px;color:var(--accent);font:inherit;cursor:pointer;text-decoration:underline;min-height:0}
dialog.repdlg{border:1px solid var(--line);border-radius:16px;padding:20px;max-width:420px;width:calc(100% - 32px);background:var(--surface);color:var(--text)}
dialog.repdlg::backdrop{background:rgba(0,0,0,.45)}
.repdlg h2{margin:0 0 6px;font-size:18px}.repdlg p{margin:0 0 12px;color:var(--muted);font-size:14px}
.repdlg label{display:block;font-size:14px;margin:10px 0 4px}
.repdlg select,.repdlg textarea{width:100%;font:inherit;padding:10px;border-radius:10px;border:1px solid var(--line);background:var(--bg);color:var(--text)}
.repdlg select{min-height:44px}.repdlg textarea{min-height:90px;resize:vertical}
.repdlg .row{display:flex;gap:8px;justify-content:flex-end;margin-top:14px;flex-wrap:wrap}
.repdlg .row button,.repdlg .row a{min-height:44px;padding:0 16px;border-radius:12px;border:1px solid var(--line);background:var(--surface);color:var(--text);font:600 15px/44px inherit;cursor:pointer;text-decoration:none}
.repdlg .row .go{background:var(--accent);color:#fff;border-color:var(--accent)}
.reptoast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#1d1d1f;color:#fff;padding:12px 18px;border-radius:12px;z-index:9999;box-shadow:0 6px 24px rgba(0,0,0,.25);max-width:calc(100% - 32px);font-size:14px}
.pager{align-items:center}.pager .pg-nav{padding:0 14px}
.pager .pg-nav.off{min-height:40px;display:inline-flex;align-items:center;padding:0 14px;opacity:.35}
.pager .pg-gap{min-width:24px;text-align:center;color:var(--muted)}.pager .pg-count{display:none;color:var(--muted);padding:0 8px}
.pager a:hover{border-color:var(--accent)}.pager a:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
@media(max-width:560px){.pager .pg-num,.pager .pg-gap{display:none}.pager .pg-count{display:inline}.pager{flex-wrap:nowrap}}

/* 글 페이지: 읽기 폭 제한 */
article{background:var(--surface);border-radius:var(--r-lg);padding:clamp(22px,4vw,48px);margin:28px auto;max-width:780px;box-shadow:var(--shadow)}
article h1{font-size:clamp(28px,4vw,40px);margin:8px 0 20px}
article h2{font-size:22px;letter-spacing:-.02em;margin:36px 0 10px}
article p{color:var(--text-2);font-size:18px;line-height:1.75}
article img{max-width:100%;border-radius:var(--r)}
.crumb{font-size:14px;color:var(--muted)}.crumb a{color:var(--accent)}
.lead{background:var(--accent-soft);border-radius:var(--r);padding:16px 20px;color:var(--text)!important}
.video{position:relative;padding-top:56.25%;margin:20px 0}.video iframe{position:absolute;inset:0;width:100%;height:100%;border:0;border-radius:var(--r)}
blockquote{margin:0;padding:16px 20px;background:var(--surface-2);border:1px solid var(--line);border-left:4px solid var(--accent-2);border-radius:var(--r)}
figure{margin:0 0 20px}figcaption{color:var(--muted);font-size:13px;text-align:center;margin-top:8px}
.tags a{display:inline-flex;align-items:center;min-height:36px;padding:0 10px;border-radius:99px;background:var(--surface-2);font-size:13px;color:var(--muted);margin:0 6px 6px 0;text-decoration:none}
details{border:1px solid var(--line);border-radius:var(--r);padding:12px 16px;margin:10px 0;background:var(--surface-2)}
summary{cursor:pointer;font-weight:600;min-height:28px}
.aside{max-width:780px;margin:0 auto 40px}

/* 문서형 페이지 (소개·주간 요약) */
.doc{max-width:780px;margin:0 auto}.doc.wide{max-width:none}.sec small{white-space:nowrap}.doc.wide .desc{max-width:72ch}
.doc .pill{display:inline-block;font-size:13px;font-weight:600;color:var(--accent);background:var(--accent-soft);padding:4px 10px;border-radius:999px}
.steps{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px;margin:16px 0}
.step{background:var(--surface);border-radius:var(--r);padding:18px;box-shadow:var(--shadow)}
.step b{display:block;font-size:17px;margin:6px 0 4px}.step span{color:var(--muted);font-size:15px}

footer{color:var(--muted);font-size:13px;padding:48px 0 56px;border-top:1px solid var(--line);margin-top:64px}
footer .cols{display:flex;flex-wrap:wrap;gap:12px 28px;margin-bottom:12px}footer a{color:var(--text-2)}

@media (max-width:1100px){.dd summary{padding:0 8px;font-size:14px}}
@media (max-width:820px){.cards.lead-grid{grid-template-columns:1fr}.cards.lead-grid .card:first-child{grid-row:auto}.topnav{display:none}.mnav{display:block;flex:none}.top{gap:8px}
  .search{flex:1 1 auto;min-width:0}.iconbtn{width:36px}.mnav summary{padding:0 10px}}  /* 375px 에서 헤더가 8px 넘치던 문제 */
@media (max-width:640px){
  body{font-size:16px}.wrap{padding:0 16px}.hero{padding:36px 22px;border-radius:22px}
  .row{grid-template-columns:84px 1fr;gap:12px}.row img,.row .ph{width:84px;height:56px}.row .side{display:none}
  .search{flex-basis:150px}h1{font-size:28px}article p{font-size:17px}
  .hero h1{font-size:30px}.hero h1 br{display:none}.hero .stats{gap:18px}.hero .stats b{font-size:24px}
  nav.domains a,.tabs a{min-height:44px}.btn.ghost{padding:0 4px}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}

/* 기초 가이드 (영상 우선) */
.yt{position:relative;display:block;width:100%;aspect-ratio:16/9;border:0;padding:0;border-radius:18px;overflow:hidden;
  background:#000 center/cover no-repeat;cursor:pointer}
.yt::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,transparent 55%,rgba(0,0,0,.55))}
.yt .play{position:absolute;left:50%;top:50%;width:68px;height:68px;margin:-34px 0 0 -34px;border-radius:50%;
  background:rgba(255,255,255,.92);z-index:1;box-shadow:0 8px 24px rgba(0,0,0,.3)}
.yt .play::before{content:"";position:absolute;left:27px;top:21px;border-left:20px solid #111;border-top:13px solid transparent;
  border-bottom:13px solid transparent}
.yt .cap{position:absolute;left:16px;right:16px;bottom:12px;z-index:1;color:#fff;font-size:14px;text-align:left;
  text-shadow:0 1px 3px rgba(0,0,0,.6)}
.ytw{position:relative;width:100%;aspect-ratio:16/9;border-radius:18px;overflow:hidden;background:#000}
.ytw iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.shots{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:8px 0 18px}.shots figure{margin:0}
.shots img{width:100%;height:auto;border-radius:12px;border:1px solid var(--line);display:block}
.shots figcaption{text-align:center;font-size:14px;font-weight:600;margin-top:6px}
.tvids{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));margin:12px 0 20px}
.tvids h3{font-size:15px;margin:0 0 6px}.hero-img{width:100%;height:auto;border-radius:18px;margin:12px 0}
.deep{margin-top:28px;padding-top:8px;border-top:2px solid var(--line)}.deep h3{font-size:18px;margin:22px 0 8px}
.fb{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:28px 0 8px;padding:14px 16px;border:1px solid var(--line);
  border-radius:14px;background:var(--surface);font-weight:600}
.fb button{min-width:48px;min-height:44px;border-radius:12px;border:1px solid var(--line);background:var(--bg);font-size:20px;cursor:pointer}
.fb button:hover{border-color:var(--accent)}.fb button.on{background:var(--accent-soft);border-color:var(--accent)}
.fb.done button:not(.on){opacity:.4}.fb-msg{font-weight:400;color:var(--muted);font-size:14px}
.srcbox{border:1px solid var(--line);border-radius:16px;padding:6px 18px 16px;margin:18px 0;background:var(--surface)}
.srcbox h2{font-size:18px;margin:12px 0 6px}.srcbox ul{margin:0 0 12px;padding-left:18px}.srcbox li{margin:6px 0;line-height:1.55}
.updbox{border:1px solid var(--line);border-left:4px solid var(--accent);border-radius:12px;padding:10px 14px;margin:12px 0;background:var(--surface)}
.updbox ul{margin:6px 0 0;padding-left:18px}.updbox li{font-size:14px;margin:3px 0}
.vids{display:grid;gap:14px;margin:18px 0}.vids.two{grid-template-columns:1fr 1fr}
@media (max-width:720px){.vids.two{grid-template-columns:1fr}}
.guide h2{font-size:21px;margin:30px 0 10px}
.steps{counter-reset:s;list-style:none;padding:0;margin:0;display:grid;gap:8px}
.steps li{counter-increment:s;position:relative;padding:12px 14px 12px 50px;background:var(--surface);border:1px solid var(--line);
  border-radius:14px}
.menupath{margin:12px 0 16px;padding:12px 14px;background:var(--surface);border:1px solid var(--line);border-radius:12px}
.menupath figcaption{font-size:12px;opacity:.7;margin-bottom:8px}
.menupath div{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.mp-chip{padding:5px 10px;border-radius:6px;border:1px solid var(--line);background:var(--bg);font:600 13px/1.3 ui-monospace,Consolas,monospace}
.mp-chip.last{border-color:var(--accent,#4f8cff);color:var(--accent,#4f8cff)}
.mp-arr{opacity:.5;font-weight:700}
.toolcard{margin:12px 0 18px}.toolcard img{width:100%;height:auto;max-height:320px;object-fit:cover;border-radius:14px;display:block}
.refs{padding-left:20px}.refs li{margin:6px 0}.refs .k{font-size:12px;opacity:.7}
.sgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(240px,100%),1fr));gap:14px}
.scard{display:grid;gap:4px;padding:10px;border:1px solid var(--line);border-radius:12px;background:var(--surface);color:var(--text);text-decoration:none}
.scard img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:8px;background:var(--surface-2)}
.scard .k{font-size:12px;opacity:.75}
.agrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));gap:16px}
.acard{margin:0;border:1px solid var(--line);border-radius:14px;overflow:hidden;background:var(--surface)}
.aplay{position:relative;display:block;width:100%;aspect-ratio:16/10;padding:0;border:0;cursor:pointer;background:var(--surface-2)}
.aplay img{width:100%;height:100%;object-fit:cover;display:block}
.aplay .pl{position:absolute;left:12px;bottom:12px;padding:6px 12px;border-radius:999px;background:rgba(0,0,0,.72);color:#fff;font-size:14px;font-weight:600}
.aplay:hover .pl,.aplay:focus-visible .pl{background:var(--accent)}
.aframe{display:block;width:100%;aspect-ratio:16/10;border:0}
.acard figcaption{display:grid;gap:4px;padding:12px 14px}
.acard .k{font-size:13px;opacity:.8}.acard .k a{color:var(--accent)}
.acard .n{font-size:14px;line-height:1.6}
.nl{display:grid;gap:6px;margin:28px 0;padding:16px;border:1px solid var(--line);border-radius:14px;background:var(--surface)}
.nl span,.nl small{font-size:13px;opacity:.8}.nl div{display:flex;gap:8px;flex-wrap:wrap}
.nl input{flex:1;min-width:180px;padding:10px 12px;border-radius:10px;border:1px solid var(--line);background:var(--bg);color:var(--text)}
.nl button{padding:10px 16px;border-radius:10px;border:0;background:var(--accent);color:#fff;font-weight:700;cursor:pointer}
.codebar{display:flex;gap:10px;align-items:center;margin:8px 0}
.codebar button,.codebar a{font:600 13px/1 inherit;padding:8px 12px;border-radius:8px;border:1px solid var(--line);background:var(--surface);color:var(--text);cursor:pointer;text-decoration:none}
pre.code{max-height:520px;overflow:auto;padding:14px;border-radius:12px;background:#0d1117;color:#e6edf3;font:13px/1.55 ui-monospace,Consolas,monospace;white-space:pre}
.docfigs{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(260px,100%),1fr));gap:14px;margin:12px 0}
.docfig{margin:0;border:1px solid var(--line);border-radius:12px;overflow:hidden;background:var(--surface)}
.docfig img{display:block;width:100%;height:auto;background:#fff}
.docfig figcaption{padding:8px 10px;font-size:12px;line-height:1.5;opacity:.85}
.steps li::before{content:counter(s);position:absolute;left:14px;top:11px;width:24px;height:24px;border-radius:50%;
  background:var(--accent);color:#fff;font-size:13px;font-weight:700;display:grid;place-items:center}
.params{width:100%;border-collapse:separate;border-spacing:0;background:var(--surface);border:1px solid var(--line);
  border-radius:14px;overflow:hidden}
.params th,.params td{text-align:left;padding:10px 14px;border-bottom:1px solid var(--line);vertical-align:top}
.params tr:last-child td{border-bottom:0}.params th{font-size:13px;color:var(--muted);font-weight:600}
.tblwrap{overflow-x:auto;-webkit-overflow-scrolling:touch}.tblwrap .params{min-width:640px}.tblwrap .params tbody th{color:var(--text);font-size:15px;white-space:nowrap}
.params td:first-child{min-width:128px}.params code{font-weight:600;color:var(--text)}
.ex{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}
.ex .box{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:14px 16px}
.ex .box h3{font-size:16px;margin:0 0 6px}.ex ol{margin:0;padding-left:20px}
.warn li{margin:4px 0}
.evcard .img{aspect-ratio:16/9;background:var(--accent-soft)}.evcard .img img{width:100%;height:100%;object-fit:cover}
.evph{display:grid;place-items:center;font-size:42px}.evmeta{display:flex;gap:6px;align-items:center;margin-bottom:4px}
.evmeta .dd{font-weight:700;font-size:13px;padding:2px 8px;border-radius:999px;background:var(--accent-soft);color:var(--accent)}
.evmeta .dd.hot{background:#e5484d;color:#fff}.evmeta .pill{font-size:12px;color:var(--muted)}
.evcard .k{font-size:13px;color:var(--muted);margin-top:4px}
.gcards{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(220px,1fr))}
.gcard{background:var(--surface);border:1px solid var(--line);border-radius:16px;overflow:hidden;display:flex;flex-direction:column}
.gcard .th{aspect-ratio:16/9;background:var(--accent-soft) center/cover no-repeat;position:relative}
.gcard .th.v::after{content:"▶";position:absolute;right:10px;bottom:8px;background:rgba(0,0,0,.65);color:#fff;font-size:11px;
  padding:3px 8px;border-radius:99px}
.gcard .b{padding:12px 14px}.gcard .k{font-size:12px;color:var(--accent);font-weight:600}
.gcard .t{display:block;font-weight:600;margin:3px 0 4px;line-height:1.35;font-size:16px}.gcard .s{font-size:13px;color:var(--muted)}
@media (max-width: 640px) {
  .gcards { grid-template-columns: 1fr; gap: 12px; }
  .gcard { padding: 4px; border-radius: 18px; }
  .gcard .b { padding: 14px 16px 16px; }
  .gcard .t { font-size: 18px; line-height: 1.4; }
}
#results .row{display:block}#results .row.on{background:var(--accent-soft)}#results .row.s{font-size:13px;color:var(--muted);padding:8px 14px}
.lpath{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:22px 0}.lpath .k{grid-column:1/-1;font-size:13px;color:var(--muted)}
.lpath a{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:12px 14px;font-weight:600}
.lpath .next{text-align:right}.lpath a:hover{border-color:var(--accent)}
.savebtn{border:1px solid var(--line);background:var(--surface);color:var(--text);border-radius:99px;padding:6px 14px;
  font:inherit;font-size:14px;cursor:pointer;margin:4px 0 10px}.savebtn[aria-pressed="true"]{color:var(--accent);border-color:var(--accent)}
a.read{opacity:.62}a.read .t::after,a.read .kicker::after{content:" · 읽음";font-weight:400;color:var(--muted);font-size:12px}
#saved-list .row{display:flex;justify-content:space-between;align-items:center;gap:12px}
.aiby{font-size:13px;color:var(--muted);margin:2px 0 14px}.aiby a{text-decoration:underline;display:inline-block;padding:10px 4px;margin:-10px -4px}.aiby .ok{color:#248a3d}
.qa{padding:4px 18px 14px;border-radius:var(--r-lg);border:1px solid var(--line);margin:16px 0}.qa h2{margin-top:14px}.qa h3{margin:14px 0 4px;font-size:1rem}.qa p{margin:0}
.optip{border-left:4px solid var(--accent);background:var(--accent-soft);border-radius:12px;padding:12px 16px;margin:14px 0}
.optip b{display:block;margin-bottom:4px}.optip p{margin:0;white-space:pre-line}
.assets{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin:10px 0 26px}
.asset{display:flex;flex-direction:column;gap:4px;background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:8px;color:inherit}
.asset:hover{border-color:var(--accent)}.asset img,.asset .ph{width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;background:var(--bg);display:grid;place-items:center;font-size:40px}
.asset b{font-size:14px;line-height:1.3}.asset small{font-size:12px;color:var(--muted)}
.quick{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 4px}.quick .btn{min-height:44px;display:inline-flex;align-items:center}
/* 홈 '도구별 기초 배우기' — 영상 썸네일 강조 */
.lt-hero{position:relative;display:block;aspect-ratio:16/9;border-radius:12px;overflow:hidden;margin:4px 0 10px;background:#000}
.lt-hero img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .25s}.lt-hero:hover img{transform:scale(1.03)}
.lt-hero::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,transparent 45%,rgba(0,0,0,.65))}
.lt-play{position:absolute;left:50%;top:45%;transform:translate(-50%,-50%);width:52px;height:52px;border-radius:50%;
  background:rgba(255,255,255,.92);color:#111;display:grid;place-items:center;font-size:20px;z-index:1;box-shadow:0 6px 18px rgba(0,0,0,.35)}
.lt-cap{position:absolute;left:12px;right:12px;bottom:10px;color:#fff;font-weight:700;font-size:15px;z-index:1}
.lt-list{list-style:none;padding:0;margin:0}.lt-list li{border-top:1px solid var(--line)}.lt-list li:first-child{border-top:0}
.lt-list a{display:flex;align-items:center;gap:10px;padding:7px 0;min-height:44px}
.lt-th{width:64px;height:36px;border-radius:6px;object-fit:cover;flex:none;background:var(--accent-soft)}
.lt-ph{display:grid;place-items:center;font-size:16px}.lt-t{flex:1;min-width:0;line-height:1.35}
.lt-v{flex:none;font-size:12px;font-weight:600;color:var(--accent);background:var(--accent-soft);border-radius:99px;padding:2px 8px}

/* ═══ 디자인 v2 (2026-11-20) — 'AI 템플릿 티' 걷어내기: 종이 톤 + 단색 포인트 1개 + 헤어라인 구획 + 각진 모서리 ═══
   60% 뉴트럴 배경 · 30% 서피스/선 · 10% 포인트(버밀리온, 3D 뷰포트 선택 하이라이트 느낌). 그림자·그라데이션·뜨는 호버 없음. */
:root{
  --bg:#F7F7F5;--surface:#FFFFFF;--surface-2:#F1F1EE;--text:#1C1917;--text-2:#3A3633;--muted:#6B6661;
  --line:#E2E4E9;--accent:#C2410C;--accent-2:#C2410C;--accent-soft:rgba(194,65,12,.07);
  --glass:rgba(247,247,245,.92);--shadow:none;--shadow-lift:none;--r-lg:6px;--r:6px;--r-sm:4px;--hero:var(--surface);
  --serif:"Noto Serif KR","Nanum Myeongjo",serif;--sans:"Pretendard Variable","Pretendard",-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif;
  --mono:"JetBrains Mono",ui-monospace,"SF Mono",Consolas,monospace;
}
@media (prefers-color-scheme:dark){:root{
  --bg:#121316;--surface:#1A1C20;--surface-2:#16181B;--text:#E8E6E3;--text-2:#C9C6C1;--muted:#8E8A85;
  --line:#2A2D34;--accent:#F97316;--accent-2:#F97316;--accent-soft:rgba(249,115,22,.10);--glass:rgba(18,19,22,.94);
}}
body{font-family:var(--sans);font-feature-settings:"tnum" 0}
h1,h2.sec,.card .t,.cards.lead-grid .card:first-child .t,article h1,article h2,.feat .ft{font-family:var(--serif);font-weight:700;letter-spacing:-.01em}
h2.sec{font-size:21px;margin:44px 0 0;padding-bottom:10px;border-bottom:1px solid var(--text)}
h2.sec a{font-family:var(--sans);font-size:14px}
h2.sec+*{margin-top:0}
/* 데이터 요소는 고정폭 — 버전·마감·개수·분류 */
.badge,.n,small.n,.card .kicker,.card .meta,.gcard .k,.evmeta .dd,.evmeta .pill,.mp-chip,.k,.rank a:before,.stats b,.hero .stats,.dd-mono,time{font-family:var(--mono);letter-spacing:0}
.card .kicker,.gcard .k{text-transform:none;font-size:11.5px;font-weight:500}
/* 모서리·그림자·그라데이션 정리 */
.card,.box,.tile,.board,.links a,.step,article,.rank,.gcard,.acard,.scard,.nl,.srcbox,.updbox,.menupath,.params,.ex .box,.docfig,.lpath a,.fb,dialog.repdlg{
  box-shadow:none!important;border:1px solid var(--line);border-radius:var(--r)}
.btn,.tabs a,nav.domains a,.pager a,.badge,.evmeta .dd,.gcard .th.v::after,.aplay .pl,.doc .pill,.nl button,.nl input,.search input,.iconbtn,.dd summary,.mnav summary,.ddm a,.msec a,.codebar button,.codebar a{border-radius:4px!important}
.ddm{box-shadow:0 1px 0 var(--line)!important;border:1px solid var(--line)!important;border-radius:6px!important}
.logo .mark{box-shadow:none;border-radius:4px}
.logo .w3d{background:none;-webkit-background-clip:initial;background-clip:initial;color:var(--accent)}
header{-webkit-backdrop-filter:none!important;backdrop-filter:none!important;background:var(--glass)!important}
/* 호버: 뜨거나 확대되지 않고 선·명도만 */
.card:hover,.gcard:hover,.evcard:hover{transform:none!important;border-color:var(--text-2)}
.card:hover .img img,.gcard:hover img,.evcard:hover .img img,.wall-item:hover img{transform:none!important;filter:none!important}
.card .img.ph{background:var(--surface-2)}
.evmeta .dd.hot{background:var(--accent);color:#fff}
.btn.primary{background:var(--text);color:var(--bg)}.btn.primary:hover{color:var(--bg);filter:none;background:var(--accent)}
.btn.ghost{color:var(--text);border:1px solid var(--line)}.btn.ghost:hover{border-color:var(--text)}
nav.domains a{border:1px solid var(--line);background:transparent}
nav.domains a.on{background:var(--text);color:var(--bg)}
.tabs a.on,.pager a.on{background:var(--text);border-color:var(--text);color:var(--bg)}
/* 장식 아이콘(이모지) 숨김 — 텍스트 라벨만 */
.mi,.box h3>span[aria-hidden],.evph{display:none!important}
.lt-th.lt-ph{font-size:0}
/* 에디토리얼 리스트: 박스 없이 가로선 */
.rank{background:transparent;border:0;padding:0}
.rank a{border-bottom:1px solid var(--line)}
.rank a:before{font-size:14px;color:var(--muted);font-weight:500}
.links{gap:0!important;border-top:1px solid var(--line)}
.links a{border:0!important;border-bottom:1px solid var(--line)!important;border-radius:0!important;background:transparent;padding:14px 0}
article{max-width:72ch}
/* 홈 v2 */
.intro{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:8px 24px;margin:28px 0 4px;padding-bottom:16px;border-bottom:1px solid var(--line)}
.intro h1{margin:0;font-size:clamp(24px,3.2vw,32px)}
.intro p{margin:4px 0 0;color:var(--muted);font-size:15px;max-width:60ch}
.intro .stats{display:flex;gap:18px;font-size:13px;color:var(--muted)}.intro .stats b{color:var(--text);font-weight:600;margin-right:4px}
.qnav{display:flex;flex-wrap:wrap;gap:0;margin:0;border-bottom:1px solid var(--line)}
.qnav a{padding:12px 16px 12px 0;margin-right:16px;font-size:15px;font-weight:600;color:var(--text-2)}
.qnav a:hover{color:var(--accent)}
.feat{display:grid;grid-template-columns:65fr 35fr;gap:32px;margin-top:20px}
.feat .fmain img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;border-radius:var(--r);background:var(--surface-2)}
.feat .fk{display:block;margin:12px 0 4px;font:500 12px/1 var(--mono);color:var(--accent)}
.feat .ft{display:block;font-size:clamp(20px,2.4vw,28px);line-height:1.3}
.feat .fs{color:var(--muted);margin:8px 0 0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.feat ol{list-style:none;margin:0;padding:0;border-top:1px solid var(--text)}
.feat ol li a{display:block;padding:14px 0;border-bottom:1px solid var(--line)}
.feat ol .k{display:block;font-size:11.5px;color:var(--muted);margin-bottom:3px}
.feat ol .t{font-weight:600;line-height:1.4}
.split{display:grid;grid-template-columns:1fr 1fr;gap:32px}
.dlist{list-style:none;margin:0;padding:0}
.dlist li a{display:grid;grid-template-columns:1fr auto;gap:2px 12px;align-items:baseline;padding:12px 0;border-bottom:1px solid var(--line)}
.dlist .t{font-weight:600;line-height:1.4}.dlist .k{grid-column:1;font-size:12px;color:var(--muted)}
.dlist .d{grid-row:1/3;grid-column:2;font:600 13px/1 var(--mono);color:var(--muted);text-align:right;white-space:nowrap}
.dlist .d.hot{color:var(--accent)}
.split h2.sec{margin-top:40px}
details.dd,details.mnav{border:0!important;padding:0!important;margin:0!important;background:none!important}
@media (max-width:820px){.feat,.split{grid-template-columns:1fr;gap:8px}.intro .stats{flex-wrap:wrap}}

/* ═══ 디자인 v3 (2026-11-22) — 참고 소스 'Aigocy' 톤: 징크 뉴트럴 + 레드 포인트 1개, 둥근 알약 버튼, 입체감 있는 부드러운 카드,
   떠 있는 알약형 상단바, 섹션 제목 위 작은 빨간 라벨. 정보 구조(2:1 피처드·리스트)는 v2 그대로. ═══ */
:root{
  --bg:#EDECEC;--surface:#F7F7F7;--surface-2:#E4E4E7;--text:#09090B;--text-2:#3F3F46;--muted:#71717A;
  --line:#D4D4D8;--accent:#FD3A25;--accent-2:#FD3A25;--accent-soft:rgba(253,58,37,.08);--glass:rgba(237,236,236,.86);
  --r-lg:24px;--r:16px;--r-sm:8px;
  --clay:0 7.77px 16px rgba(0,0,0,.06),0 3px 3px rgba(0,0,0,.10),inset 0 -6px 0 rgba(0,0,0,.05),inset 0 3px 0 rgba(255,255,255,.6);
  --clay-dark:inset 0 -3px 0 #080808,inset 0 1px 0 rgba(255,255,255,.30),0 2.77px 2.21px rgba(0,0,0,.12),0 3px 3px rgba(0,0,0,.14),0 12px 10px rgba(0,0,0,.10);
  --sans:"Urbanist","Pretendard Variable","Pretendard",-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",system-ui,sans-serif;
  --serif:var(--sans);
}
@media (prefers-color-scheme:dark){:root{
  --bg:#09090B;--surface:#18181B;--surface-2:#27272A;--text:#FAFAFA;--text-2:#D4D4D8;--muted:#A1A1AA;
  --line:#27272A;--accent:#FF3B26;--accent-2:#FF3B26;--accent-soft:rgba(255,59,38,.12);--glass:rgba(24,24,27,.86);
  --clay:0 7.77px 2.21px rgba(0,0,0,.06),0 3px 3px rgba(0,0,0,.10),inset 0 -6px 0 #111111,inset 0 3px 0 rgba(255,255,255,.06);
}}
body{font-family:var(--sans)}
h1,h2.sec,.card .t,.feat .ft,article h1,article h2{font-family:var(--sans);font-weight:700;letter-spacing:-.02em}
/* 떠 있는 알약형 상단바 */
header{background:var(--bg)!important;border-bottom:0!important;padding-top:12px}
header .top{background:var(--surface);border-radius:99px;padding:6px 8px 6px 18px;box-shadow:var(--clay)}
header nav.domains{padding:10px 4px 2px}
/* 섹션 제목: 위에 빨간 점 라벨 느낌, 아래 굵은 선 대신 여백 */
h2.sec{border-bottom:0;padding-bottom:0;margin:56px 0 18px;font-size:clamp(24px,3vw,32px)}
h2.sec::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--accent);margin-right:10px;align-self:center;flex:none}
h2.sec{justify-content:flex-start}h2.sec a{margin-left:auto}
/* 카드·패널: 둥글고 입체적 (테두리 대신 부드러운 그림자) */
.card,.box,.tile,.board,.step,article,.gcard,.acard,.scard,.nl,.srcbox,.updbox,.menupath,.ex .box,.docfig,.lpath a,.fb,dialog.repdlg{
  border:0!important;border-radius:var(--r-lg)!important;box-shadow:var(--clay)!important;background:var(--surface)}
.card .img,.gcard .th,.feat .fmain img,.wall-item{border-radius:calc(var(--r-lg) - 8px)}
.card .img{margin:8px 8px 0;border-radius:16px}
.card:hover,.gcard:hover,.evcard:hover{border-color:transparent}
/* 버튼·탭: 알약 */
.btn,.tabs a,nav.domains a,.pager a,.badge,.evmeta .dd,.nl button,.nl input,.search input,.iconbtn,.dd summary,.mnav summary,.codebar button,.codebar a,.doc .pill{border-radius:99px!important}
.ddm a,.msec a{border-radius:12px!important}.ddm{border-radius:20px!important;box-shadow:var(--clay)!important;border:0!important}
.btn.primary,nav.domains a.on,.tabs a.on,.pager a.on,.nl button{background:#18181B!important;color:#fff!important;border-color:#18181B!important;box-shadow:var(--clay-dark)}
.btn.primary:hover{background:var(--accent)!important}
.btn.ghost,nav.domains a{background:var(--surface);border:0!important;box-shadow:var(--clay)}
.search input{background:var(--bg);border:0}
/* 홈 v2 블록을 새 톤으로 */
.intro{border-bottom:0;background:var(--surface);border-radius:var(--r-lg);padding:28px;box-shadow:var(--clay);margin-top:20px}
.intro h1{font-size:clamp(28px,4.2vw,48px);line-height:1.08}
.qnav{border-bottom:0;gap:8px;margin:16px 0 0}
.qnav a{margin:0;padding:10px 16px;border-radius:99px;background:var(--surface);box-shadow:var(--clay);font-size:14px}
.feat ol{border-top:0}.feat ol li a{padding:14px 16px;border-bottom:1px solid var(--line)}
.feat>div{background:var(--surface);border-radius:var(--r-lg);box-shadow:var(--clay);padding:8px 4px}
.feat .fmain{display:block}.feat .fk{color:var(--accent)}
.split>section{background:var(--surface);border-radius:var(--r-lg);box-shadow:var(--clay);padding:4px 20px 12px}
.split h2.sec{margin:22px 0 8px;font-size:22px}
.dlist .d.hot{color:#fff;background:var(--accent);padding:4px 8px;border-radius:99px}
.rank a{border-bottom:1px solid var(--line)}
.links{border-top:0}.links a{background:var(--surface)!important;border-radius:var(--r)!important;box-shadow:var(--clay);padding:16px 18px!important;border:0!important;margin-bottom:8px}
footer{background:#09090B;color:#A1A1AA;border-radius:32px 32px 0 0;margin-top:64px}footer a{color:#FAFAFA}
.logo .w3d{color:var(--accent)}

/* ═══ 동적 레이어 (2026-11-22, 참고: Gridx 벤토·티커, Aixor 스크롤 등장) — 움직임 줄이기 설정이면 모두 멈춤 ═══ */
.bento{display:grid;grid-template-columns:2fr 1fr 1fr;grid-auto-rows:minmax(150px,auto);gap:14px;margin-top:20px}
.bento>*{position:relative;background:var(--surface);border-radius:var(--r-lg);box-shadow:var(--clay);padding:22px;overflow:hidden;
  display:flex;flex-direction:column;justify-content:flex-end;transition:transform .35s cubic-bezier(.2,.7,.2,1),background .3s}
.bento .b-intro{grid-row:span 2;justify-content:space-between;gap:14px}
.bento h1{margin:0;font-size:clamp(30px,4.4vw,54px);line-height:1.04;letter-spacing:-.035em}
.bento p{margin:0;color:var(--muted);max-width:46ch}.bento .btn{align-self:flex-start}
.b-lab{font:600 11.5px/1 var(--mono);text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.b-lab::before{content:"";display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--accent);margin-right:7px;vertical-align:1px}
.b-stat b{font:700 clamp(34px,4vw,52px)/1 var(--sans);letter-spacing:-.04em}.b-stat span{color:var(--muted);font-size:14px;margin-top:6px}
.b-tile b{font-size:19px;margin-top:8px}
.b-tile small{display:block;margin-top:6px;font-size:13px;line-height:1.45;opacity:.75}
.bento i{position:absolute;right:16px;top:16px;width:36px;height:36px;border-radius:50%;display:grid;place-items:center;font-style:normal;
  background:var(--bg);transition:transform .35s cubic-bezier(.2,.7,.2,1),background .3s,color .3s}
.bento a:hover{transform:translateY(-3px)}.bento a:hover i{transform:rotate(45deg);background:var(--accent);color:#fff}
.bento .dark{background:#18181B;color:#fff}.bento .dark .b-lab{color:#A1A1AA}.bento .dark i{background:#27272A}
.btn .arr{display:inline-block;transition:transform .3s}.btn:hover .arr{transform:translate(2px,-2px) rotate(45deg)}
.bento a::after,.card::after,.gcard::after,.box::after{content:"";position:absolute;inset:0;pointer-events:none;opacity:0;transition:opacity .3s;
  background:radial-gradient(240px circle at var(--mx,50%) var(--my,50%),rgba(253,58,37,.10),transparent 70%)}
.card,.gcard,.box{position:relative}
.bento a:hover::after,.card:hover::after,.gcard:hover::after,.box:hover::after{opacity:1}
.ticker{margin:16px 0 0;overflow:hidden;border-radius:99px;background:var(--surface);box-shadow:var(--clay);
  -webkit-mask-image:linear-gradient(90deg,transparent,#000 6%,#000 94%,transparent);mask-image:linear-gradient(90deg,transparent,#000 6%,#000 94%,transparent)}
.tk-track{display:flex;gap:18px;align-items:center;width:max-content;padding:13px 0;animation:tk 70s linear infinite;font-size:14px;font-weight:600}
.tk-track span{color:var(--accent)}.ticker:hover .tk-track{animation-play-state:paused}
@keyframes tk{to{transform:translateX(-50%)}}
.rv{opacity:0;transform:translateY(22px) scale(.985);transition:opacity .7s ease,transform .7s cubic-bezier(.2,.7,.2,1)}
.rv.in{opacity:1;transform:none}
.card .img img,.gcard img{transition:transform .8s cubic-bezier(.2,.7,.2,1)!important}
.card:hover .img img,.gcard:hover img{transform:scale(1.04)!important}
@media (max-width:820px){.bento{grid-template-columns:1fr 1fr;grid-auto-rows:minmax(108px,auto);gap:10px}.bento>*{padding:16px}.bento i{width:30px;height:30px;right:12px;top:12px}.bento .b-intro{grid-column:1/-1;grid-row:auto}}
@media (prefers-reduced-motion:reduce){.tk-track{animation:none}.rv{opacity:1;transform:none}.bento a:hover,.bento a:hover i{transform:none}}

/* 페이지 번호: 지금 페이지를 한눈에 — 빨간 원 + 굵게 + 살짝 크게, 나머지는 옅게 (참고: Aigocy·GridX 페이지네이션) */
.pager{gap:8px}
.pager a.pg-num,.pager .pg-nav{background:var(--surface)!important;color:var(--muted)!important;box-shadow:var(--clay)!important;border:0!important;font-weight:600}
.pager a.pg-num{width:44px;height:44px;min-width:44px;padding:0;border-radius:50%!important}
.pager a.pg-num:hover,.pager a.pg-nav:hover{color:var(--text)!important;transform:translateY(-2px)}
.pager a.pg-num.on{background:var(--accent)!important;color:var(--on-accent,#fff)!important;font-weight:800;transform:scale(1.14);
  box-shadow:0 0 0 4px var(--accent-soft),0 8px 18px rgba(253,58,37,.35)!important;pointer-events:none}
.pager .pg-count{font:600 14px/1 var(--mono);color:var(--text)}
.pager .pg-count::first-letter{color:var(--accent)}
.pager .pg-nav.off{opacity:.3;box-shadow:none!important}

/* 화면 모드 버튼 (자동 ◐ → 라이트 ☀ → 다크 ☾) */
.themebtn{border:0;background:none;cursor:pointer;font:inherit}
.themebtn span{display:none;font-size:18px;line-height:1}
html:not([data-theme]) .th-auto,html[data-theme=light] .th-light,html[data-theme=dark] .th-dark{display:inline}

/* 모바일 검색: 누르면 상단바 전체 폭으로 펼치고, 결과는 상단바 바로 아래 고정 창으로 (스크롤 위치와 상관없이 보이게, 2026-11-23) */
header .top{position:relative}
@media (max-width:820px){
  .search:focus-within{position:absolute;left:6px;right:6px;top:50%;transform:translateY(-50%);z-index:80;width:auto!important;max-width:none!important}
  .search:focus-within input{width:100%!important;height:44px;font-size:16px;background:var(--surface);box-shadow:var(--clay)}
  .search input{font-size:16px}
  #results:not([hidden]){position:fixed;top:76px;left:10px;right:10px;margin:0!important;max-height:calc(100dvh - 96px);overflow-y:auto;
    z-index:75;border-radius:20px!important;box-shadow:0 18px 50px rgba(0,0,0,.25)!important;background:var(--surface)}
}

/* 검색 결과 페이지 — 통상적인 검색 결과: 종류 탭 · 건수 · 경로 · 제목 · 설명 · 날짜, 검색어 강조 */
.srp{max-width:820px;margin:0 auto}
.srp h1{margin:28px 0 14px}
.srp-form{display:flex;gap:8px}
.srp-form input{flex:1;height:52px;padding:0 20px;font-size:17px;border:0;border-radius:99px;background:var(--surface);box-shadow:var(--clay);color:var(--text)}
.srp-form button{flex:none;white-space:nowrap;height:52px;padding:0 24px;border:0;border-radius:99px;background:#18181B;color:#fff;font-weight:700;font-size:16px;cursor:pointer}
.srp-form button:hover{background:var(--accent)}
.srp-tabs{display:flex;gap:8px;flex-wrap:wrap;margin:18px 0 6px}
.srp-tabs button{min-height:40px;padding:0 16px;border:0;border-radius:99px;background:var(--surface);box-shadow:var(--clay);color:var(--text-2);font:600 14px/1 var(--sans);cursor:pointer}
.srp-tabs button[aria-selected=true]{background:var(--accent);color:#fff}
.srp-tabs button span{font-family:var(--mono);opacity:.75;margin-left:6px}
.srp-meta{color:var(--muted);font-size:14px;margin:10px 0}
.srp-list{list-style:none;margin:0;padding:0}
.srp-list li{padding:18px 4px;border-bottom:1px solid var(--line)}
.srp-list .p{font:500 12.5px/1.3 var(--mono);color:var(--muted)}
.srp-list .p b{color:var(--accent);font-weight:600;font-family:var(--sans);margin-right:6px}
.srp-list a.t{display:block;font-size:19px;font-weight:700;line-height:1.35;margin:5px 0 4px;color:var(--text)}
.srp-list a.t:hover{color:var(--accent);text-decoration:underline}
.srp-list .s{margin:0;color:var(--text-2);font-size:15px;line-height:1.55}
.srp-list .d{font:500 12.5px var(--mono);color:var(--muted);margin-right:6px}
.srp-list mark,.row mark{background:rgba(253,58,37,.16);color:inherit;border-radius:3px;padding:0 1px}
.srp-empty{padding:28px 4px;color:var(--text-2)}.srp-empty ul{margin:8px 0 0;padding-left:20px}
#results .row.all{display:block;font-weight:700;color:var(--accent);border-bottom:1px solid var(--line)}
@media (max-width:640px){.srp-form button{padding:0 18px}.srp-list a.t{font-size:17px}}

/* 기초 가이드 목록 (2026-11-30) — 도구 고르기 → 분류 칩 → 한 줄 목록 · 24개씩 페이지 */
.lt-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px;margin-top:16px}
.lt-tile{display:block;background:var(--surface);border-radius:var(--r-lg);box-shadow:var(--clay);overflow:hidden;transition:transform .25s}
.lt-tile:hover{transform:translateY(-3px)}
.lt-tile img,.lt-tile .gl-ph{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;background:var(--surface-2)}
.lt-b{display:grid;grid-template-columns:1fr auto;gap:2px 8px;padding:12px 14px 14px}
.lt-b b{font-size:17px}.lt-b .n{font:600 12px/1.8 var(--mono);color:var(--muted)}
.lt-g{grid-column:1/-1;font-size:13px;color:var(--muted)}
.gl-chips{position:sticky;top:120px;z-index:5;background:var(--bg);padding:8px 0;margin:8px 0 4px;overflow-x:auto;flex-wrap:nowrap!important}
.gl-chips a{flex:none}
.gl-list{background:var(--surface);border-radius:var(--r-lg);box-shadow:var(--clay);overflow:hidden}
.gl-row{display:grid;grid-template-columns:120px 1fr auto;gap:14px;align-items:center;padding:12px 16px;border-bottom:1px solid var(--line);min-height:84px}
.gl-row:last-child{border-bottom:0}.gl-row:hover{background:var(--accent-soft)}
.gl-row img,.gl-row .gl-ph{width:120px;aspect-ratio:16/9;object-fit:cover;border-radius:10px;background:var(--surface-2);display:block}
.gl-b{display:flex;flex-direction:column;gap:2px;min-width:0}
.gl-k{font:600 11.5px/1.3 var(--mono);color:var(--accent)}
.gl-t{font-weight:700;font-size:16px;line-height:1.35}
.gl-s{font-size:13.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.gl-tags{display:flex;flex-direction:column;gap:4px;align-items:flex-end}
.gl-tag{font:600 11px/1 var(--mono);padding:4px 8px;border-radius:99px;background:var(--surface-2);color:var(--text-2);white-space:nowrap}
.gl-tag.ok{background:rgba(52,199,89,.14);color:#1f8a3a}
.pager .pg-first,.pager .pg-last{min-width:40px;padding:0 10px}
@media (max-width:640px){.gl-row{grid-template-columns:88px 1fr;gap:10px;padding:10px 12px}.gl-row img,.gl-row .gl-ph{width:88px}
  .gl-tags{display:none}.gl-s{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
  .gl-chips{top:112px}.pager .pg-first,.pager .pg-last{display:none}}

.cafe-ask{margin:14px 0 0;padding:12px 16px;border-radius:var(--r);background:var(--surface-2);font-size:15px}
.cafe-ask a{color:var(--accent);font-weight:700}

/* 화면 점검 반영 (2026-12-05, UI UX Pro Max 기준: 대비 4.5:1·터치 44px·본문 12px 이상) */
:root{--muted:#5E5E66;--accent:#C8260F;--accent-2:#C8260F;--on-accent:#fff}
@media (prefers-color-scheme:dark){:root{--muted:#A1A1AA;--accent:#FF3B26;--accent-2:#FF3B26;--on-accent:#09090B}}
/* 대비 점검 (2026-12-10): 다크의 밝은 빨강 위 흰 글씨 3.6:1 → 검은 글씨 5.9:1, 도구 색 링크 2.7:1 → 본문색과 섞어 4.5:1 이상 */
.d.hot,.pg-num.on,.as-btn.pri{color:var(--on-accent)!important}
article[data-tool] a:not([class]),article[data-tool] .crumb a{color:color-mix(in srgb,var(--tool) 55%,var(--text))}
.cafe-ask a{color:var(--text);text-decoration:underline}
.iconbtn{width:44px!important;height:44px!important}
.search input{min-height:44px}
footer .cols a{display:inline-flex;align-items:center;min-height:44px;padding:0 6px}
.gl-k,.gl-tag,.b-lab,.card .kicker,.gcard .k,.lt-b .n,.evmeta .pill{font-size:12px!important}
.pager a.pg-num.on{background:var(--accent)!important}
.tk-track a{display:inline-flex;align-items:center;min-height:44px}
h2.sec a{display:inline-flex;align-items:center;min-height:44px;padding:0 4px}
.k,.lt-v{font-size:12px!important}
.box h3 a,.box .more{display:inline-flex;align-items:center;min-height:44px}
@media (max-width:420px){.mnav-t{display:none}.mnav summary{min-width:44px;justify-content:center}header .top{gap:4px!important;padding-left:12px!important}.logo .word{font-size:18px!important}}
@media (max-width:820px){.search:not(:focus-within){flex:none;width:44px}.search:not(:focus-within) input{width:44px;padding:0 0 0 30px}}
.lt-v{color:var(--text-2)!important;background:var(--surface-2)!important}

/* 정형화 개선 (2026-12-06, taste-skill·UI UX Pro Max 점검): 같은 '흰 카드 → 분홍 요약 → 영상 2개' 틀이 모든 페이지에 반복돼 질림
   → 도구마다 고유 색 띠, 페이지 종류마다 다른 첫 화면 (가이드=큰 영상, 오류=터미널, 비교=도구 칩, 바뀐 점=버전 띠) */
article[data-tool]{border-top:6px solid var(--tool)!important}
article[data-tool] h2::before{color:var(--tool)}
article[data-tool] .lead{background:transparent!important;border-left:4px solid var(--tool);border-radius:0!important;padding:4px 0 4px 16px!important;font-size:18px;line-height:1.65}
/* 기초 가이드: 첫 영상을 크게, 둘째는 아래로 */
.kind-learn .tvids,.kind-learn .vids{grid-template-columns:1fr!important}
.kind-learn h1{font-size:clamp(28px,4vw,44px)}
/* 오류 해결: 오류 메시지를 터미널처럼 */
.errpanel{display:flex;gap:12px;align-items:flex-start;margin:18px 0;padding:18px 20px;border-radius:16px;background:#141418;color:#F3F3F5;
  font:600 15px/1.6 var(--mono);box-shadow:inset 0 0 0 1px #2A2A30;overflow-x:auto}
.errpanel code{background:none;color:inherit;white-space:pre-wrap;word-break:break-word}
.errdot{flex:none;width:12px;height:12px;margin-top:6px;border-radius:50%;background:#FF453A;box-shadow:18px 0 0 #FFD60A,36px 0 0 #32D74B;margin-right:40px}
.kind-fix .lead{border-left-color:#FF453A!important}
/* 툴 비교: 비교하는 도구를 색 칩으로 먼저 */
.tchips{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 2px}
.tchip{display:inline-flex;align-items:center;gap:6px;min-height:32px;padding:0 12px;border-radius:99px;font:700 13px/1 var(--sans);
  background:color-mix(in srgb,var(--tool) 14%,transparent);color:var(--text)}
.tchip::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--tool)}
.kind-compare .lead{background:transparent!important;border-left:4px solid var(--text);border-radius:0!important;padding:4px 0 4px 16px!important}
.kind-compare .tvids{grid-template-columns:repeat(auto-fit,minmax(220px,1fr))!important}
/* 버전별 바뀐 점: 버전 띠 */
.kind-change h1::after{content:"UPDATE";display:inline-block;margin-left:10px;vertical-align:middle;padding:4px 10px;border-radius:99px;
  font:700 12px/1 var(--mono);background:var(--tool);color:#fff}

/* 따라 만들기 (2026-12-06) — 번호 큰 단계 카드, 단계마다 가이드로 */
.pj-meta{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0 12px}
.pj-meta span{font:700 12px/1 var(--mono);padding:7px 11px;border-radius:99px;background:color-mix(in srgb,var(--tool) 14%,transparent)}
.pj-steps{list-style:none;margin:18px 0;padding:0;display:grid;gap:14px;counter-reset:none}
.pj-step{display:grid;grid-template-columns:52px 1fr;gap:14px;align-items:start}
.pj-n{width:52px;height:52px;border-radius:50%;display:grid;place-items:center;font:800 22px/1 var(--sans);color:#fff;background:var(--tool)}
.pj-do{margin:6px 0 10px;font-size:17px;line-height:1.6}
.pj-g{display:grid;grid-template-columns:120px 1fr;gap:12px;align-items:center;padding:10px;border-radius:16px;background:var(--surface-2)}
.pj-g img,.pj-g .gl-ph{width:120px;aspect-ratio:16/9;object-fit:cover;border-radius:10px;display:block}
.pj-g b{display:block;font-size:15px}.pj-g small{display:block;margin-top:2px;font-size:13px;color:var(--muted)}
.pj-card{border-top:6px solid var(--tool)}
@media (max-width:640px){.pj-step{grid-template-columns:40px 1fr}.pj-n{width:40px;height:40px;font-size:18px}.pj-g{grid-template-columns:88px 1fr}.pj-g img,.pj-g .gl-ph{width:88px}}

.tool-hub{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin:6px 0 18px;padding:18px;border-radius:var(--r-lg);
  background:var(--surface);box-shadow:var(--clay);border-top:6px solid var(--tool)}
.tool-hub h3{margin:0 0 8px;font-size:15px;color:var(--tool)}
.tool-hub ul{margin:0;padding-left:18px}.tool-hub li{margin:6px 0;font-size:14.5px;line-height:1.45}
.tool-hub .th-more{display:inline-flex;align-items:center;min-height:44px;font-size:14px;font-weight:700}
.tool-hub p{margin:0;font-size:14.5px}

.about-me{padding:20px 22px;border-radius:var(--r-lg);background:var(--surface);box-shadow:var(--clay);border-left:6px solid var(--accent)}
.about-me p{margin:0 0 12px;line-height:1.75;font-size:16.5px}.about-sign{margin:4px 0 0!important;color:var(--muted);font-weight:700}

/* 작품 그림이 없을 때 (2026-12-09) */
.wph{display:flex;align-items:center;justify-content:center;width:100%;aspect-ratio:16/9;padding:16px;text-align:center;font:800 clamp(18px,2.4vw,26px)/1.2 var(--sans,sans-serif);color:var(--text);background:linear-gradient(135deg,color-mix(in srgb,var(--accent) 14%,transparent),color-mix(in srgb,var(--accent) 4%,transparent));word-break:break-all}
/* AI로 3D 작업 환경 (2026-12-08) */
.as-page{max-width:1180px;margin:0 auto}
.as-hero{padding:8px 0 4px}.as-eyebrow{margin:0;color:var(--accent);font-weight:800;font-size:13px;letter-spacing:.06em}
.as-hero h1{margin:4px 0 8px;font-size:clamp(28px,4vw,40px);line-height:1.15;text-wrap:balance}.as-hero .lead{max-width:68ch;margin:0;padding:0;background:none;border:0;font-size:17px;line-height:1.6;color:var(--muted)}
.as-stats{list-style:none;display:flex;flex-wrap:wrap;gap:8px 20px;padding:0;margin:14px 0 0;font-size:15px;color:var(--muted)}.as-stats b{color:var(--text);font-size:20px;margin-right:2px}
.as-quick{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin:18px 0 0}.as-quick a{display:grid;grid-template-columns:auto 1fr;column-gap:10px;align-items:center;padding:12px 14px;min-height:44px;border:1px solid var(--line,#e5e5e5);border-radius:14px;background:var(--card,transparent);color:var(--text);text-decoration:none}.as-quick a:hover{border-color:var(--text)}.as-quick span{grid-row:span 2;font-size:22px}.as-quick small{color:var(--muted)}
.as-chips{display:flex;gap:8px;overflow-x:auto;padding:18px 0 6px;scrollbar-width:none}.as-chips::-webkit-scrollbar{display:none}
.r-more{margin:12px 0 8px}.r-more>summary{display:inline-flex;align-items:center;min-height:44px;padding:0 18px;border-radius:99px;border:1px solid var(--line);cursor:pointer;font-weight:600;list-style:none}.r-more>summary::-webkit-details-marker{display:none}.r-more[open]>summary{margin-bottom:12px}
[id^="r-"]{scroll-margin-top:130px}
.as-chip{flex:none;display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0 16px;border-radius:99px;border:1px solid var(--line);color:var(--text);text-decoration:none;font-weight:600;transition:background .15s,border-color .15s}
.as-chip b{font-weight:700;color:var(--muted);font-size:13px}.as-chip:hover{border-color:var(--accent)}.as-chip.on{background:var(--text);color:var(--bg);border-color:var(--text)}.as-chip.on b{color:inherit;opacity:.7}
.as-start{margin:18px 0;padding:18px 20px;border-radius:var(--r-lg);background:var(--surface-2)}.as-start h2{margin:0 0 10px;font-size:18px}
.as-steps{counter-reset:s;list-style:none;padding:0;margin:0;display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}
.as-steps li{counter-increment:s;display:grid;gap:4px;padding-left:40px;position:relative;line-height:1.55}.as-steps li::before{content:counter(s);position:absolute;left:0;top:0;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;background:var(--accent);color:#fff;font-weight:800;font-size:14px}
.as-steps span{color:var(--muted);font-size:15px}.as-start .k{margin:12px 0 0;font-size:13px;color:var(--muted)}
.as-tools{display:flex;flex-wrap:wrap;gap:10px;align-items:center;padding:10px 0}
.as-search{flex:1 1 240px}.as-search input{width:100%;min-height:44px;padding:0 14px;border-radius:12px;border:1px solid var(--line);background:var(--surface-2);color:var(--text);font:inherit;font-size:16px}
.as-search input:focus-visible,.as-seg button:focus-visible,.as-chip:focus-visible,.as-btn:focus-visible{outline:3px solid color-mix(in srgb,var(--accent) 55%,transparent);outline-offset:2px}
.as-seg{display:inline-flex;padding:3px;border-radius:12px;background:var(--surface-2);gap:2px}.as-seg button{min-height:38px;padding:0 12px;border:0;border-radius:9px;background:none;color:var(--muted);font:600 14px/1 inherit;cursor:pointer}
.as-seg button[aria-pressed="true"]{background:var(--bg);color:var(--text);box-shadow:0 1px 3px rgba(0,0,0,.15)}
.as-tog{display:inline-flex;align-items:center;gap:8px;min-height:44px;font-size:14px;color:var(--muted);cursor:pointer}.as-tog input{width:20px;height:20px;accent-color:var(--accent)}
.as-count{margin:0;color:var(--muted);font-size:14px}.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.as-sec{margin:26px 0}.as-sh{display:flex;justify-content:space-between;align-items:baseline;gap:12px}.as-sh h2{margin:0 0 12px;font-size:20px}.as-sh a{font-size:14px;white-space:nowrap}
.as-card[hidden],.as-sec[hidden]{display:none!important}
.as-grid{list-style:none;padding:0;margin:0;display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(min(100%,330px),1fr))}
.as-card{display:flex;flex-direction:column;gap:10px;padding:18px;border-radius:var(--r-lg);border:1px solid var(--line);background:var(--surface-2);transition:border-color .15s,box-shadow .2s,transform .2s}
.as-card:hover{border-color:color-mix(in srgb,var(--accent) 45%,var(--line));box-shadow:0 6px 20px rgba(0,0,0,.1);transform:translateY(-2px)}
.as-top{display:flex;flex-direction:column}.as-top h3{margin:0;font-size:18px;line-height:1.3;overflow-wrap:anywhere}.as-own{font-size:13px;color:var(--muted)}
.as-meta{display:flex;flex-wrap:wrap;gap:6px}.as-meta span{display:inline-flex;align-items:center;min-height:26px;padding:0 9px;border-radius:99px;background:var(--bg);font-size:13px;font-weight:600;color:var(--muted)}
.as-lv::before{content:"";width:8px;height:8px;border-radius:50%;margin-right:6px;background:var(--muted)}.as-lv.easy::before{background:#2da44e}.as-lv.mid::before{background:#d4a72c}.as-lv.hard::before{background:#e5534b}
.as-meta .as-ko{background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--text)}
.as-what{margin:0;line-height:1.6;font-size:15px}.as-need{margin:0;font-size:14px;color:var(--muted)}.as-need b,.as-warn b{margin-right:6px;color:var(--text)}
.as-warn{margin:0;padding:8px 10px;border-radius:10px;background:color-mix(in srgb,#E8A400 16%,transparent);font-size:14px;line-height:1.5}
.as-acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:auto;padding-top:4px}.as-btn{display:inline-flex;align-items:center;min-height:44px;padding:0 16px;border-radius:12px;border:1px solid var(--line);color:var(--text);text-decoration:none;font-weight:700;font-size:14px}
.as-btn.pri{background:var(--accent);border-color:var(--accent);color:#fff}.as-btn:hover{border-color:var(--accent)}
.as-answer{margin:0 0 18px;padding:14px 16px;border-left:3px solid var(--accent);background:var(--card,rgba(128,128,128,.06));border-radius:0 10px 10px 0;line-height:1.65}.as-answer b{margin-right:6px}
.as-faq{margin:30px 0}.as-faq details{border-bottom:1px solid var(--line)}.as-faq summary{min-height:48px;display:flex;align-items:center;cursor:pointer;font-weight:700}.as-faq p{margin:0 0 14px;color:var(--muted);line-height:1.6}
@media (prefers-reduced-motion:reduce){.as-card,.as-chip{transition:none}.as-card:hover{transform:none}}
.callout{padding:16px 18px;border-radius:var(--r-lg);border:1px solid var(--line);margin:16px 0}
/* 독학 로드맵 (2026-12-07) */
.rm-weeks{list-style:none;margin:18px 0;padding:0;display:grid;gap:16px}
.rm-week{display:grid;grid-template-columns:52px 1fr;gap:14px;padding:16px;border-radius:var(--r-lg);background:var(--surface-2)}
.rm-week h2{margin:4px 0 4px;font-size:19px}.rm-week p{margin:0 0 8px;color:var(--muted)}
.rm-week ol{margin:0;padding-left:20px}.rm-week li{margin:6px 0}
.rm-cta{display:inline-flex;align-items:center;min-height:44px;padding:0 16px;border-radius:99px;background:var(--tool,var(--accent,#C8260F));color:#fff!important;font-weight:700}
kbd{font:700 13px/1 var(--mono);padding:5px 8px;border-radius:6px;background:var(--surface-2);border:1px solid var(--line)}
"""
CSS_VER = __import__("hashlib").md5(CSS.encode()).hexdigest()[:8]  # 스타일이 바뀌면 주소가 바뀌어 예전 캐시를 안 씀

LOGO_SVG = """<svg class="mark" viewBox="0 0 64 64" width="30" height="30" aria-hidden="true">
<defs><linearGradient id="g3d" x1="10" y1="12" x2="54" y2="54" gradientUnits="userSpaceOnUse">
<stop offset="0" stop-color="#FF8A1E"/><stop offset=".5" stop-color="#F2484F"/><stop offset="1" stop-color="#EC1C7E"/></linearGradient></defs>
<g fill="none" stroke="url(#g3d)" stroke-width="4.4" stroke-linecap="butt" stroke-linejoin="round">
<path d="M13.2 25.6 V21.6 L32 10.8 L43.6 17.4"/>
<path d="M21.6 47.6 L32 53.4 L50.8 42.6 V38.6"/>
<path d="M12.6 25.6 C12.8 21.2 16 19 19.6 19 C23.4 19 26.2 21.8 26.2 25.4 C26.2 29 23.6 31.4 19.6 31.6 M19.6 31.6 C24 31.6 27 34.6 27 38.6 C27 42.6 23.8 45.4 19.6 45.4 C15.6 45.4 12.8 43 12.6 38.6"/>
<path d="M23.4 43.6 C30 38 30.6 22.6 40 20.4 C41 20.2 42 20.1 43 20.1 C48 20.1 51.2 24 51.2 29.4 V34.6 C51.2 39.4 48 42.4 43.4 42.4 H37.6 V28.6"/>
</g></svg>"""

# 평소 말 → 가이드에 쓰인 말 (검색어 한 단어씩 바꿔 찾음). AI 관리자도 못 찾은 검색어를 보고 여기에 더함
SEARCH_SYNONYMS = {
    "울퉁불퉁": "remesh", "지저분": "cleanup", "구멍": "fill holes", "겹친": "merge by distance",
    "폴리곤": "decimate", "가볍게": "decimate", "최적화": "optimizer", "용량": "decimate",
    "펴기": "uv", "펼치기": "uv", "언랩": "unwrap", "텍스처": "texture", "재질": "material", "매테리얼": "material",
    "굽기": "bake", "베이크": "bake", "노멀": "normal", "리토폴": "retopology", "토폴로지": "retopology",
    "뼈대": "rig", "리깅": "rig", "애니": "animation", "가져오기": "import", "불러오기": "import", "내보내기": "export",
    "glb": "gltf", "렌더링": "render", "조명": "light", "그림자": "shadow", "두께": "solidify", "대칭": "mirror",
    "구부리기": "bend", "휘기": "bend", "느려요": "performance", "멈춤": "crash", "튕김": "crash", "깨짐": "artifact",
}
SEARCH_STOP = ["너무", "많음", "많아요", "많은", "어떻게", "해요", "하는법", "하는", "방법", "법", "안됨", "안돼요", "왜", "돼요",
               "고치기", "고쳐요", "하기", "좀", "에서", "모델", "모델이", "ai로", "만든", "생성"]

AI_CHIPS = [("ai-3d/", "AI 3D 시작하기"), ("ai-setup/", "AI 작업 환경 만들기"), ("ai-made/", "AI로 만든 3D 웹·툴"), ("radar/", "AI 3D 레이더")]

SEARCH_JS = ""  # 검색은 static/search.js (한/영 자판 변환·여러 단어·키보드 이동)


OG_V = "?v=20261220"  # 공유 카드를 다시 그리면 올림 — 카카오톡·페이스북이 예전 이미지를 캐시해 둠 (12/20 새 로고)


def og_default(domain: str = "") -> str:
    """대표 이미지가 없을 때 공유 미리보기 카드 (static/og/, make_og.py 로 생성)."""
    return f'<meta property="og:image" content="{BASE_URL}/og/{DOMAIN_SLUG.get(domain, "default")}.png{OG_V}">'            '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'


def page(title: str, body: str, root: str, domain_on: str = "", desc: str = SITE_DESC, canonical: str = "",
         extra_head: str = "") -> str:
    # AI 3D 중심 운영(2026-12-10): AI 3D 바로가기를 맨 앞에, 분야도 AI 3D 먼저
    here = canonical.removeprefix(BASE_URL + "/")
    ai_on = next((u for u, _ in AI_CHIPS if here.startswith(u)), "")  # 지금 보는 AI 3D 페이지 칩을 켬
    ai = "".join(f'<a href="{root}{u}"{" class=" + chr(34) + "on" + chr(34) + " aria-current=" + chr(34) + "page" + chr(34) if u == ai_on else ""}>{t}</a>'
                 for u, t in AI_CHIPS)
    doms = sorted(board_domains(), key=lambda d: d != "AI 3D")
    # 소식 분야 칩은 소식 게시판·글에서만 다 보이고, 다른 페이지에선 '소식' 하나로 (12/20: 검색 제외인 게시판으로 가는 링크 1,476개 → 페이지당 1개)
    nav = ai + ("".join(f'<a href="{root}{cat_url(d)}" class="{"on" if d == domain_on else ""}">{e(d)}</a>' for d in doms)
                if domain_on else (f'<a href="{root}{cat_url(doms[0])}">소식</a>' if doms else ""))
    if desc == SITE_DESC and root:  # 하위 페이지가 사이트 기본 설명을 그대로 쓰면 구글이 중복으로 봄 → 페이지 제목을 앞에
        desc = f"{title.rsplit(' - ', 1)[0]} — {SITE_DESC}"
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc[:150])}">
{f'<link rel="canonical" href="{e(canonical)}">' if canonical else ''}
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc[:150])}">
<meta property="og:site_name" content="{SITE_TITLE}"><meta name="twitter:card" content="summary_large_image">
{extra_head}
{og_default(domain_on) if 'og:image' not in extra_head else ''}
{head_scripts()}
<link rel="alternate" type="application/rss+xml" title="{SITE_TITLE}" href="{root}feed.xml">
<meta name="theme-color" content="#EDECEC" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#09090B" media="(prefers-color-scheme: dark)">
<link rel="icon" href="{root}favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&family=Urbanist:wght@500;600;700&display=swap">
<script>try{{var t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}}catch(e){{}}</script>
<link rel="stylesheet" href="{root}assets/style.css?v={CSS_VER}"></head><body>
<a class="skip" href="#main">본문으로 건너뛰기</a>
<header><div class="wrap"><div class="top"><a class="logo" href="{root}" aria-label="{SITE_TITLE} 홈">{LOGO_SVG}<span class="word" aria-hidden="true"><span class="w3d">3d</span><span class="wflow">flow</span><span class="whub">hub</span></span></a>
{site_nav(root)[0]}
<div class="search" role="search"><input id="q" type="search" placeholder="Blender, 언리얼, 가우시안…" aria-label="사이트 검색"></div>{nav_tail(root)}</div>
<nav class="domains" aria-label="분야"><a href="{root}" class="{"on" if not domain_on and not ai_on else ""}">전체</a>{nav}</nav></div></header>
<main class="wrap" id="main"><div id="results" class="board" hidden style="margin-top:20px" aria-live="polite"></div>{body}</main>
<footer><div class="wrap"><div class="cols"><a href="{root}about/">소개</a><a href="{root}showcase/">이번 주 작품</a><a href="{root}resources/">추천 자료</a><a href="{root}weekly/">주간 요약</a>
<a href="{root}feed.xml">RSS 구독</a><a href="{CAFE_URL}" target="_blank" rel="noopener">네이버 카페</a><a href="{root}contact/">문의</a><a href="{root}privacy/">개인정보처리방침</a></div>
© {datetime.now():%Y} {SITE_TITLE} · 3D를 배우고 나누는 사람들을 위한 큐레이션 · 원문 저작권은 각 출처에 있습니다 · {mail_link()}</div></footer>
<script>const ROOT="{root}";(function(){{var SECS=["learn","manual","compare","guide","fix","changes","assets","recipes","resources","weekly","showcase","ai-made","ai-setup","radar"];var sec=location.pathname.split("/").filter(function(x){{return SECS.indexOf(x)>-1}})[0]||"";
document.querySelectorAll("[data-sec]").forEach(function(a){{if(a.dataset.sec===sec)a.classList.add("on")}});
document.querySelectorAll("[data-secs]").forEach(function(s){{if(s.dataset.secs.split(" ").indexOf(sec)>-1)s.classList.add("on")}});
var dds=document.querySelectorAll("details.dd,details.mnav");dds.forEach(function(d){{d.addEventListener("toggle",function(){{if(d.open)dds.forEach(function(o){{if(o!==d)o.open=false}})}})}});
document.addEventListener("click",function(ev){{dds.forEach(function(d){{if(d.open&&!d.contains(ev.target))d.open=false}})}});
document.addEventListener("keydown",function(ev){{if(ev.key==="Escape")dds.forEach(function(d){{d.open=false}})}});}})();</script><script src="{root}search.js?v={ASSET_VER['search.js']}" defer></script><script src="{root}user.js?v={ASSET_VER['user.js']}" defer></script></body></html>"""


SITE_MENU = [
    ("배우기", [("learn/", "📚", "기초 가이드", "영상·단계부터 옵션 전체·값 비교까지"),
               ("projects/", "🪑", "따라 만들기", "가이드를 엮어 결과물 하나 완성"),
               ("compare/", "⚖️", "툴 비교", "같은 작업을 툴마다 어떻게"),
               ("guide/", "🧭", "도구별 정리", "도구별 소식·자료 한곳에")]),
    ("문제 해결", [("fix/", "🛠", "오류 해결", "오류 메시지로 원인과 해결"),
                 ("changes/", "🆕", "버전별 바뀐 점", "새 버전에서 달라진 것")]),
    ("AI 3D", [("ai-3d/", "🧊", "AI 3D 시작하기", "AI 3D란? 도구 비교와 만드는 순서"),
               ("ai-setup/", "🧩", "AI로 3D 작업 환경 만들기", "블렌더·언리얼 MCP·스킬·로컬 AI 3D 생성"),
               ("ai-setup/license/", "⚖️", "AI 3D 라이선스 한눈에", "상업 사용·한국 적용·필요한 VRAM 비교"),
               ("ai-setup/pipeline-map/", "🏭", "3D 자동화 공정 지도", "CAD·사진 → 최적화·UV·베이크 단계별 도구"),
               ("ai-made/", "🤖", "AI로 만든 3D 웹·툴", "AI와 혼자 만든 3D 웹·게임·애드온, 매일 업데이트"),
               ("radar/", "🛰️", "AI 3D 레이더", "지금 뜨는 3D AI 모델·데모·오픈소스")]),
    ("자료", [("assets/", "🎁", "무료 에셋", "텍스처·재질·HDRI"),
             ("resources/", "📎", "추천 자료", "강의·도구·커뮤니티")]),
    ("소식", [("events/", "🏆", "공모전·게임 잼", "공모전·게임 잼·3D 챌린지·행사 일정"),
             ("weekly/", "🗓️", "주간 요약", "한 주의 핵심만"),
             ("showcase/", "🎨", "이번 주 작품", "눈여겨볼 작업물"),
             ("feed.xml", "📡", "RSS 구독", "새 글을 받아보기")]),
    ("커뮤니티", [(CAFE_URL, "☕", "네이버 카페", "3ds Max 클럽 — 2004년부터 3D 실무자 모임")]),
]


_MENU_CACHE: list | None = None


def section_count(u: str) -> int | None:
    """메뉴 항목에 실제 콘텐츠가 몇 개인지 (모르면 None = 항상 표시). 0 이면 메뉴에서 자동으로 숨김."""
    try:
        if u == "manual/":
            import manual
            return len(manual.load_all())
        if u == "ai-setup/":
            import aisetup
            return len(aisetup.load())
        if u == "ai-made/":
            import showcase
            return sum(1 for i in showcase.auto_items() if i.get("kind") == "web")
        if u == "radar/":
            import radar
            return len(radar.load())
        if u == "events/":
            import events
            return len(events.load_all())
        if u == "compare/":
            import compare
            return len(visible_compares())
        if u == "projects/":
            import projects
            return len(projects.load_all())
        if u in ("fix/", "changes/"):
            import refs
            return len(refs.load("fix" if u == "fix/" else "change"))
        if u == "recipes/":
            import recipes
            return len(recipes.load_all())
    except Exception:  # noqa: BLE001
        return None
    return None


def site_menu() -> list:
    """SITE_MENU + 스스로 진화: 빈 섹션은 숨기고, AI 관리자가 정한 묶음·항목 순서와 설명(config site_menu)을 반영."""
    global _MENU_CACHE
    if _MENU_CACHE is not None:
        return _MENU_CACHE
    cfg = core.load_config().get("site_menu") or {}
    order, desc, gorder = cfg.get("order") or {}, cfg.get("desc") or {}, cfg.get("group_order") or []
    out = []
    for name, links in SITE_MENU:
        links = [(u, ic, t, desc.get(u, d)) for u, ic, t, d in links if section_count(u) != 0]
        rank = {u: i for i, u in enumerate(order.get(name, []))}
        links.sort(key=lambda x: rank.get(x[0], 99))
        if links:
            out.append((name, links))
    grank = {g: i for i, g in enumerate(gorder)}
    out.sort(key=lambda g: grank.get(g[0], 99))
    _MENU_CACHE = out
    return out


def site_nav(root: str) -> str:
    """상단 메뉴: 묶음 4개 + 펼침 메뉴(데스크톱) / '메뉴' 시트(모바일). 같은 데이터로 둘 다 — 항목이 늘어도 잘리지 않음."""
    def items(links):
        return "".join(f'<a href="{u if u.startswith("http") else root + u}"'
                       + (' target="_blank" rel="noopener"' if u.startswith("http") else f' data-sec="{u.split("/")[0]}"') + f'><span class="mi" aria-hidden="true">{ic}</span>'
                       f'<span><b>{e(t)}</b><small>{e(d)}</small></span></a>' for u, ic, t, d in links)
    desk = "".join(f'<details class="dd"><summary data-secs="{" ".join(u.split("/")[0] for u, *_ in links)}">{e(name)}'
                   f'</summary><div class="ddm" role="menu">{items(links)}</div></details>' for name, links in site_menu())
    sheet = "".join(f'<div class="msec"><h2>{e(name)}</h2>{items(links)}</div>' for name, links in site_menu())
    return f'<nav class="topnav" aria-label="사이트">{desk}</nav>', sheet


def nav_tail(root: str) -> str:
    """검색창 오른쪽: 저장(아이콘) + 모바일 '메뉴' 시트."""
    sheet = site_nav(root)[1]
    return (f'<button class="iconbtn themebtn" type="button" aria-label="화면 모드: 자동" title="화면 모드 (자동 → 라이트 → 다크)">'
            f'<span class="th-auto" aria-hidden="true">◐</span><span class="th-light" aria-hidden="true">☀</span><span class="th-dark" aria-hidden="true">☾</span></button>'
            f'<a class="iconbtn" href="{root}saved/" aria-label="저장한 글" title="저장한 글">☆</a>'
            f'<details class="mnav"><summary aria-label="메뉴 열기"><span aria-hidden="true">☰</span><span class="mnav-t"> 메뉴</span></summary>'
            f'<div class="sheet"><div class="sheet-in">{sheet}<div class="msec"><a href="{root}about/">소개</a>'
            f'<a href="{root}contact/">문의</a></div></div></div></details>')


def site_ld() -> str:
    """홈 JSON-LD: 사이트 이름·설명·언어·다루는 주제 — 검색엔진·AI 검색이 사이트 성격을 확실히 알게 (2026-11-10)."""
    topics = ["3D modeling", "Blender", "3ds Max", "Maya", "Houdini", "ZBrush", "Substance 3D", "Unreal Engine", "Unity",
              "NVIDIA Omniverse", "Pixyz Studio", "VFX", "Gaussian Splatting", "AI 3D", "3D 모델링 기초", "3D 툴 독학"]
    data = [{"@context": "https://schema.org", "@type": "WebSite", "name": SITE_TITLE, "alternateName": ["3D플로우허브", "3D Flow Hub"],
             "url": BASE_URL + "/", "inLanguage": "ko-KR", "description": SITE_DESC},
            {"@context": "https://schema.org", "@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/",
             "logo": f"{BASE_URL}/favicon.svg", "description": "AI로 3D 작업하는 법을 정리하는 한국어 사이트 — 3D 생성 AI·MCP 소식, AI 3D 작업 환경 만들기, AI로 만든 3D 웹·툴, "
             "AI 3D 레이더, AI 결과물을 다듬는 툴별 기초 가이드·툴 비교·오류 해결", "knowsAbout": topics,
             "sameAs": ["https://github.com/HEO-J-H/3dflowhub"]}]
    return f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>'


def write_llms_txt(learn_guides: list[dict]) -> None:
    """llms.txt — AI 검색(ChatGPT·Claude·Perplexity·구글 AI)이 사이트를 읽을 때 보는 안내 (llmstxt.org 형식).
    핵심 페이지를 사람 말로: 무엇이 있고 어디서 시작하면 되는지. 소식 요약은 넣지 않음(검색 노출도 제외한 것)."""
    by_tool: dict[str, list] = defaultdict(list)
    for g in learn_guides:
        by_tool[g["tool"]].append(g)
    lines = [f"# {SITE_TITLE}", "",
             "> AI로 3D 작업하는 법을 정리하는 한국어 사이트. 3D 생성 AI·가우시안 스플래팅·블렌더/언리얼 MCP 소식을 매일 정리하고, "
             f"AI 3D 작업 환경 만들기({BASE_URL}/ai-setup/), AI로 만든 3D 웹·툴({BASE_URL}/ai-made/), AI 3D 레이더({BASE_URL}/radar/)를 운영합니다. "
             "AI 결과물을 다듬는 3ds Max·Blender·Maya·Houdini·ZBrush·Substance 3D·Unreal·Unity·NVIDIA Omniverse·Pixyz 의 "
             "기본 기능을 영상과 따라 하기, 옵션 전체 표, Blender 값 비교 렌더로 설명하고, 같은 작업의 툴별 비교와 오류 메시지별 해결법을 "
             "정리합니다. 공식 문서를 근거로 쓰고, 틀린 내용은 페이지의 제보 버튼으로 고칩니다.", "",
             "## 직접 정리한 비교·모음 (매일 갱신)",
             f"- [AI 3D란? 도구 비교와 시작하는 법]({BASE_URL}/ai-3d/): Meshy·Tripo·TRELLIS·Hunyuan3D 등 가격·상업 사용·필요 사양 비교, 만든 뒤 Blender·3ds Max에서 다듬는 순서",
             *[f"- [{t.split(' — ')[0]}]({BASE_URL}/ai-setup/{k}/): {dsc}" for k, _, t, dsc in AISETUP_PAGES],
             f"- [AI 3D 도구 라이선스 한눈에]({BASE_URL}/ai-setup/license/): TRELLIS·Hunyuan3D 등 상업 사용·한국 적용·VRAM 비교표",
             f"- [3D 자동화 공정 지도]({BASE_URL}/ai-setup/pipeline-map/): CAD·사진·스캔에서 게임용 3D까지 단계별 도구와 라이선스",
             f"- [AI 3D 레이더]({BASE_URL}/radar/): 허깅페이스·GitHub·Civitai·Kaggle 의 3D 생성 AI 모델·데모·오픈소스, 상업 사용 여부",
             f"- [공모전·게임 잼]({BASE_URL}/events/): 국내 공모전·해외 게임 잼·3D 챌린지·행사, 마감 임박 순",
             "", "## 그 밖의 페이지",
             f"- [기초 가이드 전체]({BASE_URL}/learn/): 툴별 기능 설명 — 영상·따라 하기·옵션 전체",
             f"- [버전별 바뀐 점]({BASE_URL}/changes/): 공식 릴리스 노트 근거",
             f"- [무료 에셋]({BASE_URL}/assets/): CC0 텍스처·HDRI·3D 모델", "", "## 공식 문서로 확인한 기초 가이드 (대표)"]
    learn_guides = [g for g in learn_guides if guide_indexed(g)]  # 검색 제외한 가이드는 AI 에게도 소개하지 않음
    by_tool = defaultdict(list)
    for g in learn_guides:
        by_tool[g["tool"]].append(g)
    for tool, gs in sorted(by_tool.items(), key=lambda kv: -len(kv[1])):
        if len(gs) < 3:
            continue
        lines.append(f"### {tool} ({len(gs)}개)")
        for g in sorted(gs, key=lambda g: (not g.get("grounded"), g["id"]))[:8]:
            lines.append(f"- [{g['title']}]({BASE_URL}/{learn_url(g)}): {(g.get('summary') or '')[:90]}")
    (OUT / "llms.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def kst_date(ts: str) -> str:
    """수집 시각(UTC) → 한국 날짜 'YYYY-MM-DD'. 한국 0~9시에 모은 글이 전날로 보이던 문제."""
    if not ts:
        return ""
    try:
        from zoneinfo import ZoneInfo
        d = datetime.fromisoformat(ts)
        if d.tzinfo is None:
            return ts[:10]
        return d.astimezone(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d")
    except ValueError:
        return ts[:10]


def fallback_thumb(p: dict) -> str:
    """대표 이미지가 없는 글: 도구 이름 카드(static/og/tool-*.png, make_og.py) → 없으면 분야 카드. 사이트 루트 기준 경로."""
    from make_og import tool_slug
    tool = p.get("category") or ""
    if tool and (ROOT / "static" / "og" / f"tool-{tool_slug(tool)}.png").exists():
        return f"og/tool-{tool_slug(tool)}.png"
    return f"og/{DOMAIN_SLUG.get(p.get('domain'), 'default')}.png"


def row(p: dict, root: str) -> str:
    img = (p.get("media") or {}).get("image")
    thumb = (f'<img src="{e(img)}" alt="" loading="lazy" referrerpolicy="no-referrer">' if img
             else f'<img src="{root}{fallback_thumb(p)}" alt="" loading="lazy">')
    return (f'<a class="row" href="{root}p/{p["id"]}.html">{thumb}<span><span class="t">{e(p["title_ko"])}</span><br>'
            f'<span class="s">{e(p.get("summary") or "")}</span></span>'
            f'<span class="side"><span class="badge">{e(p.get("category") or "기타")}'
            f'{" · " + e(p["topic"]) if p.get("topic") else ""}</span>'
            f'<span class="date">{kst_date(p.get("collected_at") or "")}</span></span></a>')


MIN_INDEXABLE = 3  # 글이 이보다 적은 하위 게시판은 noindex (얇은 페이지가 사이트 품질 평가를 떨어뜨리지 않도록)


def video_date(ts: str) -> str:
    """VideoObject.uploadDate: 날짜만·빈 값도 항상 시간대까지 붙은 ISO 8601 (Search Console 'uploadDate 시간대 누락·값 잘못됨' 경고 대응)."""
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        d = datetime.now(timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone(timedelta(hours=9)))
    return d.isoformat(timespec="seconds")


def themed_css(css: str) -> str:
    """기기 설정(자동) + 사이트의 라이트/다크 버튼 둘 다 되게: 다크 규칙마다 두 벌을 만듦.
    ① 기기가 다크이고 사용자가 '라이트'를 고르지 않았을 때 ② 사용자가 '다크'를 골랐을 때 (html[data-theme])."""
    out, i, key = [], 0, "@media (prefers-color-scheme:dark){"
    while True:
        j = css.find(key, i)
        if j < 0:
            out.append(css[i:])
            break
        out.append(css[i:j])
        k, depth = j + len(key), 1
        while depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        body = css[j + len(key):k - 1]

        def pre(prefix: str) -> str:
            return re.sub(r"(^|})\s*([^{}@]+)\{", lambda m: m.group(1) + ",".join(
                (prefix if sel.strip() == ":root" else prefix + " " + sel.strip()) for sel in m.group(2).split(",")) + "{", body)
        out.append(key + pre("html:not([data-theme=light])") + "}" + pre("html[data-theme=dark]"))
        i = k
    return ("".join(out) + "\nhtml{color-scheme:light dark}html[data-theme=light]{color-scheme:light}"
            "html[data-theme=dark]{color-scheme:dark}\n")


def card(p: dict, root: str) -> str:
    img = (p.get("media") or {}).get("image")
    pic = (f'<div class="img"><img src="{e(img)}" alt="" loading="lazy" referrerpolicy="no-referrer"></div>' if img
           else f'<div class="img"><img src="{root}{fallback_thumb(p)}" alt="" loading="lazy"></div>')
    return (f'<a class="card" href="{root}p/{p["id"]}.html">{pic}<div class="body">'
            f'<span class="kicker">{e(p.get("category") or p["domain"])}{" · " + e(p["topic"]) if p.get("topic") else ""}</span>'
            f'<span class="t">{e(p["title_ko"])}</span><span class="s">{e(p.get("summary") or "")}</span>'
            f'<span class="meta">{kst_date(p.get("collected_at") or "")}</span></div></a>')


def page_views() -> dict[str, int]:
    """GitHub Pages 글별 조회수 (GoatCounter → memory/performance.json)."""
    perf = core._load_json(core.ROOT / "memory" / "performance.json", {})
    return {k: v.get("views", 0) for k, v in ((perf.get("pages") or {}).get("posts") or {}).items()}


def popular(posts: list[dict], n: int = 8, days: int = 30) -> list[dict]:
    """많이 본 글: 최근 N일 조회수 순. 조회 데이터가 부족하면 이미지·요약이 있는 최신 글로 채움."""
    views = page_views()
    cutoff = (datetime.now() - __import__("datetime").timedelta(days=days)).strftime("%Y-%m-%d")
    recent = [p for p in posts if (p.get("collected_at") or "") >= cutoff] or posts
    ranked = sorted([p for p in recent if views.get(p["id"]) or p.get("pick")],
                    key=lambda p: -(views.get(p["id"], 0) + (20 if p.get("pick") else 0)))  # 추천 가산
    filler = [p for p in recent if p not in ranked and (p.get("media") or {}).get("image")]
    return (ranked + filler + [p for p in recent if p not in ranked and p not in filler])[:n]


def iso_tz(s: str) -> str:
    """구조화 데이터용 날짜 — 시간대가 빠지면 Google 이 다르게 해석하므로 오프셋을 꼭 붙임 (없으면 UTC)."""
    s = (s or "").strip().replace("Z", "+00:00")
    if not s:
        return ""
    if len(s) == 10:
        return s
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return s[:19]
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat(timespec="seconds")


def iso_week(p: dict) -> str:
    try:
        y, w, _ = datetime.fromisoformat(kst_date(p.get("collected_at") or "")).isocalendar()
        return f"{y}-W{w:02d}"
    except ValueError:
        return ""


def page_window(n: int, total: int, block: int = 10) -> list:
    """보여 줄 페이지 번호 — 현재 쪽이 속한 10쪽 묶음 (1~10, 11~20 …). 게시판에서 가장 흔한 방식 (2026-11-30 사장님 요청)."""
    start = (n - 1) // block * block + 1
    return list(range(start, min(total, start + block - 1) + 1))


def pager_html(n: int, total: int, href) -> str:
    """페이지 이동: « 처음 · ‹ 이전 · 1 2 3 … 10 · 다음 › · 끝 » (현재 쪽은 빨간 원), 휴대폰에선 '7 / 24'."""
    if total <= 1:
        return ""

    def nav(k: int, label: str, cls: str, aria: str, rel: str = "") -> str:
        if k < 1 or k > total or k == n:
            return f'<span class="pg-nav off {cls}" aria-hidden="true">{label}</span>'
        r = f' rel="{rel}"' if rel else ""
        return f'<a class="pg-nav {cls}" href="{href(k)}"{r} aria-label="{aria}">{label}</a>'
    items = [nav(1, "«", "pg-first", "처음 페이지"), nav(n - 1, "‹ 이전", "", "이전 페이지", "prev")]
    for k in page_window(n, total):
        items.append(f'<a class="pg-num on" href="{href(k)}" aria-current="page">{k}</a>' if k == n
                     else f'<a class="pg-num" href="{href(k)}" aria-label="{k}페이지">{k}</a>')
    items.append(f'<span class="pg-count">{n} / {total}</span>')
    items += [nav(n + 1, "다음 ›", "", "다음 페이지", "next"), nav(total, "»", "pg-last", f"마지막 페이지 ({total})")]
    return f'<nav class="pager" aria-label="페이지 이동">{"".join(items)}</nav>'


def board_pages(posts: list[dict], out_dir: Path, root: str, title: str, header: str, domain_on: str,
                indexable: bool = True, header_more: str | None = None) -> None:
    if out_dir.resolve().is_relative_to((OUT / "c").resolve()):
        indexable = False  # 분야별 소식 게시판 = 요약 목록 → 검색 노출 제외 (링크는 따라감)
    """게시판 목록 (페이지네이션: index.html, page/2/ ...)."""
    pages = [posts[i:i + PAGE_SIZE] for i in range(0, max(len(posts), 1), PAGE_SIZE)] or [[]]
    for n, chunk in enumerate(pages, 1):
        r = root + ("../../" if n > 1 else "")
        base = f"{r}{out_dir.relative_to(OUT).as_posix()}/"
        pager = pager_html(n, len(pages), lambda k: base + ("" if k == 1 else f"page/{k}/"))
        head = header if n == 1 or header_more is None else header_more
        if n > 1:
            head = head.replace("</h1>", f' <small class="pgn">{n}쪽</small></h1>', 1)
        body = head.replace("{ROOT}", r) + '<div class="board">' + ("".join(row(p, r) for p in chunk)
                                                                       or '<div class="row">아직 글이 없습니다.</div>') \
            + f'</div>{pager}'
        d = out_dir if n == 1 else out_dir / "page" / str(n)
        d.mkdir(parents=True, exist_ok=True)
        # 12/22: 2쪽 이후 목록은 요약 글 링크만 있는 얇은 쪽 — 검색 제외 (사이트맵에 17쪽이 올라가 있었음)
        robots = "" if indexable and n == 1 else '<meta name="robots" content="noindex,follow">'
        rel = d.relative_to(OUT).as_posix()
        if rel == "." and n == 1:  # 홈: 브랜드 + 무엇을 하는 사이트인지 (검색 결과 제목)
            full = f"{SITE_TITLE} — AI로 3D 작업하기, 기초 툴부터 최신 AI까지"  # 사장님 결정 (2026-12-10): AI 3D 중심 운영
            robots += site_ld()
        else:  # 2쪽 이후 제목 중복 방지
            full = f"{title}{f' {n}페이지' if n > 1 else ''} - {SITE_TITLE}"
        canonical = f"{BASE_URL}/" + ("" if rel == "." else quote(rel) + "/")
        (d / "index.html").write_text(page(full, body, r, domain_on, extra_head=robots, canonical=canonical),
                                      encoding="utf-8")


def build_about(posts: list[dict], by_dom: dict, by_cat: dict) -> None:
    d = OUT / "about"
    d.mkdir(exist_ok=True)
    ko = {"3D DCC": "블렌더·마야·3ds Max 같은 3D 모델링·렌더링·애니메이션 툴", "Game Engine": "언리얼·유니티·고도 같은 게임 엔진과 게임 제작",
          "VFX": "시각 효과·합성·모션 그래픽", "AI 3D": "3D 생성 AI·가우시안 스플래팅·NeRF·연구 논문"}
    domains = "".join(
        f'<div class="step"><span aria-hidden="true" style="font-size:28px">{e(DOMAIN_ICON[x])}</span><b>{e(x)}</b>'
        f'<span>{e(ko.get(x) or core.DOMAIN_META.get(x, {}).get("about", ""))}</span></div>' for x in board_domains())
    # 검증 방식은 실제 숫자로 (12/20 애드센스 재신청 전 — '누가 어떻게 확인했나'를 보여 줌)
    import refs as _refs
    gs_all = visible_guides()
    n_doc = sum(1 for g in gs_all if g.get("checked_at"))
    fx_all = _refs.load("fix")
    n_run = sum(1 for x in fx_all if x.get("verified"))
    n_src = sum(1 for x in fx_all if x.get("error_source"))
    n_fix_hidden = sum(1 for x in fx_all if _refs.fix_hidden(x, _searched()))
    import compare as _cmp
    n_cmp_hidden = len(_cmp.load_all()) - len(visible_compares())
    verify = (f'<h2 class="sec">어떻게 확인하나요</h2><ul>'
              f'<li><b>기초 가이드</b> — 각 기능의 공식 문서 본문과 메뉴 이름·단계를 대조합니다. 지금 {len(gs_all):,}개 중 <b>{n_doc:,}개</b>가 대조를 마쳤고, '
              '모든 가이드 위에 근거(공식 문서 본문인지, 링크·영상인지)와 작성일을 표시하고, 대조 전인 글은 원칙적으로 검색 결과에 올리지 않습니다.</li>'
              f'<li><b>오류 해결</b> — Blender 오류는 실제로 실행해 재현·해결을 확인합니다(<b>{n_run}개</b>). 오류 메시지 원문은 공식 포럼·GitHub 이슈에서 실제로 나온 문구인지 찾아봅니다'
              f'(<b>{n_src}개</b> 출처 확인). 출처를 못 찾은 {n_fix_hidden}개는 사이트에서 내렸습니다.</li>'
              f'<li><b>툴 비교</b> — 툴마다 적은 메뉴 이름이 공식 문서로 확인한 가이드와 맞는 것만 보여 줍니다. 맞지 않는 {n_cmp_hidden}개는 내렸습니다.</li>'
              '<li><b>링크</b> — 바깥 링크는 매일 살아 있는지 확인하고, 끊긴 자료는 목록에서 뺍니다.</li></ul>')
    body = f"""<div class="doc"><h1>AI로 3D 작업하는 법을 함께 배우고 나누는 곳</h1>
<p class="desc">3dflowhub는 3ds Max·Blender·Maya·Houdini·언리얼의 기본 기능을 영상과 따라 하기로 익히고, 3D·게임 엔진·VFX 소식을 매일 한국어로 정리하는 곳입니다. 블렌더·언리얼 MCP처럼 <a href="../ai-setup/">AI로 3D 작업 환경을 만드는 방법</a>과 <a href="../ai-made/">AI로 만든 3D 웹·툴</a>도 매일 모읍니다.</p>
<h2 class="sec">만드는 사람</h2>
<div class="about-me">
<p>2003년 학원에서 3ds Max를 처음 배웠습니다. 2004년부터 지금까지 방산 분야에서 3D 실무를 하고 있고, 그동안 20~30개가 넘는 프로젝트에 참여했습니다.
주로 3ds Max를 쓰고, 프로젝트마다 필요한 툴을 그때그때 익혀 왔습니다.</p>
<p>같은 2004년, 공부한 것을 정리해 두려고 네이버 카페 <a href="https://cafe.naver.com/3dmaxs" target="_blank" rel="noopener">3ds Max 클럽(3dmaxs)</a>을 열었습니다.
3dflowhub도 같은 이유로 만들었습니다. 공부하고, 정보를 나누기 위해서입니다.</p>
<p class="about-sign">— 3dflowhub 운영자 · 3D 실무 20년차</p>
</div>
<h2 class="sec">왜 만들었나요</h2>
<p>좋은 3D 자료는 대부분 영어로, 여러 사이트·커뮤니티·논문에 흩어져 있습니다. 업데이트 하나, 튜토리얼 하나를 찾느라 시간을 쓰기보다
<b>매일 한곳에서 흐름을 따라가고</b>, 관심 도구를 깊게 공부하고, 다른 분야까지 시야를 넓힐 수 있도록 이곳을 만들었습니다.</p>
<h2 class="sec">이렇게 활용해 보세요</h2>
<div class="steps">
<div class="step"><span class="pill">공부</span><b>도구별 게시판</b><span>Blender, 3ds Max, 언리얼처럼 쓰는 도구를 골라 <em>튜토리얼·팁</em>만 모아 보세요.</span></div>
<div class="step"><span class="pill">흐름</span><b>주간 요약</b><span>한 주의 핵심만 추려 둔 <a href="../weekly/">주간 요약</a>으로 업계 변화를 놓치지 마세요.</span></div>
<div class="step"><span class="pill">확장</span><b>다른 분야 탐색</b><span>모델러라면 AI 3D를, 게임 개발자라면 VFX를 — 옆 분야에서 새로운 아이디어를 얻으세요.</span></div>
<div class="step"><span class="pill">AI 3D</span><b>AI로 3D 작업하기</b><span><a href="../ai-setup/">MCP·스킬·로컬 AI 3D 설치법</a>과 <a href="../ai-made/">AI로 만든 3D 작품</a>을 난이도·라이선스와 함께 모았습니다.</span></div>
<div class="step"><span class="pill">깊이</span><b>원문으로 이어가기</b><span>모든 글에 원문 링크가 있습니다. 요약으로 감을 잡고 원문에서 깊게 파고드세요.</span></div>
</div>
<h2 class="sec">다루는 분야</h2><div class="steps">{domains}</div>
<h2 class="sec">어떻게 만들어지나요 (AI 와 사람의 역할)</h2>
<p>공식 블로그·전문 매체·커뮤니티·논문(arXiv)에서 새 소식을 수집하고, <b>AI 가 핵심을 한국어로 요약·해설</b>해
<b>분야 › 도구 › 콘텐츠 유형</b>으로 분류합니다. 기초 가이드는 공식 문서와 튜토리얼 영상을 바탕으로 AI 가 정리합니다.
<b>사람(운영자)</b>은 주제와 맞지 않거나 틀린 글을 숨기고, 기초 가이드를 검토해 <b>✔ 에디터 검토 완료</b>를 표시하며,
직접 해 본 경험은 <b>✍️ 운영자 실무 팁</b>으로 덧붙입니다. 모든 페이지 상단에 어떻게 만들어졌는지 표시합니다.</p>
{verify}
<h2 class="sec">편집 원칙</h2>
<ul>
<li><b>사실과 출처</b> — 원문에 없는 내용을 지어내지 않고, 모든 글에 원문 링크를 답니다. 정확한 내용과 저작권은 원문이 기준입니다.</li>
<li><b>정식 표기</b> — 소프트웨어·메뉴·기능 이름은 공식 영문 표기를 씁니다 (MAXScript, Geometry Nodes 등).</li>
<li><b>오류 정정</b> — 틀린 내용은 각 페이지의 <b>오류 제보</b>로 알려 주시면 확인 후 고치거나 내립니다.</li>
<li><b>저작권</b> — 원문 전체를 옮기지 않고 요약·해설만 하며, 이미지·영상은 원본 링크·임베드로만 씁니다. 게시 중단 요청은 즉시 처리합니다.</li>
<li><b>광고·후원</b> — 현재 유료 게재·후원 콘텐츠는 없습니다. 생기면 해당 글에 분명히 표시합니다.</li>
</ul>
<div class="steps"><div class="step"><b>{len(posts)}</b><span>지금까지 정리된 글</span></div>
<div class="step"><b>{len(by_cat)}</b><span>도구·주제 게시판</span></div>
<div class="step"><b>매일</b><span>자동으로 새 소식 업데이트</span></div></div>
<h2 class="sec">함께해요</h2>
<p>소개하고 싶은 자료, 잘못된 요약, 원문 저작권 관련 요청은 언제든 {mail_link('[3dflowhub] 자료 제보·의견')} 으로 보내 주세요.
<a href="../feed.xml">RSS</a>로 구독하면 새 글을 바로 받아볼 수 있습니다.</p></div>"""
    (d / "index.html").write_text(page(f"소개 - {SITE_TITLE}", body, "../", desc="3dflowhub 소개 — AI로 3D 작업하는 법을 한국어로 정리하는 곳. 3D 생성 AI·MCP 소식, AI 3D 작업 환경 만들기, AI로 만든 3D 웹·툴, 툴별 기초 가이드"),
                                  encoding="utf-8")


def load_roundups(posts: list[dict]) -> list[dict]:
    """content/roundups/*.json (evolve 가 주 1회 생성) → 사이트에 있는 도구만, 최신순."""
    have = {(p["domain"], p.get("category") or "기타") for p in posts}
    out = [r for f in core.ROUNDUP_DIR.glob("*.json") if (r := core._load_json(f, None))
           and isinstance(r, dict) and r.get("intro") and (r.get("domain"), r.get("tool")) in have]
    return sorted(out, key=lambda r: r.get("at", ""), reverse=True)


def guide_url(domain: str, tool: str) -> str:
    return "guide/" + cat_url(domain, tool)[2:]  # c/<분야>/<도구>/ → guide/<분야>/<도구>/


def build_guides(posts: list[dict], roundups: list[dict]) -> None:
    """도구별 정리: 이번 달 흐름 · 핵심 포인트 · 먼저 볼 글 · 유형별 전체 목록 (개별 요약을 묶은 2차 콘텐츠)."""
    root_dir = OUT / "guide"
    root_dir.mkdir(exist_ok=True)
    by_id = {p["id"]: p for p in posts}
    for r in roundups:
        d, t = r["domain"], r["tool"]
        folder = OUT / unquote(guide_url(d, t)).rstrip("/")  # 한글 도구명: 링크는 %인코딩, 폴더는 원래 글자
        folder.mkdir(parents=True, exist_ok=True)
        root = "../../../"
        ps = [by_id[i] for i in r.get("post_ids", []) if i in by_id]
        picks = [by_id[i] for i in r.get("picks", []) if i in by_id]
        why = r.get("why", {})
        pick_html = "".join(
            f'<a href="{root}p/{q["id"]}.html"><span><span class="t">{e(q["title_ko"])}</span><br>'
            f'<span class="k">{e(why.get(q["id"], q.get("topic") or ""))}</span></span></a>' for q in picks)
        groups = []
        for topic in TOPIC_SLUG:
            tp = [q for q in ps if q.get("topic") == topic]
            if tp:
                groups.append(f'<h2 class="sec">{e(topic)} <small class="n">{len(tp)}</small></h2>'
                              f'<div class="cards">{"".join(card(q, root) for q in tp[:6])}</div>')
        rest = [q for q in ps if q.get("topic") not in TOPIC_SLUG]
        if rest:
            groups.append(f'<h2 class="sec">기타</h2><div class="cards">{"".join(card(q, root) for q in rest[:6])}</div>')
        body = (f'<div class="doc"><p class="crumb"><a href="{root}guide/">도구별 정리</a> › '
                f'<a href="{root}{cat_url(d)}">{e(d)}</a> › <a href="{root}{cat_url(d, t)}">{e(t)} 게시판</a></p>'
                f'<span class="pill">{e(r.get("at", "")[:10])} 업데이트</span><h1>{e(r["title"])}</h1>'
                f'<p class="lead">{e(r["intro"])}</p>'
                + (f'<h2>핵심 포인트</h2><ul>{"".join(f"<li>{e(x)}</li>" for x in r.get("points", []))}</ul>'
                   if r.get("points") else "")
                + '</div>'
                + (f'<h2 class="sec">먼저 읽어 볼 글</h2><div class="rank">{pick_html}</div>' if pick_html else "")
                + "".join(groups)
                + f'<p class="crumb"><a href="{root}{cat_url(d, t)}">{e(t)} 게시판 전체 보기 →</a></p>')
        (folder / "index.html").write_text(
            page(f"{r['title']} - {SITE_TITLE}", body, root, domain_on=d, desc=r["intro"],
                 canonical=f"{BASE_URL}/{guide_url(d, t)}"), encoding="utf-8")
    items = "".join(
        f'<a href="{guide_url(r["domain"], r["tool"])[6:]}"><span><span class="t">{e(r["title"])}</span><br>'
        f'<span class="k">{e(r["domain"])} › {e(r["tool"])} · {e(r.get("at", "")[:10])}</span></span></a>'
        for r in roundups)
    body = ('<div class="doc"><h1>도구별 정리</h1><p class="desc">도구마다 최근 한 달 소식을 묶어 흐름과 핵심, '
            '먼저 읽을 글을 정리합니다. 매주 자동으로 갱신됩니다.</p></div>'
            + f'<div class="rank">{items or "<p>준비 중입니다 — 글이 충분히 쌓인 도구부터 차례로 정리됩니다.</p>"}</div>')
    (root_dir / "index.html").write_text(page(f"도구별 정리 - {SITE_TITLE}", body, "../"), encoding="utf-8")


COPY_JS = """<script>document.querySelectorAll('.copy').forEach(b=>b.addEventListener('click',()=>{
navigator.clipboard.writeText(document.getElementById(b.dataset.for).textContent).then(()=>{b.textContent='복사됨 ✓';
setTimeout(()=>b.textContent='코드 복사',1500)})}))</script>"""
EXT = {"python": "py", "maxscript": "ms"}


def build_recipes(recipes_: list[dict], posts: list[dict]) -> None:
    """실무 파이프라인: AI 3D 소식을 작업 툴(Blender 애드온·MAXScript·Maya)에 붙여 쓰는 방법 + 스크립트."""
    import recipes as _recipes
    root_dir = OUT / "recipes"
    root_dir.mkdir(exist_ok=True)
    by_id = {p["id"]: p for p in posts}
    for r in recipes_:
        folder = root_dir / r["id"]
        folder.mkdir(exist_ok=True)
        root = "../../"
        fname = f"3dflowhub_{r['id']}.{EXT.get(r['lang'], 'txt')}"
        (folder / fname).write_text(r["script"], encoding="utf-8")  # 바로 받을 수 있는 스크립트 파일
        ex = _recipes.EXAMPLE_DIR / r["example"] if r.get("example") else None
        if ex and ex.exists():
            import shutil as _sh
            _sh.copyfile(ex, folder / r["example"])  # Blender 에서 실제 실행한 결과 장면
        flow = '<span class="mp-arr" aria-hidden="true">›</span>'.join(
            f'<span class="mp-chip{" last" if i == len(r["pipeline"]) - 1 else ""}">{e(s["tool"])}</span>'
            for i, s in enumerate(r["pipeline"]))
        stages = "".join(f'<li><b>{e(s["tool"])}</b> — {e(s["action"])}</li>' for s in r["pipeline"])
        srcs = [by_id[i] for i in r.get("sources", []) if i in by_id]
        lang = "Python" if r["lang"] == "python" else "MAXScript"
        body = (
            f'<article class="doc guide"><p class="crumb"><a href="{root}recipes/">실무 파이프라인</a> › '
            f'{e(r["category"])} › {e(r["host"])}</p><h1>{e(r["title"])}</h1>'
            f'<p class="aiby">🤖 AI 3D 게시판 소식을 바탕으로 AI 가 설계 · {e(r.get("checked", ""))} · '
            + report_button("[3dflowhub] 파이프라인 오류 제보: " + r["title"][:40], "오류 제보") + '</p>'
            + next((core.image_figure((q.get("media") or {})["image"], q["url"], q["title_ko"]) for q in srcs
                    if (q.get("media") or {}).get("image")), "")
            + f'<p class="lead">{e(r["problem"])}</p>'
            + videos_html(r.get("videos"))
            + f'<figure class="menupath" aria-label="파이프라인"><figcaption>파이프라인</figcaption><div>{flow}</div></figure>'
            + f'<ol class="steps">{stages}</ol>'
            + f'<h2>스크립트 ({e(r["host"])} · {lang})</h2>'
            + f'<div class="codebar"><button class="copy" type="button" data-for="code">코드 복사</button>'
              f'<a href="{e(fname)}" download>스크립트 파일 받기</a>'
            + (f'<a href="{e(r["example"])}" download>실행 결과 장면(.blend) 받기</a>' if ex and ex.exists() else "")
            + '</div>'
            + f'<pre class="code"><code id="code">{e(r["script"])}</code></pre>'
            + (f'<h2>설치</h2><ol>{"".join(f"<li>{e(x)}</li>" for x in r["install"])}</ol>' if r.get("install") else "")
            + (f'<h2>사용법</h2><ol>{"".join(f"<li>{e(x)}</li>" for x in r["usage"])}</ol>' if r.get("usage") else "")
            + (f'<h2>한계와 주의</h2><ul class="warn">{"".join(f"<li>{e(x)}</li>" for x in r["limits"])}</ul>'
               if r.get("limits") else "")
            + '<p class="crumb">⚠️ 반드시 장면 사본에서 먼저 실행해 보세요.</p></article>'
            + (f'<h2 class="sec">근거가 된 소식</h2><div class="cards">{"".join(card(q, root) for q in srcs)}</div>'
               if srcs else "")
            + COPY_JS)
        (folder / "index.html").write_text(
            page(f"{r['title']} - {SITE_TITLE}", body, root, domain_on=r.get("domain", ""), desc=r["problem"],
                 canonical=f"{BASE_URL}/recipes/{r['id']}/", extra_head='<meta name="robots" content="noindex,follow">'), encoding="utf-8")  # 생성 중단·메뉴 제외 → 검색 노출 제외
    items = "".join(f'<a href="{e(r["id"])}/"><span><span class="t">{e(r["title"])}</span><br>'
                    f'<span class="k">{e(r["category"])} → {e(r["host"])} · {e(r.get("at", "")[:10])}</span></span></a>'
                    for r in recipes_)
    body = ('<div class="doc"><h1>실무 파이프라인</h1><p class="desc">AI 3D 소식을 실제 작업에 붙여 쓰는 방법을 정리하고, '
            'Blender 애드온·MAXScript·Maya 스크립트로 바로 쓸 수 있게 제공합니다. 스크립트는 문법 검사만 거쳤으니 '
            '장면 사본에서 먼저 실행해 보세요.</p></div>'
            + f'<div class="rank">{items or "<p>준비 중입니다 — AI 3D 소식이 쌓인 분야부터 차례로 만들어집니다.</p>"}</div>')
    (root_dir / "index.html").write_text(page(f"실무 파이프라인 - {SITE_TITLE}", body, "../", extra_head='<meta name="robots" content="noindex,follow">'), encoding="utf-8")


def showcase_indexable() -> bool:
    import showcase
    return len(showcase.published()) + len(showcase.auto_items()) >= showcase.INDEX_MIN


def build_showcase() -> None:
    """이번 주 작품: 작가 허락을 받은 작품(showcase.published) + 작가가 임베드를 허용한 작품 자동 소개(auto_items).
    3D·영상은 누를 때만 불러옴(속도). 작품이 INDEX_MIN 개 미만이면 검색 제외 (빈 페이지가 심사에 불리)."""
    import showcase
    items = showcase.published()
    auto = showcase.auto_items()
    folder = OUT / "showcase"
    folder.mkdir(exist_ok=True)
    cards = "".join(
        f'<a class="scard" href="{e(i["url"])}" target="_blank" rel="noopener">'
        + (f'<img src="{e(i["image"])}" alt="{e(i["title"])}" loading="lazy">' if i.get("image") else "")
        + f'<span class="t">{e(i["title"])}</span><span class="k">{e(i["artist"])}'
        + (f' · {e(i["note"])}' if i.get("note") else "") + "</span></a>" for i in items)

    def auto_card(i: dict) -> str:
        src = "Sketchfab 3D" if i["kind"] == "sketchfab" else "YouTube"
        play = "▶ 3D로 돌려 보기" if i["kind"] == "sketchfab" else "▶ 영상 재생"
        artist = (f'<a href="{e(i["artist_url"])}" target="_blank" rel="noopener">{e(i["artist"])}</a>'
                  if i.get("artist_url") else e(i["artist"]))
        return (f'<figure class="acard"><button class="aplay" type="button" data-embed="{e(i["embed"])}" '
                f'aria-label="{e(i["title"])} {play}">'
                + (f'<img src="{e(i["thumb"])}" alt="" loading="lazy">' if i.get("thumb") else "")
                + f'<span class="pl">{play}</span></button><figcaption><b>{e(i["title"])}</b>'
                f'<span class="k">{artist} · {src} · <a href="{e(i["url"])}" target="_blank" rel="noopener">원본 보기</a></span>'
                f'<span class="n">👀 볼 포인트: {e(i["note"])}</span></figcaption></figure>')

    import guides as _gd
    howto = {g["doc"]: g for g in visible_guides() if str(g.get("doc", "")).startswith("http")}  # 이 작품의 한국어 사용법 가이드

    def web_card(i: dict) -> str:
        g = howto.get(i["url"])
        how = f'<a class="rm-cta" href="../{learn_url(g)}">📘 한국어 사용법 보기</a>' if g else ""
        return (f'<figure class="acard"><a class="aplay" href="{e(i["url"])}" target="_blank" rel="noopener" aria-label="{e(i["title"])} 데모 열기">'
                + (f'<img src="{e(i["thumb"])}" alt="" loading="lazy">' if i.get("thumb") and "opengraph.githubassets" not in i["thumb"]
                   else f'<span class="wph" aria-hidden="true">{e(i["title"])}</span>')  # 작품 그림이 없으면 이름만 크게 (저장소 소개 그림은 작품과 안 맞음)
                + f'<span class="pl">▶ 데모 열기</span></a><figcaption><b>{e(i["title"])}</b>'
                f'<span class="k"><a href="{e(i["artist_url"])}" target="_blank" rel="noopener">{e(i["artist"])}</a> · ★ {i.get("stars", 0)} · '
                f'<a href="{e(i["repo"])}" target="_blank" rel="noopener">코드 보기</a></span>'
                f'<span class="n">{"🤖 AI로 제작 · " if i.get("ai_made") else ""}👀 볼 포인트: {e(i["note"])}</span>'
                + (f'<span class="as-warn">⚠️ {e(i["risk"])}</span>' if i.get("risk") else "") + f'{how}</figcaption></figure>')

    wcards = "".join(web_card(i) for i in auto if i["kind"] == "web")
    auto = [i for i in auto if i["kind"] != "web"]
    acards = "".join(auto_card(i) for i in auto)
    js = ('<script>document.querySelectorAll(".aplay").forEach(function(b){b.addEventListener("click",function(){'
          'var f=document.createElement("iframe");f.src=b.dataset.embed+(b.dataset.embed.indexOf("?")>-1?"&":"?")+"autostart=1&autoplay=1";'
          'f.allow="autoplay; fullscreen; xr-spatial-tracking";f.allowFullscreen=true;f.title=b.getAttribute("aria-label");'
          'f.className="aframe";b.replaceWith(f);});});</script>')
    body = ('<div class="doc"><h1>이번 주 작품</h1><p class="desc">눈여겨볼 3D 작업을 <b>작가 이름·원본 링크와 함께</b> 소개하고, '
            '무엇을 보면 배울 게 있는지 짧게 짚어 드립니다. 3D 모델과 영상은 작가가 다른 사이트에 넣기를 허용한 것만, '
            'Sketchfab·YouTube 의 공식 넣기 기능으로 보여 줍니다(이 사이트에 저장하지 않음). 소개를 원하시거나 내리기를 원하시면 '
            + mail_link("[3dflowhub] 이번 주 작품 문의", "알려 주세요") + '.</p></div>'
            + (f'<h2 class="sec">작가 허락을 받은 작품</h2><div class="sgrid">{cards}</div>' if cards else "")
            + (f'<h2 class="sec">3D·영상으로 보는 이번 주 작품</h2><div class="agrid">{acards}</div>{js}' if acards else "")
            + ("" if cards or acards else '<p>첫 소개 작품을 준비하고 있습니다.</p>')
            + newsletter_box("../"))
    if wcards:  # AI로 만든 3D 웹·툴 — 따로 페이지 (메뉴 'AI 3D' 묶음, 2026-12-08)
        (OUT / "ai-made").mkdir(exist_ok=True)
        (OUT / "ai-made" / "index.html").write_text(page(
            f"AI로 만든 3D 웹·툴 — 개인 개발자 작업 모음 - {SITE_TITLE}",
            '<div class="doc"><h1>AI로 만든 3D 웹·툴</h1><p class="desc">AI와 함께 혼자 만든 3D 웹사이트·게임·애드온 중 '
            '직접 열어 볼 수 있는 것만 매일 골라 소개합니다. 🤖 표시는 만든 사람이 AI로 제작했다고 밝힌 작업입니다. '
            '링크는 매일 확인해 열리지 않는 것은 내립니다. 소개를 원하시거나 내리기를 원하시면 '
            + mail_link("[3dflowhub] AI로 만든 3D 웹·툴 문의", "알려 주세요") + '.</p></div>'
            f'<div class="agrid">{wcards}</div>' + newsletter_box("../"), "../",
            desc="AI로 만든 3D 웹사이트·게임·블렌더 애드온을 매일 골라 데모·코드 링크와 함께 소개합니다.",
            canonical=f"{BASE_URL}/ai-made/"), encoding="utf-8")
    head = "" if showcase_indexable() else '<meta name="robots" content="noindex,follow">'
    (folder / "index.html").write_text(page(f"이번 주 작품 - {SITE_TITLE}", body, "../", desc="작가 이름·원본 링크와 함께 소개하는 이번 주 3D 작품과 볼 포인트",
                                            canonical=f"{BASE_URL}/showcase/", extra_head=head), encoding="utf-8")


def build_resources() -> None:
    """추천 자료: 운영자가 실무에서 참고해 온 외부 자료 링크 모음 (내용 복사 없이 제목·출처·링크만)."""
    d = core._load_json(core.ROOT / "content" / "resources.json", {})
    import linkcheck
    items = linkcheck.keep(d.get("items") or [])
    if not items:
        return
    folder = OUT / "resources"
    folder.mkdir(exist_ok=True)
    groups: dict[str, list] = {}
    for it in items:
        groups.setdefault(it["category"], []).append(it)
    body = ('<div class="doc"><h1>추천 자료</h1><p class="desc">운영자가 실무에서 참고해 온 튜토리얼·도구·문서 모음입니다. '
            '각 자료의 저작권은 원작자에게 있으며, 여기서는 제목과 출처, 링크만 소개합니다.</p>'
            + "".join(f'<h2>{e(c)}</h2><ul class="refs">' + "".join(
                f'<li><a href="{e(i["url"])}" target="_blank" rel="noopener">{e(i["title"])}</a>'
                f' <span class="k">{e(i["source"])}</span></li>' for i in its) + "</ul>" for c, its in groups.items())
            + '<p class="crumb">링크가 끊겼거나 원작자가 삭제를 원하면 ' + mail_link("[3dflowhub] 추천 자료 문의", "알려 주세요") + '.</p></div>')
    (folder / "index.html").write_text(page(f"추천 자료 - {SITE_TITLE}", body, "../", desc="3D·게임 엔진 실무 추천 자료 모음",
                                            canonical=f"{BASE_URL}/resources/"), encoding="utf-8")


YT_JS = """<script>document.querySelectorAll('.yt').forEach(b=>b.addEventListener('click',()=>{
const f=document.createElement('iframe');f.src='https://www.youtube-nocookie.com/embed/'+b.dataset.id+'?autoplay=1&rel=0';
f.allow='accelerometer;autoplay;clipboard-write;encrypted-media;gyroscope;picture-in-picture';f.allowFullscreen=true;
f.title=b.getAttribute('aria-label');
// 버튼 안에 플레이어를 넣으면 클릭이 버튼에 가로채이고 썸네일 덮개가 위를 막음 → 버튼을 일반 상자로 교체
const w=document.createElement('div');w.className='ytw';w.appendChild(f);b.replaceWith(w);f.focus();},{once:true}))</script>"""


def yt_facade(v: dict) -> str:
    """가벼운 유튜브 파사드: 썸네일만 먼저, 누르면 그때 플레이어 로드 (페이지 속도·쿠키 최소화)."""
    return (f'<button class="yt" data-id="{e(v["id"])}" aria-label="영상 재생: {e(v["title"])}" '
            f'style="background-image:url(https://i.ytimg.com/vi/{e(v["id"])}/hqdefault.jpg)">'
            f'<span class="play" aria-hidden="true"></span><span class="cap">▶ {e(v["title"])} · {e(v["author"])}</span></button>')


def videos_html(vs: list[dict] | None) -> str:
    vs = [v for v in vs or [] if isinstance(v, dict) and v.get("id")]
    return f'<div class="vids{" two" if len(vs) > 1 else ""}">{"".join(yt_facade(v) for v in vs)}</div>' if vs else ""


def shots_html(shots: list[dict], root: str) -> str:
    """Blender 에서 옵션 값을 바꿔 실제로 렌더한 비교 그림 (값 3개 나란히)."""
    out = []
    for s in shots or []:
        figs = "".join(f'<figure><img src="{root}manual/{e(i["src"])}" alt="{e(s["option"])} {e(i["label"])}" loading="lazy" '
                       f'width="480" height="300"><figcaption>{e(i["label"])}</figcaption></figure>' for i in s["items"])
        out.append(f'<h3><code>{e(s["option"])}</code> 값에 따라</h3><div class="shots">{figs}</div>')
    return ("<h2>👀 한눈에 보기 — 값을 바꾸면 이렇게 달라집니다</h2>" + "".join(out)
            + '<p class="crumb">Blender 에서 같은 장면을 값만 바꿔 실제로 렌더한 그림입니다.</p>') if out else ""


def updates_html(x: dict) -> str:
    """새 소식·새 버전으로 보강한 기록 (최근 3개) — 언제·무엇이·왜 바뀌었는지 + 근거 링크."""
    ups = [u for u in x.get("updates") or [] if u.get("what") and not u.get("skipped")][-3:]
    if not ups:
        return ""
    li = "".join(f'<li><b>{e(kst_date(u["at"]))}</b> {e(u["what"])}' + "".join(
        f' · <a href="{e(sr["url"])}" target="_blank" rel="noopener">{e(sr["title"][:40])}</a>' for sr in u.get("sources", [])[:2]
        if str(sr.get("url", "")).startswith("http")) + "</li>" for u in reversed(ups))
    return f'<div class="updbox"><b>🆕 최근 보강</b><ul>{li}</ul></div>'


TOOL_COLORS = {"Blender": "#E87D0D", "3ds Max": "#1E9AA8", "Maya": "#2B8FB8", "Unreal Engine": "#3A3A44",
               "Unity": "#4C4C55", "Houdini": "#E2551F", "ZBrush": "#B8312F", "Substance 3D": "#C8452E",
               "NVIDIA Omniverse": "#5E9B12", "DaVinci Resolve": "#3D6FB5", "V-Ray": "#2F6DB0", "Pixyz Studio": "#7A4FB5",
               "가우시안 스플래팅": "#0F8A7E", "Photoshop": "#1F6FD1", "AI 3D": "#C2410C", "Cinema 4D": "#2457A6", "3D 자동화 공정": "#0E7490"}


def tool_attr(tool: str) -> str:
    """본문 <article> 에 붙일 도구 색 — 도구마다 머리 띠·강조색이 달라 같은 틀이라도 다르게 보임 (2026-12-06 정형화 개선)."""
    return f' data-tool="{e(tool)}" style="--tool:{TOOL_COLORS.get(tool, "#5E5E66")}"'


def tool_hub(tool: str, root: str) -> str:
    """도구별 홈 (기초 가이드 도구 목록 첫 쪽 위): 따라 만들기 · 오류 해결 · 최신 소식 · 카페를 한곳에 — 한 도구만 쓰는 사람이
    여기저기 찾지 않게 (2026-12-06 방향 제시 2번). 도구 색 띠."""
    cols = []
    try:
        import roadmaps
        if any(x.get("tool") == tool for x in roadmaps.load_all()):
            rid = next(x["id"] for x in roadmaps.load_all() if x.get("tool") == tool)
            cols.append(f'<div><h3>처음이라면</h3><p><a class="rm-cta" href="{root}learn/roadmap/{e(rid)}/">{e(tool)} 독학 로드맵 — 4주 순서 →</a></p></div>')
    except Exception:  # noqa: BLE001
        pass
    try:
        import projects
        pj = [x for x in projects.load_all() if x.get("tool") == tool][:3]
        if pj:
            cols.append("<div><h3>따라 만들기</h3><ul>" + "".join(f'<li><a href="{root}projects/{e(x["id"])}/">{e(x["title"])}</a></li>' for x in pj) + "</ul></div>")
    except Exception:  # noqa: BLE001
        pass
    try:
        import refs
        fx = sorted([x for x in refs.load("fix") if x.get("tool") == tool and not refs.fix_hidden(x, _searched())], key=lambda x: x.get("at", ""), reverse=True)[:4]
        if fx:
            cols.append("<div><h3>오류 해결</h3><ul>" + "".join(f'<li><a href="{root}fix/{e(x["id"])}/">{e(x["title"])}</a></li>' for x in fx)
                        + f'</ul><a class="th-more" href="{root}fix/">전체 →</a></div>')
    except Exception:  # noqa: BLE001
        pass
    news = [p for p in (_HUB_POSTS or []) if (p.get("category") or "") == tool or tool.lower() in (p.get("title_ko") or "").lower()][:4]
    if news:
        cols.append("<div><h3>최신 소식</h3><ul>" + "".join(f'<li><a href="{root}p/{e(p["id"])}.html">{e(p["title_ko"])}</a></li>' for p in news) + "</ul></div>")
    cols.append(f'<div><h3>질문하기</h3><p>막히면 <a href="{CAFE_URL}" target="_blank" rel="noopener">3ds Max 클럽(네이버 카페)</a>에 물어보세요.</p></div>')
    return f'<section class="tool-hub" style="--tool:{TOOL_COLORS.get(tool, "#5E5E66")}" aria-label="{e(tool)} 한곳에">' + "".join(cols) + "</section>"


_HUB_POSTS: list = []  # build() 가 최신 소식을 넣어 둠 (도구별 홈용)


AI_GEN_RE = re.compile(r"3d 생성|image.?to.?3d|text.?to.?3d|이미지.{0,6}3d|텍스트.{0,6}3d|mesh|메시|메쉬|splat|스플래팅|trellis|hunyuan3d|tripo|meshy|rodin|glb", re.I)
_BRIDGE: list | None = None


def ai_bridge_guides() -> list:
    """'AI 결과물 다듬기' 묶음 가이드 (guides.AI_BRIDGE) — Blender 먼저."""
    global _BRIDGE
    if _BRIDGE is None:
        import guides
        _BRIDGE = sorted((g for g in visible_guides() if g.get("group") == guides.AI_BRIDGE), key=lambda g: (g.get("tool") != "Blender", next((i for i, k in enumerate(("import", "cleanup", "decimate", "bake")) if k in g["id"]), 9)))  # 작업 순서: 가져오기→정리→줄이기→굽기
    return _BRIDGE


# Photoshop 3D 기능은 2023(v24.x)부터 제거 — 해당 가이드 위에 안내 (2026-12-11 점검: 103개 중 90개)
PS3D_RE = re.compile(r"3D 패널|3D 레이어|Window → 3D|3D 메쉬|3D 메시|3D 모델|3D 재질")
PS3D_NOTE = ('<aside class="callout"><b>⚠️ 버전 안내</b><p>Photoshop의 3D 기능은 Photoshop 2023(v24)부터 제거되었습니다. '
             '이 내용은 그 이전 버전 기준이에요. 최신 버전에서 3D 텍스처 작업은 Substance 3D Painter나 Blender를 쓰세요.</p></aside>')


def learn_url(g: dict) -> str:
    return f"learn/{g['id']}/"


TOOL_KO = {"3ds Max": "맥스", "DaVinci Resolve": "다빈치 리졸브", "Substance 3D": "섭스턴스", "Unreal Engine": "언리얼",
           "Pixyz Studio": "픽시즈", "Houdini": "후디니", "ZBrush": "지브러시", "Maya": "마야", "Unity": "유니티",
           "Photoshop": "포토샵", "V-Ray": "브이레이", "NVIDIA Omniverse": "옴니버스"}  # 사람들이 한글로 치는 이름


def tool_ko(tool: str) -> str:
    """도구 한글 이름 (용어집 → 아래 표) — 없으면 빈 문자열."""
    if tool in TOOL_KO:
        return TOOL_KO[tool]
    for canon, (_rx, ko) in core.GLOSSARY.items():
        if canon.lower() == tool.lower() and ko and ko.lower() != tool.lower():
            return ko
    return ""


def learn_tool_url(tool: str, group: str | None = None) -> str:
    """기초 가이드 도구별 목록 (/learn/t/blender/), 분류별 (/learn/t/blender/g/모디파이어/)."""
    return f"learn/t/{slug(tool)}/" + (f"g/{slug(group)}/" if group else "")


def guide_h1(g: dict) -> str:
    """가이드 h1 에 도구 이름 (다른 도구의 같은 기능 가이드와 h1 이 겹치지 않게, '블렌더 불리언' 같은 검색에도 맞게)."""
    t, tool = g["title"], g.get("tool", "")
    return t if not tool or t.lower().startswith(tool.lower()) else f"{tool} {t}"


def guide_card(g: dict, root: str) -> str:
    v = (g.get("videos") or [None])[0]
    th = (f'<div class="th v" style="background-image:url(https://i.ytimg.com/vi/{e(v["id"])}/mqdefault.jpg)"></div>' if v
          else f'<div class="th" aria-hidden="true"></div>')
    # 컴팩트 뷰 가이드 카드 상단 고정 뱃지 (핵심 파라미터 또는 Hotkey 요약 정보 표시)
    badge_info = ""
    params = g.get("params") or []
    if params:
        p0 = params[0]
        badge_info = f'<span class="badge" title="핵심 파라미터">⚙️ {e(p0.get("name", ""))}</span>'
    elif g.get("mistakes"):
        badge_info = '<span class="badge" title="Hotkey / Tip">⚡ 실무 팁</span>'
    return (f'<a class="gcard" href="{root}{learn_url(g)}">{th}<div class="b"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:2px">'
            f'<span class="k">{e(g["tool"])} · {e(g["group"])}</span>{badge_info}</div>'
            f'<span class="t">{e(g["title"])}</span><span class="s">{e(g.get("summary", "")[:70])}</span></div></a>')


def related_posts_for_guide(g: dict, posts: list[dict], n: int = 3) -> list[dict]:
    """가이드와 같은 도구의 새 소식 — 기능 이름(예: Bend)이 제목에 있으면 먼저."""
    tool = g["tool"].lower()
    word = g["name"].split()[0].lower()
    same = [p for p in posts if tool in (p.get("category") or "").lower() or tool in p["title_ko"].lower()]
    same.sort(key=lambda p: p.get("collected_at") or "", reverse=True)  # 최신 순
    same.sort(key=lambda p: word not in (p["title_ko"] + " " + p.get("title", "")).lower())  # 기능 이름 일치 우선 (안정 정렬)
    return same[:n]


def guide_faq(g: dict) -> dict | None:
    """'자주 하는 실수 → 해결' 을 FAQPage 구조화 데이터로 (검색 결과에 질문·답 펼침)."""
    qa = [{"@type": "Question", "name": x["q"], "acceptedAnswer": {"@type": "Answer", "text": x["a"]}} for x in g.get("answers") or []]
    for m in g.get("mistakes") or []:
        if "→" in m:
            q, a = [x.strip() for x in m.split("→", 1)]
            qa.append({"@type": "Question", "name": f"{g['tool']} {g['name'].split(' modifier')[0]}: {q} 어떻게 하나요?",
                       "acceptedAnswer": {"@type": "Answer", "text": a}})
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": qa} if qa else None


def menu_diagram(path: list[str]) -> str:
    """메뉴 경로 도식: 클릭 순서대로 UI 이름을 버튼 모양으로 이어 보여줌 (이미지 파일 없이 HTML·CSS)."""
    if len(path) < 2:
        return ""
    chips = '<span class="mp-arr" aria-hidden="true">›</span>'.join(
        f'<span class="mp-chip{" last" if i == len(path) - 1 else ""}">{e(x)}</span>' for i, x in enumerate(path))
    return f'<figure class="menupath" aria-label="메뉴 경로: {e(" > ".join(path))}"><figcaption>메뉴 경로</figcaption><div>{chips}</div></figure>'


def doc_figures(images: list[dict]) -> str:
    """공식 문서 그림 (출처·라이선스 표기). 원본은 공식 문서 서버에서 불러옴."""
    if not images:
        return ""
    import guides
    figs = []
    for im in images:
        if not im.get("source"):  # 직접 캡처·렌더한 그림 (static/manual)
            figs.append(f'<figure class="docfig"><img src="{e(im["src"])}" alt="{e(im["alt"])}" loading="lazy">'
                        f'<figcaption>{e(im["caption"])} · 직접 제작</figcaption></figure>')
            continue
        host = urlparse(im["source"]).netloc
        name, lic, lic_url = guides.DOC_IMAGE_LICENSE.get(host, (host, "", ""))
        cap = im.get("caption") or im.get("alt") or ""
        figs.append(f'<figure class="docfig"><img src="{e(im["src"])}" alt="{e(im.get("alt") or cap)}" loading="lazy">'
                    f'<figcaption>{e(cap)}{" · " if cap else ""}출처: <a href="{e(im["source"])}" target="_blank" rel="noopener">{e(name)}</a>'
                    + (f' (<a href="{e(lic_url)}" target="_blank" rel="noopener license">{e(lic)}</a>)' if lic else "")
                    + "</figcaption></figure>")
    return f'<h2>화면으로 보기</h2><div class="docfigs">{"".join(figs)}</div>'


def gaussian_splatting_home_module(guides_: list[dict], root: str) -> str:
    """홈 화면 상단에 노출할 'Gaussian Splatting 핵심 기초 가이드 3선' 카드 모듈."""
    gs_guides = [g for g in guides_ if "가우시안 스플래팅" in g.get("tool", "") or "가우시안" in g.get("title", "") or "Splatting" in g.get("title", "")]
    if not gs_guides:
        gs_guides = guides_[:3]
    else:
        gs_guides = gs_guides[:3]
    
    cards_html = "".join(guide_card(g, root) for g in gs_guides)
    if not cards_html:
        return ""
    
    return (
        f'<section class="gaussian-splatting-hero-module" style="margin: 32px 0 24px; padding: 24px; border-radius: var(--r-lg); background: var(--surface); box-shadow: var(--clay);">'
        f'<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">'
        f'<h2 style="margin: 0; font-size: 22px; display: flex; align-items: center; gap: 8px;">✨ Gaussian Splatting 핵심 기초 가이드 3선</h2>'
        f'<a href="{root}learn/t/gaussian-splatting/" style="font-size: 14px; font-weight: 600; color: var(--accent);">전체보기 →</a>'
        f'</div>'
        f'<p style="color: var(--muted); margin: 0 0 16px; font-size: 15px;">실무에서 가장 많이 쓰이는 3D 뷰포트·렌더링·변환 기술인 가우시안 스플래팅 필수 가이드를 확인하세요.</p>'
        f'<div class="gcards">{cards_html}</div>'
        f'</section>'
    )


INDEX_GUIDE_TOOLS = ("AI 3D", "3D 자동화 공정")


def guide_indexed(g: dict) -> bool:
    """검색에 내보낼 기초 가이드 (2026-12-13 Search Console: 크롤링된 '기능 하나 설명' 가이드 절반이 색인 거절).
    다른 곳에 흔한 기능 설명은 사이트에는 두되 noindex — 고유 주제(AI 3D·자동화 공정)와 사람이·원문으로 확인한 것만 색인."""
    return (g.get("tool") in INDEX_GUIDE_TOOLS or bool(g.get("checked_at") or g.get("reviewed") or g.get("by_operator"))
            or f"{BASE_URL}/{learn_url(g)}" in _searched())  # 검색이 이미 찾는 가이드는 빼지 않음 (12/20: 노출 가이드 34개 중 15개가 제외돼 있었음)


_SEARCHED: set[str] | None = None


def _searched() -> set[str]:
    global _SEARCHED
    if _SEARCHED is None:
        _SEARCHED = searched_urls()
    return _SEARCHED


def searched_urls() -> set[str]:
    """Search Console 에서 실제로 노출된 페이지 주소 — 검증 전이라도 검색이 찾는 페이지는 색인에서 빼지 않음."""
    rows = core._load_json(core.ROOT / "memory" / "search_console.json", {}).get("pages", [])
    return {r["key"] for r in rows if r.get("impressions", 0) > 0}


def fix_indexed(x: dict, searched: set[str]) -> bool:
    """오류 해결: 실행 확인·점검했거나 검색 노출이 있는 것만 색인 (2026-12-20 애드센스 재신청 전 — 검증 안 된 AI 글 481개 대량 색인은 저품질 신호)."""
    return bool(x.get("verified") or x.get("checked_at") or x.get("error_source")) or f"{BASE_URL}/fix/{x['id']}/" in searched


def build_learn(guides_: list[dict], posts: list[dict] | None = None) -> None:
    """기초 가이드: 도구별 기본 기능(모디파이어·메뉴·노드)을 영상 + 단계별 사용법으로."""
    root_dir = OUT / "learn"
    root_dir.mkdir(exist_ok=True)
    import manual as _manual
    manuals = {x["id"]: x for x in _manual.load_all()}
    for g in guides_:
        folder = root_dir / g["id"]
        folder.mkdir(exist_ok=True)
        root = "../../"
        vids = g.get("videos") or []
        steps = "".join(f"<li>{e(x)}</li>" for x in g["steps"])
        params = "".join(f'<tr><td><code>{e(x["name"])}</code></td><td>{e(x["desc"])}</td></tr>' for x in g.get("params", []))
        exs = "".join(f'<div class="box"><h3>{e(x["title"])}</h3><ol>{"".join(f"<li>{e(t)}</li>" for t in x["steps"])}</ol></div>'
                      for x in g.get("examples", []))
        path = [o for o in guides_ if o["tool"] == g["tool"]]  # 도구별 학습 순서 (목록 순)
        i = path.index(g)
        prv, nxt = (path[i - 1] if i > 0 else None), (path[i + 1] if i + 1 < len(path) else None)
        same = sorted((o for o in path if o["id"] != g["id"]), key=lambda o: not guide_indexed(o))[:4]  # 검색 대상 가이드로 링크 힘을 모음
        news = related_posts_for_guide(g, posts or [])
        nav_path = (f'<nav class="lpath" aria-label="학습 경로"><span class="k">{e(g["tool"])} 학습 경로 {i + 1} / {len(path)}</span>'
                    + (f'<a class="prev" href="{root}{learn_url(prv)}">← {e(prv["title"].split(" — ")[0])}</a>' if prv else "<span></span>")
                    + (f'<a class="next" href="{root}{learn_url(nxt)}">{e(nxt["title"].split(" — ")[0])} →</a>' if nxt else "<span></span>")
                    + "</nav>")
        how_to = {"@context": "https://schema.org", "@type": "HowTo", "name": g["title"], "description": g.get("summary", ""),
                  "inLanguage": "ko", "step": [{"@type": "HowToStep", "position": i + 1, "text": t} for i, t in enumerate(g["steps"])]}
        if vids:
            how_to["video"] = {"@type": "VideoObject", "name": vids[0]["title"], "embedUrl": f"https://www.youtube.com/embed/{vids[0]['id']}",
                               "thumbnailUrl": f"https://i.ytimg.com/vi/{vids[0]['id']}/hqdefault.jpg",
                               "uploadDate": video_date(g.get("at", "")), "description": g.get("summary", "")}
        body = (
            f'<article class="doc guide kind-learn"{tool_attr(g["tool"])}><p class="crumb"><a href="{root}learn/">기초 가이드</a> › {e(g["tool"])} › {e(g["group"])}</p>'
            f'<h1>{e(guide_h1(g))}</h1>'
            + (PS3D_NOTE if g.get("tool") == "Photoshop" and PS3D_RE.search(json.dumps(g, ensure_ascii=False)) else "")
            + ('<aside class="callout"><b>⚠️ 메뉴 이름 확인</b><p>이 기능 이름은 최신 공식 메뉴 목록에서 확인되지 않았어요. 버전에 따라 이름이나 위치가 다를 수 있으니 '
               '공식 문서에서 먼저 확인하세요.</p></aside>' if g.get("menu_unverified") else "")
            + ('<p class="aiby">✍️ 운영자 실무 노트를 바탕으로 정리 · ' if g.get("by_operator")
               else '<p class="aiby">🤖 공식 문서·튜토리얼 영상을 바탕으로 AI 가 정리 · ')
            + ('<b class="ok">✔ 에디터 검토 완료</b>' if g.get("reviewed") else '에디터 검토 전')
            # 누가·어떻게·언제 (구글 '유용한 콘텐츠' 기준: 근거·작성일 공개)
            + (' · 근거: Blender 4.2에서 직접 실행해 확인' if g.get("checked_by") == "claude-blender" else ' · 근거: 공식 문서 본문' if g.get("grounded") else ' · 근거: 공식 문서 링크·영상')
            + (f' · 작성 {e(g["at"][:10])}' if g.get("at") else "")
            + ' · ' + report_button("[3dflowhub] 가이드 오류 제보: " + g["title"][:40], "오류 제보") + '</p>'
            + f'<p class="lead">{e(g.get("summary", ""))}</p>' + updates_html(g)
            + (f'<section class="qa"><h2>빠른 답</h2>{"".join(f"<h3>{e(x["q"])}</h3><p>{e(x["a"])}</p>" for x in g["answers"])}</section>' if g.get("answers") else "")
            + (f'<div class="optip"><b>✍️ 운영자 실무 팁</b><p>{e(g["tip"])}</p></div>' if g.get("tip") else "")
            + (f'<div class="vids{" two" if len(vids) > 1 else ""}">{"".join(yt_facade(v) for v in vids)}</div>' if vids else "")
            + (f'<h2>이럴 때 씁니다</h2><ul>{"".join(f"<li>{e(x)}</li>" for x in g.get("when", []))}</ul>' if g.get("when") else "")
            + f'<h2>따라 하기</h2>' + menu_diagram(g.get("menu_path") or []) + f'<ol class="steps">{steps}</ol>'
            + doc_figures(g.get("images") or [])
            + (f'<h2>주요 옵션</h2><table class="params"><thead><tr><th>옵션</th><th>효과</th></tr></thead><tbody>{params}</tbody></table>'
               if params else "")
            + (f'<h2>활용 예시</h2><div class="ex">{exs}</div>' if exs else "")
            + (f'<h2>자주 하는 실수</h2><ul class="warn">{"".join(f"<li>{e(x)}</li>" for x in g.get("mistakes", []))}</ul>'
               if g.get("mistakes") else "")
            + (f'<p class="crumb">함께 알아두면 좋은 기능: {e(", ".join(g["related"]))}</p>' if g.get("related") else "")
            + (manual_section(manuals[g["id"]], root) if g["id"] in manuals else "")
            + f'<p class="crumb">📖 <a href="{e(g["doc"])}" target="_blank" rel="noopener">{e(g["tool"])} 공식 문서'
            + ("에서 찾아보기" if "google.com/search" in str(g.get("doc")) else "에서 자세히 보기") + '</a>'
            + (" · 영상: " + ", ".join(f'<a href="https://www.youtube.com/watch?v={e(v["id"])}" target="_blank" rel="noopener">'
                                       f'{e(v["author"])}</a>' for v in vids) if vids else "")
            + "</p>" + feedback_html() + "</article>" + nav_path
            + (f'<h2 class="sec">{e(g["tool"])} 관련 새 소식</h2><div class="cards">{"".join(card(q, root) for q in news)}</div>'
               if news else "")
            + (f'<h2 class="sec">{e(g["tool"])} 기초 더 보기</h2><div class="gcards">{"".join(guide_card(o, root) for o in same)}</div>'
               if same else "")
            + YT_JS)
        faq = guide_faq(g)
        # TechArticle(작성일·주제) + 경로(Breadcrumb) — HowTo/FAQ 리치결과는 줄었으니 기본 기사 정보를 확실히
        g_url = f"{BASE_URL}/{learn_url(g)}"
        article = [{"@context": "https://schema.org", "@type": "TechArticle", "headline": g["title"][:110],
                    "description": (g.get("summary") or "")[:300], "inLanguage": "ko-KR", "url": g_url,
                    "mainEntityOfPage": g_url, "datePublished": iso_tz(g.get("at") or ""),
                    "dateModified": iso_tz(g.get("checked_at") or g.get("at") or ""), "about": f'{g["tool"]} {g["name"]}',
                    "proficiencyLevel": "Beginner",
                    "author": {"@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/"},
                    "publisher": {"@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/"}},
                   {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                       {"@type": "ListItem", "position": 1, "name": SITE_TITLE, "item": BASE_URL + "/"},
                       {"@type": "ListItem", "position": 2, "name": "기초 가이드", "item": f"{BASE_URL}/learn/"},
                       {"@type": "ListItem", "position": 3, "name": g["title"][:80], "item": g_url}]}]
        head = f'<script type="application/ld+json">{json.dumps(article, ensure_ascii=False)}</script>' +             f'<script type="application/ld+json">{json.dumps(how_to, ensure_ascii=False)}</script>' + (
            f'<script type="application/ld+json">{json.dumps(faq, ensure_ascii=False)}</script>' if faq else "") + (
            f'<meta property="og:image" content="https://i.ytimg.com/vi/{e(vids[0]["id"])}/hqdefault.jpg">' if vids
            else f'<meta property="og:image" content="{BASE_URL}/og/learn.png{OG_V}">') + (
            "" if guide_indexed(g) else '<meta name="robots" content="noindex,follow">')
        (folder / "index.html").write_text(
            page(f"{g['title']} | {g['tool']} 기초 - {SITE_TITLE}", body, root, desc=g.get("summary", ""),
                 canonical=f"{BASE_URL}/{learn_url(g)}", extra_head=head), encoding="utf-8")
    tools: dict[str, list] = defaultdict(list)
    for g in guides_:
        tools[g["tool"]].append(g)
    tools = dict(sorted(tools.items(), key=lambda kv: -len(kv[1])))
    PER = 24

    def row(g: dict, root: str) -> str:
        """한 줄 목록: 작은 썸네일 · 분류 · 제목 · 한 줄 설명 · 영상 표시 — 카드보다 한 화면에 많이, 훑어보기 쉽게."""
        v = (g.get("videos") or [None])[0]
        th = (f'<img src="https://i.ytimg.com/vi/{e(v["id"])}/mqdefault.jpg" alt="" loading="lazy">' if v
              else '<span class="gl-ph" aria-hidden="true"></span>')
        tags = ('<span class="gl-tag">▶ 영상</span>' if v else "") + ('<span class="gl-tag ok">✓ 검토</span>' if g.get("reviewed") else "")
        return (f'<a class="gl-row" href="{root}{learn_url(g)}">{th}<span class="gl-b"><span class="gl-k">{e(g["group"])}</span>'
                f'<span class="gl-t">{e(g["title"])}</span><span class="gl-s">{e(g.get("summary", "")[:90])}</span></span>'
                f'<span class="gl-tags">{tags}</span></a>')

    def listing(tool: str, gs: list, group) -> None:
        all_t = tools[tool]
        groups = sorted({g["group"] for g in all_t}, key=lambda x: -sum(1 for g in all_t if g["group"] == x))
        base = OUT / learn_tool_url(tool, group)
        pages = [gs[i:i + PER] for i in range(0, len(gs), PER)] or [[]]
        for n, chunk in enumerate(pages, 1):
            d = base if n == 1 else base / "page" / str(n)
            root = "../" * len(d.relative_to(OUT).parts)
            chips = (f'<a class="{"on" if not group else ""}" href="{root}{learn_tool_url(tool)}">전체<span class="n">{len(all_t)}</span></a>'
                     + "".join(f'<a class="{"on" if group == x else ""}" href="{root}{learn_tool_url(tool, x)}">{e(x)}'
                               f'<span class="n">{sum(1 for g in all_t if g["group"] == x)}</span></a>' for x in groups))
            tbase = f"{root}{learn_tool_url(tool, group)}"
            ko = tool_ko(tool)
            # 대문(분류 없음): 사람들이 치는 '사용법·튜토리얼·강좌'를 제목·첫 문단에 (12/21 'pixyz tutorial' 검색에 안 나옴)
            title = (f"{tool} 기초 가이드 — {group}" if group else
                     f"{tool} 사용법·튜토리얼 강좌 {len(all_t)}개" + (f" ({ko} 한국어)" if ko else " (한국어)"))
            body = (f'<div class="doc"><p class="crumb"><a href="{root}learn/">기초 가이드</a> › {e(tool)}'
                    + (f' › {e(group)}' if group else "") + '</p>'
                    f'<h1>{e(title)}</h1>'
                    + (f'<p class="desc">{e(tool)}{f"({e(ko)})" if ko else ""} 사용법을 처음부터 한국어로 배우는 튜토리얼 강좌 {len(gs)}개예요. '
                       '설치·화면 구성부터 기능 하나씩, 영상과 단계별 따라 하기로 정리했어요. 분류를 골라 좁혀 보세요.</p></div>' if not group else
                       f'<p class="desc">{len(gs)}개 · 기능 하나씩 영상과 따라 하기로 정리했어요. 분류를 골라 좁혀 보세요.</p></div>')
                    + (tool_hub(tool, root) if n == 1 and not group else "")
                    + f'<nav class="tabs chips gl-chips" aria-label="분류">{chips}</nav>'
                    f'<div class="gl-list">{"".join(row(g, root) for g in chunk)}</div>'
                    + pager_html(n, len(pages), lambda k: tbase + ("" if k == 1 else f"page/{k}/")))
            d.mkdir(parents=True, exist_ok=True)
            (d / "index.html").write_text(page(
                title + (f" {n}쪽" if n > 1 else "") + f" - {SITE_TITLE}", body, root,
                desc=(f"{tool} {group} 기본 기능 {len(gs)}개를 영상과 단계별 사용법으로" if group else
                      f"{tool}{f'({ko})' if ko else ''} 사용법 튜토리얼·강좌 {len(gs)}개를 한국어로. 설치부터 기능별 영상과 단계별 따라 하기까지."),
                canonical=f"{BASE_URL}/{learn_tool_url(tool, group)}" + ("" if n == 1 else f"page/{n}/"),
                # 2쪽 이후·가이드 5개 미만 분류는 얇은 목록 → 검색 제외(링크는 따라감). 애드센스 '가치 낮은 콘텐츠' 대응 (2026-12-08)
                extra_head='<meta name="robots" content="noindex,follow">' if n > 1 or group else ""),  # 12/22: 분류별 목록(83쪽)은 도구 대문과 겹치는 얇은 목록 — 대문만 색인
                encoding="utf-8")

    for t, gs in tools.items():
        listing(t, gs, None)
        for grp in {g["group"] for g in gs}:
            listing(t, [g for g in gs if g["group"] == grp], grp)

    def tile(t: str, gs: list) -> str:
        lead = next((g for g in gs if g.get("videos")), None)
        img = (f'<img src="https://i.ytimg.com/vi/{e(lead["videos"][0]["id"])}/mqdefault.jpg" alt="" loading="lazy">' if lead
               else '<span class="gl-ph" aria-hidden="true"></span>')
        top = sorted({g["group"] for g in gs}, key=lambda x: -sum(1 for g in gs if g["group"] == x))[:3]
        return (f'<a class="lt-tile" href="{learn_tool_url(t)[len("learn/"):]}">{img}<span class="lt-b"><b>{e(t)}</b>'
                f'<span class="n">{len(gs)}개</span><span class="lt-g">{" · ".join(e(x) for x in top)}</span></span></a>')
    body = ('<div class="doc"><h1>3D 그래픽 툴 기초 가이드</h1><p class="desc">모디파이어·메뉴·패널·노드 같은 기본 기능을 '
            '<b>영상</b>과 <b>따라 하기 단계</b>로 정리했어요. 먼저 <b>쓰는 도구</b>를 고르세요. · <a href="../resources/">추천 자료 모음 →</a></p></div>'
            + (f'<div class="lt-grid">{"".join(tile(t, gs) for t, gs in tools.items())}</div>'
               if guides_ else "<p>준비 중입니다 — 매일 몇 개씩 추가됩니다.</p>"))
    # 검색어 그대로 제목에: '3D 그래픽 툴 기초 가이드'로 찾는 사람이 이 페이지를 알아보게 (2026-12-07)
    (root_dir / "index.html").write_text(page(f"3D 그래픽 툴 기초 가이드 — 3ds Max·Blender·Maya·Houdini·언리얼 {len(guides_):,}개 - {SITE_TITLE}", body, "../",
                                              desc=f"3D 그래픽 툴 기초 가이드 {len(guides_):,}개. 3ds Max·Blender·Maya·Houdini·언리얼·ZBrush 기본 기능을 영상과 따라 하기 단계로 한국어 정리."),
                                         encoding="utf-8")


def build_weekly(posts: list[dict]) -> None:
    """주간 요약: ISO 주차별로 분야·도구·유형 통계와 핵심 글을 정리 (조회수 → 이미지 → 최신 순)."""
    root_dir = OUT / "weekly"
    root_dir.mkdir(exist_ok=True)
    weeks: dict[str, list] = defaultdict(list)
    for p in posts:
        if (w := iso_week(p)):
            weeks[w].append(p)
    order = sorted(weeks, reverse=True)
    views = page_views()
    for i, w in enumerate(order):
        ps = weeks[w]
        y, n = w.split("-W")
        start = datetime.fromisocalendar(int(y), int(n), 1)
        end = datetime.fromisocalendar(int(y), int(n), 7)
        tools = defaultdict(int)
        for p in ps:
            tools[(p["domain"], p.get("category") or "기타")] += 1
        top_tools = ", ".join(f"{c}({k})" for (_, c), k in sorted(tools.items(), key=lambda kv: -kv[1])[:5])
        sections = []
        for d in board_domains():
            dps = sorted([p for p in ps if p["domain"] == d],
                         key=lambda p: (-views.get(p["id"], 0), not (p.get("media") or {}).get("image"), p.get("collected_at") or ""))
            if dps:
                sections.append(f'<h2 class="sec">{e(DOMAIN_ICON[d])} {e(d)} <a href="../../{cat_url(d)}">{len(dps)}개 →</a></h2>'
                                f'<div class="cards">{"".join(card(p, "../../") for p in dps[:6])}</div>')
        nav = (f'<p class="crumb">' + (f'<a href="../{order[i + 1]}/">← 지난주</a>' if i + 1 < len(order) else "")
               + (" · " if i + 1 < len(order) and i > 0 else "") + (f'<a href="../{order[i - 1]}/">다음 주 →</a>' if i > 0 else "")
               + '</p>')
        body = (f'<div class="doc"><span class="pill">{w}</span><h1>{start:%m월 %d일} – {end:%m월 %d일} 주간 요약</h1>'
                f'<p class="desc">이번 주 정리된 글 {len(ps)}개 · 가장 활발했던 도구: {e(top_tools)}</p>{nav}</div>'
                + "".join(sections) + newsletter_box("../../"))
        (root_dir / w).mkdir(exist_ok=True)
        (root_dir / w / "index.html").write_text(
            page(f"{start:%Y년 %m월 %d일} 주간 3D 소식 요약 - {SITE_TITLE}", body, "../../",
                 desc=f"{start:%m월 %d일} 주간 3D·게임엔진·VFX·AI 3D 소식 {len(ps)}개 요약"), encoding="utf-8")
    items = "".join(
        f'<a href="{w}/"><span><span class="t">{datetime.fromisocalendar(int(w[:4]), int(w[6:]), 1):%Y년 %m월 %d일} 주간</span>'
        f'<br><span class="k">글 {len(weeks[w])}개</span></span></a>' for w in order)
    body = ('<div class="doc"><h1>주간 요약</h1><p class="desc">매주 정리된 3D 소식을 분야별로 묶어 한눈에 봅니다. '
            '바쁜 한 주, 이것만 보면 흐름을 따라갈 수 있어요.</p></div>' + f'<div class="rank">{items or "<p>준비 중</p>"}</div>')
    (root_dir / "index.html").write_text(page(f"주간 요약 - {SITE_TITLE}", body, "../"), encoding="utf-8")


def indexnow_submit(hours: int = 3, full: bool = False) -> str:
    """IndexNow: 새로 생기거나 바뀐 '검색 공개' 페이지를 검색엔진(네이버·Bing·Yandex·Seznam·Yep 공유)에 즉시 알림.
    전에는 최근 뉴스 글만 보냈는데 뉴스는 대부분 검색 제외(noindex)라 헛수고였고, 핵심인 기초 가이드는 빠져 있었음 (11/17).
    full=True 면 사이트맵 전체 (도메인 이전 직후 1회). 키 파일은 static/<32자리hex>.txt 로 사이트 루트에 배포."""
    import requests
    keys = [f.stem for f in (ROOT / "static").glob("*.txt") if re.fullmatch(r"[0-9a-f]{32}", f.stem)]
    if not keys:
        return "키 파일 없음"
    if full:
        urls = re.findall(r"<loc>([^<]+)</loc>", (OUT / "sitemap.xml").read_text(encoding="utf-8"))
    else:
        cutoff = datetime.now(timezone.utc).timestamp() - hours * 3600

        def recent(at: str) -> bool:
            try:
                return datetime.fromisoformat((at or "").replace("Z", "+00:00")).timestamp() >= cutoff
            except ValueError:
                return False
        urls = [f"{BASE_URL}/p/{p['id']}.html" for p in load_posts() if post_indexed(p) and recent(p.get("collected_at"))]
        import guides as _g
        urls += [f"{BASE_URL}/{learn_url(g)}" for g in _g.load_all() if guide_indexed(g) and any(recent(g.get(k)) for k in ("at", "improved_at", "title_at"))]  # 고친 글도 (12/27: 새 글만 알려 보강한 글을 Bing 이 몰랐음)
        if not urls:
            return "새 페이지 없음"
        urls += [f"{BASE_URL}/{x}" for x in ("", "learn/", "ai-3d/", "ai-setup/", "ai-setup/mcp/", "ai-setup/skills/", "ai-setup/license/", "radar/", "events/")]
    body = {"host": BASE_URL.split("/")[2], "key": keys[0], "keyLocation": f"{BASE_URL}/{keys[0]}.txt",
            "urlList": list(dict.fromkeys(urls))[:10000]}
    r = requests.post("https://api.indexnow.org/indexnow", json=body, timeout=30,
                      headers={"Content-Type": "application/json; charset=utf-8"})
    return f"{len(body['urlList'])}개 URL → HTTP {r.status_code}"


THIN_CHARS = 600  # 본문이 이보다 짧고 3D 전문 용어도 적으면 '얇은 글'(현재 약 15%) — 검색 노출 제외(noindex), 사이트에는 유지


def is_thin(p: dict) -> bool:
    """짧고(600자 미만) 얕은(3D 용어 3개 미만) 요약 — 대량 생성 콘텐츠로 보일 위험이 큰 글."""
    text = " ".join(f"{s.get('heading', '')} {s.get('body', '')}" for s in (p.get("sections") or []) if isinstance(s, dict))
    if len(text) >= THIN_CHARS:
        return False
    low = (text + " " + (p.get("summary") or "") + " " + (p.get("insight") or "")).lower()
    terms = ("blender", "3ds max", "maya", "zbrush", "houdini", "substance", "unreal", "unity", "cinema 4d", "maxscript",
             "python", "usd", "gltf", "shader", "rigging", "mesh", "polygon", "uv", "pbr", "render", "gaussian",
             "블렌더", "맥스", "마야", "지브러시", "후디니", "언리얼", "유니티", "셰이더", "리깅", "폴리곤", "렌더")
    return sum(t in low for t in terms) < 3


def post_indexed(p: dict) -> bool:
    """검색에 올리는 소식 글: 에디터 추천만 (2026-11-10 사장님 결정).
    요약 소식은 원문이 따로 있어 구글이 중복으로 보고, 많을수록 사이트 전체 평가를 떨어뜨림(28일 노출 1회).
    사이트에는 그대로 있고, 검색엔 기초 가이드·툴 비교·오류 해결·공모전·레이더처럼 우리만의 페이지를 올린다."""
    return bool(p.get("pick")) and not is_thin(p)


def post_head(p: dict) -> str:
    """글 페이지 SEO: og:image·article 메타 + JSON-LD (BlogPosting, BreadcrumbList)."""
    url = f"{BASE_URL}/p/{p['id']}.html"
    thin = "" if post_indexed(p) else '<meta name="robots" content="noindex,follow">'
    img = (p.get("media") or {}).get("image") or ""
    date = iso_tz(p.get("collected_at") or "")
    ld = [{
        "@context": "https://schema.org", "@type": "BlogPosting",
        "headline": p["title_ko"][:110], "description": (p.get("summary") or "")[:300],
        "datePublished": date, "dateModified": date, "inLanguage": "ko-KR",
        "mainEntityOfPage": url, "url": url, "image": [img or f"{BASE_URL}/{fallback_thumb(p)}"],
        "author": {"@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/"},
        "publisher": {"@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/"},
        "articleSection": f"{p['domain']} › {p.get('category') or '기타'}",
        "keywords": ", ".join(p.get("tags") or []), "isBasedOn": p.get("url", ""),
    }, {
        "@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": SITE_TITLE, "item": BASE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": p["domain"], "item": f"{BASE_URL}/{cat_url(p['domain'])}"},
            {"@type": "ListItem", "position": 3, "name": p.get("category") or "기타",
             "item": f"{BASE_URL}/{cat_url(p['domain'], p.get('category') or '기타')}"},
            {"@type": "ListItem", "position": 4, "name": p["title_ko"][:110], "item": url}]}]
    # </script> 탈출 방지: '<' 를 유니코드 이스케이프
    js = json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c")
    return ((f'<meta property="og:image" content="{e(img)}">' if img else
             f'<meta property="og:image" content="{BASE_URL}/{fallback_thumb(p)}">') +
            f'<meta property="og:type" content="article"><meta property="og:url" content="{e(url)}">'
            f'<meta property="article:published_time" content="{e(date)}">'
            f'<script type="application/ld+json">{js}</script>' + thin)


def post_html(p: dict, root: str, related: list[dict]) -> str:
    m = p.get("media") or {}
    parts = [f'<div class="crumb"><a href="{root}{cat_url(p["domain"])}">{e(p["domain"])}</a> › '
             f'<a href="{root}{cat_url(p["domain"], p.get("category") or "기타")}">{e(p.get("category") or "기타")}</a>'
             + (f' › <a href="{root}{cat_url(p["domain"], p.get("category") or "기타")}{TOPIC_SLUG[p["topic"]]}/">'
                f'{e(p["topic"])}</a>' if p.get("topic") in TOPIC_SLUG else "") + ' · '
             f'{kst_date(p.get("collected_at") or "")}</div><h1>{e(p["title_ko"])}</h1>',
             f'<p class="aiby">🤖 원문 핵심을 짧게 정리하고 3dflowhub 해설·실습을 덧붙인 글입니다'
             + (' · 커뮤니티 토론·튜토리얼을 참고해 실무 내용을 보강했습니다' if p.get("refs") or p.get("videos") else "")
             + ' · 정확한 내용은 원문 기준 · '
             f'{report_button("[3dflowhub] 오류 제보: " + p["title_ko"][:40], "오류 제보")}</p>']
    tip = core.tips().get("p:" + p["id"])
    if m.get("image"):
        parts.append(core.image_figure(m["image"], p["url"], p["title_ko"]))
    elif not core.VIDEO_RE.search(m.get("video") or ""):  # 원문 이미지·영상이 없으면 도구 카드로 첫 화면을 채움
        parts.append(f'<figure class="toolcard"><img src="{root}{fallback_thumb(p)}" '
                     f'alt="{e(p.get("category") or p["domain"])}" width="1200" height="630"></figure>')
    if (v := core.VIDEO_RE.search(m.get("video") or "")):
        src = f"https://www.youtube.com/embed/{v.group(1)}" if v.group(1) else f"https://player.vimeo.com/video/{v.group(2)}"
        parts.append(f'<div class="video"><iframe src="{src}" allowfullscreen loading="lazy"></iframe></div>')
    if p.get("summary"):
        parts.append(f'<p class="lead"><b>한 줄 요약</b> — {e(p["summary"])}</p>')
    if m.get("figures"):  # 논문 그림 (CC 라이선스 논문만 — 출처·라이선스 표시)
        lic = (p.get("paper") or {}).get("license", "")
        parts.append('<div class="shots">' + "".join(
            f'<figure><img src="{e(f["src"])}" alt="{e(f.get("caption_ko") or f["caption"][:80])}" loading="lazy">'
            f'<figcaption>{e(f.get("caption_ko") or f["caption"][:80])}</figcaption></figure>' for f in m["figures"][:3])
            + f'</div><p class="crumb">그림 출처: <a href="{e(p["url"])}" target="_blank" rel="noopener">논문 원문</a>'
            + (f' (<a href="{e(lic)}" target="_blank" rel="noopener license">라이선스</a>)' if lic else "") + "</p>")
    if p.get("paper_v"):
        code = (p.get("paper") or {}).get("code") or []
        parts.append('<p class="crumb">💻 코드: ' + (" · ".join(f'<a href="{e(c)}" target="_blank" rel="noopener">{e(c.split("github.com/")[-1])}</a>'
                                                       for c in code) if code else "논문에 공개 코드 링크 없음") + "</p>")
    if tip:
        parts.append(f'<div class="optip"><b>✍️ 운영자 한마디</b><p>{e(tip)}</p></div>')
    # 원문 요약은 짧게(핵심 4줄 + 원문 링크), 3dflowhub 만의 내용(해설·직접 해 보기·함께 익히기·커뮤니티 종합)을 중심으로
    # (2026-11-13 애드센스 '가치가 별로 없는 콘텐츠' — 남의 기사를 길게 다시 쓴 페이지가 사이트의 얼굴이 되지 않게)
    src_secs = [x for x in p.get("sections") or [] if isinstance(x, dict) and not x.get("added")]
    own_secs = [x for x in p.get("sections") or [] if isinstance(x, dict) and x.get("added")]
    if src_secs:
        def first(t: str) -> str:
            t = (t or "").strip()
            m2 = re.search(r"^(.{20,160}?[.!?다요])(\s|$)", t)
            return (m2.group(1) if m2 else t[:140]).strip()
        bullets = "".join(f'<li><b>{e(x.get("heading", ""))}</b> — {e(first(x.get("body", "")))}</li>' for x in src_secs[:4])
        parts.append(f'<section class="srcbox"><h2>📰 원문 핵심</h2><ul>{bullets}</ul>'
                     f'<a class="btn ghost" href="{e(p["url"])}" target="_blank" rel="noopener nofollow">원문 전체 보기 →</a></section>')
    if p.get("insight"):
        parts.append(f'<h2>💡 3dflowhub 해설</h2><blockquote>{e(p["insight"])}</blockquote>')
    if core.AI_SETUP_RE.search(f'{p.get("title", "")} {p.get("title_ko", "")}'):  # AI 작업 환경 소식 → 직접 해 보기 입구
        low = f'{p.get("title", "")} {p.get("title_ko", "")} {p.get("summary", "")}'.lower()
        how = ([("블렌더 MCP 연결하기", "learn/blender-mcp-for-blender-connect-claude-7c1a/")] if "blender" in low or "블렌더" in low else [])             + ([("언리얼 MCP 연결하기", "learn/unreal-engine-enginewire-mcp-connect-4b2e/")] if "unreal" in low or "언리얼" in low else [])             + ([("이미지 한 장으로 3D 만들기 (TRELLIS)", "learn/ai-3d-trellis-image-to-3d-a5f7/")] if re.search(r"image.to.3d|이미지.{0,4}3d|modly|trellis|hunyuan", low) else [])
        parts.append('<aside class="callout"><b>🧩 직접 해 보려면</b><p>3D 작업에 AI를 붙이는 방법을 분야별·난이도별로 모아 두었어요.</p><p>'
                     + " · ".join(f'<a href="{root}{u}">{e(t)}</a>' for t, u in how + [("AI로 3D 작업 환경 만들기 전체", "ai-setup/")]) + "</p></aside>")
    bridge = ai_bridge_guides()
    if bridge and p.get("domain") == "AI 3D" and AI_GEN_RE.search(f'{p.get("title", "")} {p.get("title_ko", "")} {p.get("summary", "")}'):
        # AI 3D 소식 → AI 결과물을 툴에서 다듬는 가이드로 (AI 3D 중심 운영, DCC 가이드는 그다음 단계)
        parts.append('<aside class="callout"><b>🧰 AI로 만든 모델, 이렇게 다듬어요</b><p>'
                     + " · ".join(f'<a href="{root}{learn_url(g)}">{e(g["title"])}</a>' for g in bridge[:4]) + "</p></aside>")
    for x in own_secs:  # 커뮤니티 토론·자료를 근거로 우리가 종합한 섹션 (출처 번호 포함)
        parts.append(f'<h2>{e(x.get("heading", ""))}</h2><p>{e(x.get("body", ""))}</p>')
    tries = [t for t in (p.get("try_it") or []) if isinstance(t, str) and t.strip()]
    if tries:
        parts.append("<h2>🛠 직접 해 보기</h2><ol>" + "".join(f"<li>{e(t)}</li>" for t in tries) + "</ol>")
    if p.get("learn"):
        parts.append("<h2>🎓 이 소식과 함께 익히기</h2><ul>" + "".join(
            f'<li><a href="{root}{e(x["url"])}">{e(x["title"])}</a></li>' for x in p["learn"]) + "</ul>")
    if p.get("videos"):
        parts.append('<h2>🎬 관련 튜토리얼</h2><div class="vids' + (" two" if len(p["videos"]) > 1 else "") + '">'
                     + "".join(yt_facade(v) for v in p["videos"]) + "</div>" + YT_JS)
    if p.get("refs"):
        parts.append('<h2>🔗 참고한 커뮤니티 토론</h2><ol class="refs">' + "".join(
            f'<li><a href="{e(r["url"])}" target="_blank" rel="noopener nofollow">{e(r["title"])}</a>'
            f' <span class="k">{e(r["source"])}' + (f' · 답글 {r["replies"]}' if r.get("replies") else "") + '</span></li>'
            for r in p["refs"]) + "</ol>")
    if related:
        parts.append("<h2>📚 함께 보면 좋은 글</h2><ul>" + "".join(
            f'<li><a href="{root}p/{r["id"]}.html">{e(r["title_ko"])}</a></li>' for r in related) + "</ul>")
    parts.append(newsletter_box(root))
    tags = "".join(f'<a>#{e(t)}</a>' for t in p.get("tags") or [])
    parts.append(f'<p class="tags">{tags}</p><hr><p>원문: <a href="{e(p["url"])}" target="_blank" rel="noopener nofollow">'
                 f'{e(p.get("title") or p["url"])}</a></p><p class="crumb">원문의 저작권은 출처에 있습니다. 이 페이지는 핵심 소개와 해설·실습 안내입니다.</p>')
    return "<article>" + "".join(parts) + "</article>"


# ─────────────────────────── 빌드 ───────────────────────────

def build_refs() -> tuple[list, list]:
    """오류 해결(/fix/)·버전별 바뀐 점(/changes/) 페이지. (fix 목록, change 목록) 반환 — 사이트맵용."""
    import refs as _refs
    fixes = sorted([x for x in _refs.load("fix") if not _refs.fix_hidden(x, _searched())], key=lambda x: (x["tool"], x["title"]))
    changes = sorted(_refs.load("change"), key=lambda x: (x["tool"], x["version"]), reverse=True)

    def ld(x: dict, url: str, section: str, section_url: str) -> str:
        data = [{"@context": "https://schema.org", "@type": "TechArticle", "headline": x["title"][:110],
                 "description": (x.get("summary") or "")[:300], "inLanguage": "ko-KR", "url": url,
                 "datePublished": iso_tz(x.get("at", "")), "dateModified": iso_tz(x.get("at", "")),
                 "about": x["tool"], "author": {"@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/"}},
                {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": SITE_TITLE, "item": BASE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": section, "item": section_url},
                    {"@type": "ListItem", "position": 3, "name": x["title"][:80], "item": url}]}]
        return f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>'

    ul = lambda items: "".join(f"<li>{e(i)}</li>" for i in items)  # noqa: E731
    (OUT / "fix").mkdir(exist_ok=True)
    searched = searched_urls()
    for x in fixes:
        d = OUT / "fix" / x["id"]
        d.mkdir(parents=True, exist_ok=True)
        root, url = "../../", f"{BASE_URL}/fix/{x['id']}/"
        badge = ('<b class="ok">✔ Blender 에서 오류 재현·해결 코드 실행 확인</b>' if x.get("verified")
                 else "실행 검증 전 (일반적인 원인·해결 정리)")
        repro = x.get("repro") if x.get("verified") else None
        body = (f'<article class="doc guide kind-fix"{tool_attr(x["tool"])}><p class="crumb"><a href="{root}fix/">오류 해결</a> › {e(x["tool"])}</p>'
                f'<h1>{e(x["title"])}</h1>'
                f'<p class="aiby">🤖 AI 가 정리 · {badge} · 작성 {e(x.get("at", "")[:10])} · '
                + report_button("[3dflowhub] 오류 해결 페이지 제보: " + x["title"][:40], "틀린 내용 제보") + '</p>'
                f'<div class="errpanel" role="note" aria-label="오류 메시지"><span class="errdot" aria-hidden="true"></span><code>{e(x["error"])}</code></div>'
                f'<p class="lead">{e(x.get("summary", ""))}</p>'
                + videos_html(x.get("videos"))
                + f'<h2>원인</h2><ul>{ul(x.get("causes", []))}</ul>'
                f'<h2>해결 순서</h2><ol class="steps">{ul(x.get("steps", []))}</ol>'
                + (f'<h2>오류가 나는 코드와 고친 코드 (실행 확인)</h2><p>오류:</p><pre class="code"><code>{e(repro["bad"])}</code></pre>'
                   f'<p>고친 코드:</p><pre class="code"><code>{e(repro["good"])}</code></pre>' if repro else "")
                + (f'<h2>해결됐는지 확인</h2><ul>{ul(x["check"])}</ul>' if x.get("check") else "")
                + (f'<h2>다시 안 생기게</h2><ul class="warn">{ul(x["prevent"])}</ul>' if x.get("prevent") else "")
                + (f'<h2>증상은 같은데 원인이 다를 때</h2><ul>{ul(x["variants"])}</ul>' if x.get("variants") else "")
                + (f'<h2>자주 묻는 질문</h2>' + "".join(f"<details><summary>{e(f['q'])}</summary><p>{e(f['a'])}</p></details>" for f in x["faq"]) if x.get("faq") else "")
                + feedback_html()
                + f'<p class="crumb"><a href="{root}fix/">← 오류 해결 전체</a> · <a href="{root}learn/">기초 가이드</a></p></article>')
        (d / "index.html").write_text(page(f"{x['title']} | {x['tool']} 오류 해결 - {SITE_TITLE}", body, root,
                                           desc=x.get("summary", "") or x["error"], canonical=url,
                                           extra_head=ld(x, url, "오류 해결", f"{BASE_URL}/fix/")
                                           + ("" if fix_indexed(x, searched) else '<meta name="robots" content="noindex,follow">')), encoding="utf-8")
    by_tool: dict[str, list] = defaultdict(list)
    for x in fixes:
        by_tool[x["tool"]].append(x)
    idx = "".join(f'<h2>{e(t)}</h2><ul>' + "".join(
        f'<li><a href="{x["id"]}/">{e(x["title"])}</a>{" ✔" if x.get("verified") else ""}</li>' for x in xs) + "</ul>"
        for t, xs in by_tool.items()) or "<p>준비 중입니다.</p>"
    (OUT / "fix" / "index.html").write_text(page(
        f"3D 툴 오류 해결 모음 - {SITE_TITLE}",
        '<div class="doc"><h1>🛠 오류 해결</h1><p class="desc">Blender·3ds Max·Maya·Unreal·Houdini·Omniverse 에서 자주 보는 '
        '오류 메시지를 원문 그대로 찾아 원인과 해결 순서를 정리했습니다. ✔ 표시는 Blender 에서 오류 재현과 해결 코드를 실제로 '
        f'실행해 확인한 페이지입니다.</p>{idx}</div>', "../", canonical=f"{BASE_URL}/fix/",
        desc="3D 툴 오류 메시지별 원인과 해결 방법"), encoding="utf-8")

    (OUT / "changes").mkdir(exist_ok=True)
    for x in changes:
        d = OUT / "changes" / x["id"]
        d.mkdir(parents=True, exist_ok=True)
        root, url = "../../", f"{BASE_URL}/changes/{x['id']}/"
        rows = "".join(f'<tr><td>{e(h["area"])}</td><td>{e(h["change"])}</td><td>{e(h.get("why", ""))}</td></tr>'
                       for h in x.get("highlights", []))
        body = (f'<article class="doc guide kind-change"{tool_attr(x["tool"])}><p class="crumb"><a href="{root}changes/">버전별 바뀐 점</a> › {e(x["tool"])}</p>'
                f'<h1>{e(x["title"])}</h1>'
                f'<p class="aiby">🤖 공식 릴리스 노트를 근거로 AI 가 정리 · 작성 {e(x.get("at", "")[:10])} · '
                f'<a href="{e(x["source"])}" target="_blank" rel="noopener">공식 릴리스 노트 원문</a></p>'
                + (f'<img class="hero-img" src="{e(x["hero"])}" alt="{e(x["title"])}" loading="lazy">' if x.get("hero") else "")
                + f'<p class="lead">{e(x.get("summary", ""))}</p>'
                + videos_html(x.get("videos"))
                + f'<h2>주요 변경</h2><table class="params"><thead><tr><th>분야</th><th>바뀐 점</th><th>작업자에게 의미</th></tr>'
                f'</thead><tbody>{rows}</tbody></table>'
                + (f'<h2>예전 파일·스크립트에 영향</h2><ul class="warn">{ul(x["breaking"])}</ul>' if x.get("breaking") else "")
                + feedback_html()
                + f'<p class="crumb"><a href="{root}changes/">← 버전별 바뀐 점 전체</a></p></article>')
        (d / "index.html").write_text(page(f"{x['title']} - {SITE_TITLE}", body, root, desc=x.get("summary", ""),
                                           canonical=url, extra_head=ld(x, url, "버전별 바뀐 점", f"{BASE_URL}/changes/")),
                                      encoding="utf-8")
    idx = "<ul>" + "".join(f'<li><a href="{x["id"]}/">{e(x["title"])}</a></li>' for x in changes) + "</ul>" \
        if changes else "<p>준비 중입니다.</p>"
    (OUT / "changes" / "index.html").write_text(page(
        f"3D 툴 버전별 바뀐 점 - {SITE_TITLE}",
        '<div class="doc"><h1>🆕 버전별 바뀐 점</h1><p class="desc">공식 릴리스 노트를 근거로, 작업자에게 무엇이 달라지는지 '
        f'한국어로 정리했습니다. 각 페이지에 원문 링크가 있습니다.</p>{idx}</div>', "../",
        canonical=f"{BASE_URL}/changes/", desc="Blender·Houdini 등 3D 툴 버전별 변경 사항 한국어 정리"), encoding="utf-8")
    return fixes, changes


def manual_section(x: dict, root: str) -> str:
    """심화 내용(옵션 전체·값 비교 그림·응용·문제 해결) — 기초 가이드 페이지 아래 '📘 더 깊이' 로 붙임 (사장님: 따로 뺄 필요 없음)."""
    ul = lambda xs: "".join(f"<li>{e(v)}</li>" for v in xs)  # noqa: E731
    opts = "".join(f'<tr><th scope="row"><code>{e(o["name"])}</code></th><td>{e(o.get("value", ""))}</td>'
                   f'<td>{e(o.get("effect", ""))}</td><td>{e(o.get("tip", ""))}</td></tr>' for o in x["options"])
    recipes = "".join(f'<div class="box"><h3>{e(r["title"])}</h3><ol>{ul(r["steps"])}</ol></div>' for r in x["recipes"])
    trouble = "".join(f'<li><b>{e(t["symptom"])}</b> → {e(t["fix"])}</li>' for t in x["troubleshoot"])
    modes = "".join(f'<li><b>{e(m["name"])}</b> — {e(m["desc"])}</li>' for m in x["modes"])
    badge = "공식 문서 본문 근거" if x.get("grounded") else "일반적으로 확인된 내용 위주"
    return (f'<section id="deep" class="deep"><h2>📘 더 깊이 — 옵션 전체·응용·문제 해결</h2>'
            f'<p class="aiby">{badge} · 작성 {e(x.get("at", "")[:10])}</p><p>{e(x["overview"])}</p>' + updates_html(x)
            + shots_html(x.get("shots") or [], root)
            + (f'<h3>여는 방법</h3><p>{e(x["access"])}</p>' if x.get("access") else "")
            + '<h3>옵션 전체</h3><div class="tblwrap"><table class="params"><thead><tr><th>옵션</th><th>값·기본값</th>'
              f'<th>효과</th><th>실무 팁</th></tr></thead><tbody>{opts}</tbody></table></div>'
            + doc_figures(x.get("images") or [])
            + (f"<h3>모드별 차이</h3><ul>{modes}</ul>" if modes else "")
            + (f'<h3>응용 레시피</h3><div class="ex">{recipes}</div>' if recipes else "")
            + (f'<h3>무거울 때</h3><ul>{ul(x["performance"])}</ul>' if x["performance"] else "")
            + (f'<h3>증상별 문제 해결</h3><ul class="warn">{trouble}</ul>' if trouble else "")
            + (f'<h3>버전별 차이</h3><p>{e(x["versions"])}</p>' if x.get("versions") else "")
            + "</section>")


def redirect_page(target: str, title: str) -> str:
    """옛 주소 → 새 주소 (검색 결과·외부 링크가 깨지지 않게). 검색 노출 제외, canonical 은 새 주소."""
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{e(title)}</title>'
            f'<meta name="robots" content="noindex"><link rel="canonical" href="{e(target)}">'
            f'<meta http-equiv="refresh" content="0; url={e(target)}"></head>'
            f'<body><p><a href="{e(target)}">{e(title)} 페이지로 이동</a></p></body></html>')


def build_merged(visible: list[dict], all_guides: list[dict]) -> int:
    """겹쳐서 합친 가이드(merged_into)의 옛 주소 → 남긴 가이드로 이동."""
    shown = {g["id"]: g for g in visible}
    n = 0
    for g in all_guides:
        to = shown.get(g.get("merged_into"))
        if to and g["id"] not in shown:
            for page in (OUT / "learn" / g["id"], OUT / "manual" / g["id"]):
                page.mkdir(parents=True, exist_ok=True)
                (page / "index.html").write_text(redirect_page(f"{BASE_URL}/learn/{to['id']}/", to["title"]), encoding="utf-8")
            n += 1
    return n


def build_manual(guides_: list[dict]) -> int:
    """옛 /manual/ 주소 → 기초 가이드의 '더 깊이' 로 이동 (심화 매뉴얼은 가이드 페이지에 합쳐짐)."""
    import manual as _manual
    visible = {g["id"]: g for g in guides_}
    items = [x for x in _manual.load_all() if x["id"] in visible]
    (OUT / "manual").mkdir(exist_ok=True)
    for x in items:
        d = OUT / "manual" / x["id"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(redirect_page(f"{BASE_URL}/learn/{x['id']}/#deep", x["title"]), encoding="utf-8")
    (OUT / "manual" / "index.html").write_text(redirect_page(f"{BASE_URL}/learn/", "기초 가이드"), encoding="utf-8")
    return len(items)


def event_card(x: dict, root: str) -> str:
    """공모전·잼 카드: 그림 · D-day · 종류 · 제목 · 주최 · 분야 (원문으로 연결)."""
    try:
        left = (datetime.fromisoformat(x["deadline"]).date() - datetime.now(timezone(timedelta(hours=9))).date()).days
    except ValueError:
        left = None
    dday = "오늘 마감" if left == 0 else (f"D-{left}" if left is not None else "")
    if x["kind"] == "행사·컨퍼런스" and x.get("start"):  # 행사는 시작까지 남은 날
        try:
            left = (datetime.fromisoformat(x["start"]).date() - datetime.now(timezone(timedelta(hours=9))).date()).days
            dday = "진행 중" if left <= 0 else f"D-{left}"
        except ValueError:
            pass
    hot = " hot" if left is not None and left <= 7 else ""
    if x["kind"] == "행사·컨퍼런스":  # 행사는 마감이 아니라 개최 기간
        when = f'{e(x.get("start", "")[:10].replace("-", "/"))}–{e(x["deadline"][5:].replace("-", "/"))} 개최'
    else:
        when = (f'{e(x["start"][5:].replace("-", "/"))} 시작 · ' if x.get("start") and x["start"] > kst_date(datetime.now(timezone.utc).isoformat()) else "") \
            + f'{e(x["deadline"][5:].replace("-", "/"))} 마감'
    img = (f'<div class="img"><img src="{e(x["image"])}" alt="" loading="lazy" referrerpolicy="no-referrer"></div>'
           if x.get("image") else f'<div class="img evph">{"🎮" if x["kind"] == "게임 잼" else ("🎤" if x["kind"] == "행사·컨퍼런스" else "🏆")}</div>')
    extra = " · ".join(v for v in [x.get("prize", ""), f'{x["joined"]:,}명 참가' if x.get("joined") else ""] if v)
    return (f'<a class="card evcard" href="{e(x["url"])}" target="_blank" rel="noopener">{img}<div class="body">'
            f'<div class="evmeta"><span class="dd{hot}">{dday}</span><span class="pill">{e(x["kind"])} · {e(x["region"])}</span></div>'
            f'<h3 class="t">{e(x["title"])}</h3><div class="s">{e(x.get("org", ""))}{" · " + e(x["fields"]) if x.get("fields") else ""}</div>'
            f'<div class="k">{when}{" · " + e(extra) if extra else ""}</div></div></a>')


def build_events() -> int:
    """공모전·게임 잼·3D 챌린지 (/events/) — 마감 임박 순, 지난 일정은 자동 제외."""
    import events as _ev
    xs = _ev.load_all()
    (OUT / "events").mkdir(exist_ok=True)
    groups = [("⏰ 마감 임박 (7일 이내)", [x for x in xs if x["deadline"] <= (datetime.now(timezone(timedelta(hours=9))) + timedelta(days=7)).strftime("%Y-%m-%d")]),
              ("🇰🇷 국내 공모전", [x for x in xs if x["region"] == "국내"]),
              ("🎮 해외 게임 잼", [x for x in xs if x["kind"] == "게임 잼"]),
              ("🧊 3D 챌린지", [x for x in xs if x["kind"] == "3D 챌린지"]),
              ("🎤 행사·컨퍼런스", [x for x in xs if x["kind"] == "행사·컨퍼런스"])]
    body = ('<div class="doc"><h1>🏆 공모전·게임 잼</h1><p class="desc">3D·게임·애니메이션·캐릭터 작업자가 참가할 수 있는 국내 공모전과 '
            '해외 게임 잼·3D 챌린지를 마감 임박 순으로 모았습니다. 매일 갱신되고, 마감이 지나면 자동으로 빠집니다. '
            '참가 조건·일정은 반드시 원문에서 확인하세요.</p>'
            + (f'<p class="as-answer"><b>{datetime.now(timezone(timedelta(hours=9))):%Y년 %m월 %d일} 기준</b> 모집 중인 공모전·게임 잼·행사는 {len(xs)}개예요'
               f' (국내 {sum(x["region"] == "국내" for x in xs)}개, 게임 잼 {sum(x["kind"] == "게임 잼" for x in xs)}개). '
               f'가장 먼저 마감되는 것은 {e(xs[0]["title"])}({e(xs[0]["deadline"][5:].replace("-", "/"))} 마감)이에요.</p>' if xs else "")
            + '</div>'
            + "".join(f'<h2 class="sec">{e(t)} <small>{len(g)}개</small></h2><div class="cards">{"".join(event_card(x, "../") for x in g[:24])}</div>'
                      for t, g in groups if g)
            + ("" if xs else "<p>지금은 모집 중인 일정이 없습니다.</p>")
            + '<p class="crumb">출처: 위비티(국내 공모전) · itch.io(게임 잼) · CGTrader·BlenderArtists(3D 챌린지) · 각 행사 공식 사이트 — 제목·날짜·링크만 모아 원문으로 연결합니다.</p>')
    (OUT / "events" / "index.html").write_text(page(
        f"3D·게임 공모전·게임 잼 일정 (마감 임박 순) - {SITE_TITLE}", body, "../", canonical=f"{BASE_URL}/events/",
        desc="3D·게임·애니메이션 공모전과 해외 게임 잼·3D 챌린지를 마감 임박 순으로 — 매일 갱신",
        extra_head=jsonld({"@context": "https://schema.org", "@type": "CollectionPage", "name": "3D·게임 공모전·게임 잼 일정", "url": f"{BASE_URL}/events/",
                           "inLanguage": "ko", "dateModified": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                           "mainEntity": {"@type": "ItemList", "numberOfItems": len(xs), "itemListElement": [
                               {"@type": "ListItem", "position": k, "name": x["title"], "url": x["url"]} for k, x in enumerate(xs[:50], 1)]}})), encoding="utf-8")
    return len(xs)


def radar_card(x: dict) -> str:
    stat = " · ".join(v for v in [f'★ {x["stars"]:,}' if x.get("stars") else "", f'♥ {x["likes"]:,}' if x.get("likes") else "",
                                  f'⬇ {x["downloads"]:,}' if x.get("downloads") else ""] if v)
    lic = {"가능": "상업 사용 가능", "불가": "상업 사용 불가", "확인 필요": "라이선스 확인 필요",
           "한국 제외": "⚠️ 한국은 라이선스 사용 지역에서 제외"}.get(x.get("commercial"), "")
    img = (f'<div class="img"><img src="{e(x["image"])}" alt="" loading="lazy" referrerpolicy="no-referrer" '
           f'onerror="this.parentNode.classList.add(\'evph\');this.remove()"></div>' if x.get("image")
           else f'<div class="img evph">{e(x.get("emoji") or "🧊")}</div>')
    return (f'<a class="card evcard" href="{e(x["url"])}" target="_blank" rel="noopener">{img}<div class="body">'
            f'<div class="evmeta"><span class="pill">{e(x["source"])}</span>'
            + (f'<span class="dd{" hot" if x.get("commercial") in ("불가", "한국 제외") else ""}">{e(lic)}</span>' if lic else "")
            + f'</div><h3 class="t">{e(x["name"])}</h3><div class="s">{e(x.get("desc") or x.get("desc_en", ""))}</div>'
            f'<div class="k">{e(x.get("owner", ""))}{" · " + e(stat) if stat else ""}{" · " + e(x["updated"]) if x.get("updated") else ""}</div></div></a>')


def build_radar() -> int:
    """🛰️ AI 3D 레이더 (/radar/) — 허깅페이스·GitHub·Civitai·Kaggle 에서 지금 뜨는 3D 관련 것."""
    import radar as _radar
    import linkcheck
    xs = linkcheck.keep(_radar.load())  # 2번 연속 안 열린 원본은 뺌
    (OUT / "radar").mkdir(exist_ok=True)
    order = [("🧪 브라우저에서 바로 써 보기 (Hugging Face Spaces)", "바로 써 보기"),
             ("🤖 3D 생성 AI 모델 (Hugging Face)", "AI 모델"),
             ("🛠 오픈소스 (GitHub)", "오픈소스"),
             ("🎨 3D 스타일 이미지 모델 (Civitai)", "이미지 모델"),
             ("📦 3D 데이터셋 (Kaggle)", "데이터셋")]
    rank = lambda x: -(x.get("likes") or x.get("stars") or x.get("downloads") or 0)  # noqa: E731
    body = ('<div class="doc wide"><h1>🛰️ AI 3D 레이더</h1><p class="desc">허깅페이스·GitHub·Civitai·Kaggle 에서 지금 많이 쓰이는 3D 관련 '
            'AI 모델·데모·오픈소스·데이터셋을 모았습니다. 하루 두 번 갱신되고, 카드마다 상업 사용 가능 여부를 표시합니다 '
            '(최종 조건은 원문 라이선스를 확인하세요).</p>'
            # 5개 묶음이 1만 px 넘게 이어져 아래 묶음은 스크롤해야만 보였음 → 맨 위 바로가기 + 묶음마다 6개만, 나머지는 펼치기
            + '<nav class="as-chips" aria-label="레이더 묶음">' + "".join(
                f'<a class="as-chip" href="#r-{i}">{e(s)} <b>{sum(x["kind"] == s for x in xs)}</b></a>'
                for i, (t, s) in enumerate(order) if any(x["kind"] == s for x in xs)) + '</nav></div>'
            + "".join(
                (lambda g: f'<h2 class="sec" id="r-{i}">{e(t)} <small>{len(g)}개</small></h2><div class="cards">'
                 + "".join(radar_card(x) for x in g[:6]) + "</div>"
                 + (f'<details class="r-more"><summary>{len(g[6:24])}개 더 보기</summary><div class="cards">'
                    + "".join(radar_card(x) for x in g[6:24]) + "</div></details>" if len(g) > 6 else ""))(
                    sorted([x for x in xs if x["kind"] == k], key=rank))
                for i, (t, k) in enumerate(order) if any(x["kind"] == k for x in xs))
            + ("" if xs else "<p>준비 중입니다.</p>")
            + '<p class="crumb">출처: Hugging Face·GitHub·Civitai(성인물·실존 인물 제외)·Kaggle 공개 API — 이름·설명·인기·라이선스·링크만 모아 원문으로 연결합니다.</p>')
    (OUT / "radar" / "index.html").write_text(page(
        f"AI 3D 레이더 — 3D 생성 AI 모델·데모·오픈소스 - {SITE_TITLE}", body, "../", canonical=f"{BASE_URL}/radar/",
        desc="허깅페이스·GitHub·Civitai·Kaggle 에서 지금 뜨는 3D 생성 AI 모델, 바로 써 보는 데모, 오픈소스, 데이터셋 — 상업 사용 여부 표시"),
        encoding="utf-8")
    return len(xs)


AISETUP_PAGES = [  # (주소, 분야 앞글자, 검색 제목, 설명) — 분야마다 검색어에 맞춘 별도 페이지 (2026-12-09)
    ("mcp", "MCP", "블렌더 MCP·언리얼 MCP·마야 MCP 연결 모음 — AI가 3D 툴을 직접 조작",
     "Claude 같은 AI 앱이 블렌더·언리얼·마야·후디니를 말로 조작하게 하는 MCP를 난이도·라이선스와 함께 정리했어요."),
    ("skills", "스킬", "3D 작업용 AI 스킬 모음 — Claude·Codex에게 3D 작업법 가르치기",
     "블렌더·Three.js·언리얼 작업 요령을 AI에게 넣어 주는 스킬 파일을 난이도·라이선스와 함께 정리했어요."),
    ("local-ai-3d", "로컬", "로컬 AI 3D 생성 — 이미지 한 장으로 3D 모델 만드는 무료 프로그램",
     "내 PC 그래픽카드로 이미지·글을 3D 모델로 바꾸는 오픈소스(TRELLIS·Hunyuan3D 등)를 필요한 사양·라이선스(한국 제외 여부)와 함께 정리했어요."),
    ("pipeline", "3D 자동화", "3D 자동화 공정 도구 모음 — CAD 변환·사진 복원·최적화·UV·베이크 오픈소스",
     "CAD·BIM 변환, 사진으로 3D 복원, 메시 최적화, 자동 UV, 텍스처 베이크를 자동으로 이어 주는 오픈소스를 난이도·라이선스와 함께 정리했어요."),
    ("comfyui", "ComfyUI", "ComfyUI 3D 워크플로·노드 모음 — 텍스처·3D 생성",
     "ComfyUI에서 3D 모델·텍스처를 만드는 노드와 워크플로를 난이도·라이선스와 함께 정리했어요."),
    ("agents", "에이전트", "3D 작업 자동화 AI 에이전트 모음 — 여러 단계를 AI가 이어서",
     "모델링부터 게임 제작까지 여러 단계를 AI가 이어서 하는 에이전트 도구를 난이도·라이선스와 함께 정리했어요."),
]


def jsonld(data: dict) -> str:
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")  # 설명 글에 </script> 가 있어도 안 깨지게
    return f'<script type="application/ld+json">{js}</script>'





def visible_guides() -> list[dict]:
    """숨김(hide)이 아닌 기초 가이드만 — 숨긴 가이드로 링크를 걸면 내부 링크 검사가 배포를 막음 (2026-12-13)."""
    import guides as _gd
    cur = core.curation_state()
    return [g for g in _gd.load_all() if cur.get("learn:" + g["id"]) != "hide"]

def build_pipeline_map() -> int:
    """3D 자동화 공정 지도 — 단계별 선택지(상용·오픈소스·연구) + 관련 한국어 가이드 + 정찰로 모인 저장소 (2026-12-13)."""
    data = core._load_json(core.ROOT / "content" / "pipeline_map.json", {})
    stages = data.get("stages") or []
    if not stages:
        return 0
    import aisetup
    import guides as _gd
    import linkcheck
    root = "../../"
    by_doc: dict[str, list] = {}
    for g in visible_guides():
        if str(g.get("doc", "")).startswith("http"):
            by_doc.setdefault(g["doc"].rstrip("/"), []).append(g)
    found = [x for x in linkcheck.keep(aisetup.load()) if x["area"].startswith("3D 자동화")]
    secs = ""
    for st in stages:
        rows, how = "", []
        for t in st["tools"]:
            gs = by_doc.get(t["url"].rstrip("/"), [])
            how += [g for g in gs if g not in how]
            g_link = "".join(f' <a href="{root}{learn_url(g)}">가이드</a>' for g in gs[:1])
            rows += (f'<tr><th scope="row"><a href="{e(t["url"])}" target="_blank" rel="noopener">{e(t["name"])}</a>{g_link}</th>'
                     f'<td>{e(t["type"])}</td><td>{e(t["auto"])}</td><td>{e(t.get("note", ""))}</td></tr>')
        secs += (f'<section class="pm-st" id="{e(st["id"])}"><h2>{e(st["name"])}</h2><p>{e(st["desc"])}</p>'
                 '<div class="lt-wrap"><table class="lt"><thead><tr><th scope="col">도구</th><th scope="col">종류·라이선스</th>'
                 f'<th scope="col">자동화</th><th scope="col">메모</th></tr></thead><tbody>{rows}</tbody></table></div></section>')
    extra = ""
    if found:
        extra = ('<section class="pm-st"><h2>새로 찾은 공정 도구 (GitHub 정찰, 주 2회)</h2><ul>'
                 + "".join(f'<li><a href="{e(x["url"])}" target="_blank" rel="noopener">{e(x["repo"])}</a> — {e(x.get("what", ""))}'
                           + (f' <small>⚠️ {e(x["risk"])}</small>' if x.get("risk") else "") + '</li>' for x in found[:12]) + '</ul></section>')
    css = ('<style>.lt-wrap{overflow-x:auto}.lt{width:100%;min-width:680px;border-collapse:collapse;font-size:.92rem}'
           '.lt th,.lt td{padding:.55rem .5rem;border-bottom:1px solid var(--line,#e5e5e5);text-align:left;vertical-align:top}'
           '.lt thead th{white-space:nowrap}.lt th[scope=row]{min-width:9rem}.lt th a+a{font-size:.8rem;font-weight:400}'
           '.pm-st{margin:2rem 0}.pm-st>p{max-width:72ch}[id]{scroll-margin-top:130px}</style>')
    nav = '<nav class="as-chips" aria-label="공정 단계">' + "".join(
        f'<a class="as-chip" href="#{e(st["id"])}">{e(st["name"].split(" ", 1)[1].split(" —")[0])}</a>' for st in stages) + '</nav>'
    title = "3D 자동화 공정 지도 — CAD·사진·스캔에서 게임용 3D까지 단계별 도구"
    body = (f'<article class="as-page"><nav class="crumb"><a href="{root}ai-setup/">AI로 3D 작업 환경 만들기</a> › 3D 자동화 공정 지도</nav>'
            '<div class="as-hero"><p class="as-eyebrow">3D 자동화</p><h1>3D 자동화 공정 지도</h1>'
            '<p class="lead">설계 데이터·사진·스캔을 받아 최적화·UV·베이크를 거쳐 원하는 포맷으로 내보내기까지, 단계마다 쓸 수 있는 상용·오픈소스 도구를 나란히 정리했어요. '
            '특정 도구 하나가 아니라 단계별 선택지를 비교하는 지도예요.</p></div>'
            + css + nav + secs + extra
            + f'<p class="k">{e(data.get("checked", ""))} 기준. “자동화”는 명령줄·스크립트로 부를 수 있는지예요. 유료 도구는 요금제에 따라 자동화 기능이 막혀 있을 수 있으니 확인하세요. '
            '라이선스 비교는 <a href="' + root + 'ai-setup/license/">AI 3D 라이선스 한눈에 보기</a>.</p>'
            + feedback_html() + '</article>')
    d = OUT / "ai-setup" / "pipeline-map"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(page(
        f"{title} - {SITE_TITLE}", body, root,
        desc="CAD·BIM 변환, 사진 측량(RealityScan·COLMAP), 테셀레이션(Pixyz·Open CASCADE), 최적화, 자동 UV(RizomUV·xatlas), 베이크(Blender·Substance)까지 3D 자동화 공정 단계별 도구 비교.",
        canonical=f"{BASE_URL}/ai-setup/pipeline-map/",
        extra_head=jsonld({"@context": "https://schema.org", "@type": "TechArticle", "headline": title, "inLanguage": "ko",
                           "url": f"{BASE_URL}/ai-setup/pipeline-map/", **({"dateModified": data["checked"]} if data.get("checked") else {}),
                           "hasPart": [{"@type": "ItemList", "name": st["name"], "itemListElement": [
                               {"@type": "ListItem", "position": k, "name": t["name"], "url": t["url"]} for k, t in enumerate(st["tools"], 1)]}
                               for st in stages]})), encoding="utf-8")
    return sum(len(st["tools"]) for st in stages)

LT_CSS = ('<style>.lt-wrap{overflow-x:auto}.lt{width:100%;border-collapse:collapse;font-size:.92rem}'
          '.lt th,.lt td{padding:.6rem .5rem;border-bottom:1px solid var(--line,#e5e5e5);text-align:left;vertical-align:top}'
          '.lt{min-width:760px}.lt thead th{white-space:nowrap}.lt th[scope=row]{min-width:9.5rem}'
          '.lt th small{display:block;opacity:.65;font-weight:400}.lt th a+a{font-size:.8rem;font-weight:400}'
          '.lc{display:inline-block;padding:.1rem .5rem;border-radius:99px;font-size:.82rem;white-space:nowrap}'
          '.lc.ok{background:#dcfce7;color:#14532d}.lc.mid{background:#fef3c7;color:#713f12}.lc.no{background:#fee2e2;color:#7f1d1d}</style>')


AI3D_LOCAL = ("TRELLIS.2", "TripoSG", "TripoSR", "Stable Fast 3D", "Hunyuan3D 2.1")  # 대표 페이지에 보일 무료 프로그램 (자료는 ai3d_licenses.json)


# 12/29 PC의 Blender 4.2.16 으로 직접 잰 값: (그림, 이름, 삼각형, GLB 용량, 모양 차이 99% 지점 = 가장 긴 변 대비 %, 한 줄 평)
AI3D_TEST_DATE = "2026-12-29"
AI3D_TEST = [("original", "줄이기 전", 421532, "9.6MB", None, "선이 너무 촘촘해 표면이 까맣게 보여요"),
             ("decimate-10", "Decimate 0.1", 42152, "742KB", 0.03, "눈으로는 원본과 구별하기 어려워요"),
             ("decimate-2", "Decimate 0.02", 8430, "149KB", 0.10, "삼각형을 98% 줄여도 모양이 거의 그대로예요"),
             ("decimate-05", "Decimate 0.005", 2106, "38KB", 0.26, "눈과 귀 둘레가 각지기 시작해요"),
             ("decimate-01", "Decimate 0.001", 420, "8KB", 0.93, "멀리 두는 소품이 아니면 쓰기 어려워요"),
             ("remesh", "Remesh (Voxel 0.06)", 8328, "147KB", 1.00, "면은 고르지만 눈과 코의 굴곡이 뭉개져요")]


def build_ai3d_hub() -> int:
    """AI 3D 메뉴 첫 화면 (/ai-3d/) — 뜻·만드는 순서·도구 비교·다듬기 (12/23 사장님 결정: 'AI 3D' 검색과 AI 답변의 입구).
    웹 서비스는 content/ai3d_services.json, 무료 프로그램은 content/ai3d_licenses.json 을 그대로 써서 두 페이지 숫자가 어긋나지 않게."""
    data = core._load_json(core.ROOT / "content" / "ai3d_services.json", {})
    lic = core._load_json(core.ROOT / "content" / "ai3d_licenses.json", {})
    services = data.get("items") or []
    if not services:
        return 0
    root, url = "../", f"{BASE_URL}/ai-3d/"
    guides_ = {g["id"]: g for g in visible_guides()}
    by_doc = {str(g.get("doc", "")).rstrip("/"): g for g in guides_.values() if g.get("tool") == "AI 3D" and g.get("doc")}
    mark = {"yes": ("가능", "ok"), "limited": ("조건부", "mid"), "no": ("불가", "no"), "check": ("확인 필요", "mid")}

    def ln(gid: str, text: str) -> str:  # 숨긴 가이드는 링크 없이 글자만
        return f'<a href="{root}{learn_url(guides_[gid])}">{e(text)}</a>' if gid in guides_ else e(text)

    def pill(v: str) -> str:
        t, c = mark.get(v, mark["check"])
        return f'<span class="lc {c}">{t}</span>'

    web = "".join(
        f'<tr><th scope="row"><a href="{e(x["url"])}" target="_blank" rel="noopener">{e(x["name"])}</a>'
        + (f' {ln(x["guide"], "가이드")}' if x.get("guide") in guides_ else "") + f'<small>{e(x["good"])}</small></th>'
        f'<td>{e(x["free"])}</td><td>{e(x["price"])}</td><td>{pill(x["commercial"])}<small>{e(x["terms"])}</small></td><td>{e(x["formats"])}</td></tr>'
        for x in services)
    local = [x for n in AI3D_LOCAL for x in lic.get("items") or [] if x["name"] == n]
    loc = ""
    for x in local:
        g = by_doc.get(x["url"].rstrip("/"))
        kr = '<span class="lc no">적용 안 됨</span>' if x["korea"] == "no" else '<span class="lc ok">적용</span>' if x["korea"] == "yes" else pill("check")
        loc += (f'<tr><th scope="row"><a href="{e(x["url"])}" target="_blank" rel="noopener">{e(x["name"])}</a>'
                + (f' <a href="{root}{learn_url(g)}">가이드</a>' if g else "") + f'</th><td>{e(x["vram"])}</td>'
                f'<td>{pill(x["commercial"])}</td><td>{kr}</td><td>{e(x["license"])}<small>{e(x.get("note", ""))}</small></td></tr>')

    def table(cap: str, heads: list[str], rows: str) -> str:
        return (f'<div class="lt-wrap" tabindex="0" role="region" aria-label="{e(cap)}"><table class="lt"><caption class="k">{e(cap)}</caption><thead><tr>'
                + "".join(f'<th scope="col">{h}</th>' for h in heads) + f'</tr></thead><tbody>{rows}</tbody></table></div>')

    flow = [("1", "넣기", "사진·글·여러 각도 사진"), ("2", "AI로 생성", "모양과 텍스처가 나와요"),
            ("3", "다듬기", "폴리곤·UV·크기 정리"), ("4", "쓰기", "게임·영상·3D 프린팅")]
    picks = [("🎮", "게임 소품", "FBX·GLB로 받아 폴리곤을 줄여서 써요. 웹 서비스로 시안을 만들고 주인공 모델은 직접 만드는 편이 나아요.", "Meshy · 3D AI Studio · Sloyd"),
             ("🖨️", "3D 프린팅", "STL이나 3MF로 받는 도구를 고르고, 뽑기 전에 구멍과 얇은 곳을 확인해요.", "Meshy · 3D AI Studio(STL)"),
             ("📷", "실제 장소·물건", "사진 여러 장이나 영상으로 공간을 담는 가우시안 스플래팅이 맞아요. 생성이 아니라 복원이에요.",
              " · ".join([ln("ai-3d-photos-to-gaussian-splatting-78d0", "사진으로 만들기"), ln("ai-3d-supersplat-editor-0682", "SuperSplat 편집")])),
             ("🔒", "밖으로 못 보내는 자료", "내 PC에 설치하는 무료 프로그램을 쓰면 사진을 외부 서비스에 올리지 않아도 돼요. NVIDIA 그래픽카드가 필요해요.",
              " · ".join([ln("ai-3d-trellis-2-51da", "TRELLIS.2"), ln("ai-3d-triposg-a27d", "TripoSG")]))]
    fixes = [("크기와 방향 맞추기", "AI 결과는 실제 크기와 다를 때가 많아요. 가져온 뒤 크기부터 맞춰요.", [("blender-import-gltf-glb-d638", "Blender GLB 가져오기")]),
             ("폴리곤 줄이기", "촘촘하고 고르지 않은 삼각형을 정리해요.", [("blender-decimate-modifier-88bf", "Blender Decimate"), ("3ds-max-prooptimizer-f315", "3ds Max ProOptimizer")]),
             ("면 다시 짜기", "움직이거나 부드럽게 휘어야 하면 면 흐름을 새로 만들어요.", [("blender-remesh-modifier-7ed3", "Blender Remesh"), ("3ds-max-retopology-modifier-fac3", "3ds Max Retopology")]),
             ("UV 다시 펴기", "조각난 UV를 새로 펴면 텍스처를 고치기 쉬워요.", [("blender-smart-uv-project-d063", "Blender Smart UV")]),
             ("내보내기", "게임 엔진에는 FBX나 GLB로 넘겨요.", [("blender-fbx-and-gltf-export-4b41", "Blender FBX·glTF"), ("3ds-max-fbx-export-settings-0d11", "3ds Max FBX")])]
    faq = [("AI 3D를 무료로 쓸 수 있나요?", "네. Meshy는 매달 100크레딧을 무료로 주고, TRELLIS.2·TripoSG·TripoSR은 무료로 설치해 쓸 수 있어요. 설치형은 NVIDIA 그래픽카드가 필요해요."),
           ("AI로 만든 3D 모델을 판매하거나 회사 일에 써도 되나요?", "도구마다 달라요. Meshy 무료 결과물은 출처를 적어야 하고, Sloyd 무료는 개인용이에요. MIT 라이선스인 TRELLIS.2·TripoSG·TripoSR은 상업 사용이 허용돼요. 넣은 사진의 권리도 따로 확인하세요."),
           ("Hunyuan3D를 한국에서 써도 되나요?", "내려받아 쓰는 Hunyuan3D 2.1은 라이선스 원문에 한국에는 적용되지 않는다고 적혀 있어요. 한국에서는 사용 권리가 주어지지 않으니 MIT 라이선스 도구를 고르는 편이 안전해요."),
           ("AI가 만든 모델을 게임에 바로 넣어도 되나요?", "멀리 보이는 소품은 가능할 때도 있지만, 보통은 폴리곤을 줄이고 UV를 정리한 뒤 넣어요."),
           ("AI 3D 모델의 폴리곤은 얼마나 줄여도 되나요?", "모델마다 달라요. 직접 재 보니 삼각형 42만 개짜리 연습용 모델은 Blender Decimate로 약 8,400개(2%)까지 줄여도 모양 차이가 가장 긴 변의 0.1% 안팎이었고, 2,100개부터 각진 곳이 보였어요. 0.1부터 시작해 조금씩 낮추며 확인하세요."),
           ("가우시안 스플래팅과 AI 3D 생성은 뭐가 다른가요?", "가우시안 스플래팅은 실제 사진 여러 장으로 그 장면을 복원해요. AI 3D 생성은 사진 한 장이나 글을 보고 안 보이는 면까지 새로 만들어요.")]
    vids = [v for v in ((guides_.get(i, {}).get("videos") or [None])[0] for i in
                        ("ai-3d-trellis-2-51da", "ai-3d-photos-to-gaussian-splatting-78d0", "blender-remesh-modifier-7ed3")) if v]
    more = [(u, ic, t, d) for g, links in site_menu() if g == "AI 3D" for u, ic, t, d in links if u != "ai-3d/"] \
        + [("learn/t/ai-3d/", "📚", "AI 3D 가이드", "TRELLIS·가우시안 스플래팅 사용법"), ("compare/ai-image-to-3d/", "🔍", "이미지→3D 더 자세히", "도구마다 방법·장점·한계")]
    more = [m for m in more if (m[0] != "compare/ai-image-to-3d/" or any(x["id"] == "ai-image-to-3d" for x in visible_compares()))]
    css = ('<style>.h3-flow{list-style:none;padding:0;margin:22px 0;display:grid;grid-template-columns:repeat(4,1fr);gap:10px}'
           '.h3-flow li{position:relative;padding:16px;border-radius:18px;background:var(--surface);border:1px solid var(--line)}'
           '.h3-flow i{display:grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--text);color:var(--surface);font-style:normal;font-weight:800;font-size:14px}'
           '.h3-flow b{display:block;margin:10px 0 2px;font-size:18px}.h3-flow span,.h3-pick p{color:var(--muted);line-height:1.55}'
           '.h3-flow li+li::before{content:"→";position:absolute;left:-13px;top:18px;color:var(--accent);font-weight:800;z-index:1}'
           '.h3-pick{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:10px}'
           '.h3-pick li{padding:16px;border-radius:18px;border:1px solid var(--line);background:var(--surface)}.h3-pick h3{margin:0 0 6px;font-size:18px}.h3-pick p{margin:0 0 8px}'
           '.h3-fix a,.h3-pick a,.lt th a,.as-page p.k a{text-decoration:underline;text-underline-offset:3px}.as-page .k{font-family:inherit}'
           '.h3-fix li{margin:0 0 10px;line-height:1.6}.as-page h2{margin-top:38px}.lt td small{display:block;margin-top:3px;color:var(--muted);line-height:1.45}'
           '.h3-lab{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:12px}'
           '.h3-lab li{border:1px solid var(--line);border-radius:18px;overflow:hidden;background:var(--surface)}.h3-lab img{display:block;width:100%;height:auto}'
           '.h3-lab h3{margin:12px 14px 4px;font-size:17px}.h3-lab p{margin:0 14px 10px;line-height:1.55;word-break:keep-all}.h3-lab p+p{color:var(--muted)}'
           '@media(max-width:640px){.h3-flow{grid-template-columns:1fr 1fr}.h3-flow li::before{display:none}}</style>')
    checked = data.get("checked", "")
    lab = "".join(
        f'<li><img src="{root}ai3d/polygon-{k}.webp" width="560" height="480" loading="lazy" alt="{e(n)}: 삼각형 {t:,}개로 만든 원숭이 머리 모델의 와이어프레임">'
        f'<h3>{e(n)}</h3><p><b>삼각형 {t:,}개</b> · GLB {size}<br>' + (f"모양 차이 {d:.2f}%" if d is not None else "비교 기준") + f'</p><p>{e(note)}</p></li>'
        for k, n, t, size, d, note in AI3D_TEST)
    body = ('<article class="as-page"><div class="as-hero"><p class="as-eyebrow">AI 3D 시작하기</p><h1>AI 3D란? 도구 비교와 시작하는 법</h1>'
            '<p class="lead"><b>AI 3D(AI3D)는 글이나 사진을 넣으면 AI가 3D 모델과 텍스처를 만들어 주는 기술과 도구</b>를 말해요. 사진 여러 장으로 실제 공간을 복원하는 '
            '가우시안 스플래팅도 함께 다뤄요. 결과는 몇 분이면 나오지만, 게임이나 실무에 쓰려면 Blender나 3ds Max에서 다듬는 과정이 필요해요.</p></div>'
            + LT_CSS + css
            + '<ol class="h3-flow" aria-label="AI로 3D 모델을 만드는 순서">' + "".join(f'<li><i aria-hidden="true">{n}</i><b>{t}</b><span>{d}</span></li>' for n, t, d in flow) + '</ol>'
            '<h2>무엇을 만들 건가요?</h2><ul class="h3-pick">'
            + "".join(f'<li><h3><span aria-hidden="true">{ic}</span> {t}</h3><p>{d}</p><b>{who}</b></li>' for ic, t, d, who in picks) + '</ul>'
            '<h2>설치 없이 쓰는 웹 서비스 비교</h2>'
            + table(f"{checked} 공식 요금 페이지 확인 · 할인 전 월 결제 가격", ["도구", "무료", "유료", "상업 사용", "내보내기 형식"], web)
            + '<h2>내 PC에서 쓰는 무료 프로그램 비교</h2>'
            + table(f'{lic.get("checked", "")} 라이선스 원문 확인 · NVIDIA 그래픽카드 메모리(VRAM) 기준', ["도구", "필요한 VRAM", "상업 사용", "한국", "라이선스"], loc)
            + f'<p class="k">다른 도구까지 보려면 <a href="{root}ai-setup/license/">AI 3D 라이선스 한눈에</a>를 보세요. 가격과 조건은 바뀔 수 있으니 결제나 상업 사용 전에 공식 페이지를 확인하세요.</p>'
            '<h2>만든 뒤 다듬는 순서</h2><p>AI가 만든 모델은 여기서부터 실무용이 돼요. 필요한 단계만 골라서 하세요.</p><ol class="h3-fix">'
            + "".join(f'<li><b>{t}</b> — {d} ' + " · ".join(ln(i, n) for i, n in ls) + '</li>' for t, d, ls in fixes) + '</ol>'
            '<h2>직접 재 봤어요: 폴리곤을 얼마나 줄여도 될까?</h2>'
            '<p><b>삼각형 42만 개를 8,400개로 98% 줄여도 모양은 거의 그대로였어요.</b> 비슷한 개수라면 모양을 지키는 데는 Decimate가, 면을 고르게 만드는 데는 Remesh가 나았어요.</p>'
            f'<ul class="h3-lab">{lab}</ul>'
            f'<p class="k">{AI3D_TEST_DATE} Blender 4.2.16에서 측정. AI가 만든 모델이 아니라, 촘촘한 AI 결과물과 비슷하게 만든 연습용 원숭이 머리(Suzanne)예요. '
            '모양 차이는 원본 표면의 점들에서 줄인 표면까지 거리를 재서, 99%가 그 안에 드는 값을 모델의 가장 긴 변과 비교한 숫자예요. 텍스처와 UV는 재지 않았어요. 얇은 부분이 많은 모델은 더 빨리 망가질 수 있어요.</p>'
            + ('<h2>영상으로 먼저 보기</h2><div class="tvids">' + "".join(f"<div>{yt_facade(v)}</div>" for v in vids) + '</div>' if vids else "")
            + '<h2>AI 3D 더 보기</h2><nav class="as-quick" aria-label="AI 3D 메뉴">'
            + "".join(f'<a href="{root}{u}"><span aria-hidden="true">{ic}</span><b>{e(t)}</b><small>{e(d)}</small></a>' for u, ic, t, d in more) + '</nav>'
            '<section class="as-faq"><h2>자주 묻는 질문</h2>' + "".join(f'<details><summary>{e(a)}</summary><p>{e(b)}</p></details>' for a, b in faq) + '</section>'
            + '<p class="aiby">🤖 AI 가 공식 페이지를 읽고 정리 · ' + report_button("[3dflowhub] AI 3D 페이지 제보", "틀린 내용 제보") + '</p>'
            + feedback_html() + '</article>')
    ld = jsonld({"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": "AI 3D란? 도구 비교와 시작하는 법", "inLanguage": "ko-KR", "url": url, "dateModified": max(checked, AI3D_TEST_DATE),
         "image": [f"{BASE_URL}/ai3d/polygon-{x[0]}.webp" for x in AI3D_TEST],
         "author": {"@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/"}},
        {"@type": "ItemList", "name": "AI 3D 도구", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": x["name"], "url": x["url"]} for i, x in enumerate(services + local, 1)]},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": a, "acceptedAnswer": {"@type": "Answer", "text": b}} for a, b in faq]}]})
    d = OUT / "ai-3d"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(page(
        f"AI 3D(AI3D)란? 무료·유료 도구 비교와 시작하는 법 - {SITE_TITLE}", body, root, canonical=url, extra_head=ld,
        desc="AI 3D 뜻과 도구 비교. Meshy·Tripo·Rodin·TRELLIS.2·Hunyuan3D의 가격, 무료 범위, 상업 사용, 필요한 그래픽카드를 정리하고, Blender로 폴리곤을 줄여 직접 잰 결과까지 담았어요."), encoding="utf-8")
    return len(services) + len(local)


def build_ai3d_license() -> int:
    """AI 3D 도구 라이선스 한눈에 보기 — 상업 사용·한국 적용·VRAM (content/ai3d_licenses.json, 원문 확인한 것만)."""
    data = core._load_json(core.ROOT / "content" / "ai3d_licenses.json", {})
    items = data.get("items") or []
    if not items:
        return 0
    import guides as _gd
    howto = {}
    for g in visible_guides():
        if str(g.get("doc", "")).startswith("http") and g.get("tool") == "AI 3D":
            howto.setdefault(g["doc"].rstrip("/"), g)
    mark = {"yes": ("가능", "ok"), "limited": ("조건부", "mid"), "no": ("불가", "no"), "check": ("확인 필요", "mid")}
    korea = {"yes": ("적용", "ok"), "no": ("적용 안 됨", "no"), "check": ("확인 필요", "mid")}
    root = "../../"
    rows = ""
    for x in items:
        c, cc = mark.get(x["commercial"], ("?", "mid"))
        k, kc = korea.get(x["korea"], ("?", "mid"))
        g = howto.get(x["url"].rstrip("/"))
        how = f' <a href="{root}{learn_url(g)}">가이드</a>' if g else ""
        rows += (f'<tr><th scope="row"><a href="{e(x["url"])}" target="_blank" rel="noopener">{e(x["name"])}</a>{how}'
                 f'<small>{e(x["kind"])}</small></th><td>{e(x["license"])}</td>'
                 f'<td><span class="lc {cc}">{c}</span></td><td><span class="lc {kc}">{k}</span></td>'
                 f'<td>{e(x["vram"])}</td><td>{e(x.get("note", ""))}</td></tr>')

    faq = [("Hunyuan3D를 한국에서 써도 되나요?", "Tencent Hunyuan 3D 2.1 라이선스 원문에 'EU·영국·대한민국에는 적용되지 않는다'고 적혀 있어요. 이 라이선스로 받는 사용 권리가 한국에는 없다는 뜻이라, 쓰기 전에 원문을 확인하거나 MIT·Apache 도구를 고르는 게 안전해요."),
           ("회사 작업에 마음 편히 쓸 수 있는 건?", "MIT·Apache-2.0 표시(TRELLIS, TripoSR, TripoSG, gsplat, Brush, SuperSplat)는 상업 사용이 허용돼요. 단, 안에서 받는 모델 가중치에 별도 조건이 있는지 함께 보세요."),
           ("Stability AI 모델은 상업용으로 되나요?", "Stability AI Community License는 연 매출 100만 달러 미만인 개인·회사에 상업 사용을 무료로 허용해요. 그 이상이면 별도 계약이 필요해요.")]
    faq_html = '<section class="as-faq"><h2>자주 묻는 질문</h2>' + "".join(f'<details><summary>{e(a)}</summary><p>{e(b)}</p></details>' for a, b in faq) + '</section>'
    ld = jsonld({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": a, "acceptedAnswer": {"@type": "Answer", "text": b}} for a, b in faq]})
    title = "AI 3D 도구 라이선스 한눈에 보기 — 상업 사용·한국 적용·필요한 VRAM"
    body = (f'<article class="as-page"><nav class="crumb"><a href="{root}ai-setup/">AI로 3D 작업 환경 만들기</a> › 라이선스 한눈에 보기</nav>'
            f'<div class="as-hero"><p class="as-eyebrow">AI 3D</p><h1>AI 3D 도구 라이선스 한눈에 보기</h1>'
            '<p class="lead">이미지로 3D, 가우시안 스플래팅, ComfyUI 3D 도구를 <b>상업 사용</b>, <b>한국 적용</b>, <b>필요한 VRAM</b>으로 나란히 비교했어요.</p></div>'
            + LT_CSS + f'<div class="lt-wrap"><table class="lt"><caption class="k">{e(data.get("checked", ""))} 기준 · 각 저장소 LICENSE 원문 확인</caption>'
            '<thead><tr><th scope="col">도구</th><th scope="col">라이선스</th><th scope="col">상업 사용</th><th scope="col">한국</th>'
            f'<th scope="col">VRAM</th><th scope="col">메모</th></tr></thead><tbody>{rows}</tbody></table></div>'
            '<p class="k">법률 자문이 아니에요. 라이선스는 바뀔 수 있으니 쓰기 전에 각 저장소의 원문을 직접 확인하세요. 결과물 권리는 넣은 사진·이미지의 권리도 함께 따져야 해요.</p>'
            + faq_html + feedback_html() + '</article>')
    d = OUT / "ai-setup" / "license"
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(page(
        f"{title} - {SITE_TITLE}", body, root,
        desc="TRELLIS·Hunyuan3D·Stable Fast 3D·TripoSR·VGGT·가우시안 스플래팅 도구의 상업 사용 가능 여부, 한국 적용 여부(Hunyuan3D 한국 제외), 필요한 VRAM을 원문 기준으로 비교.",
        canonical=f"{BASE_URL}/ai-setup/license/", extra_head=ld), encoding="utf-8")
    return len(items)

def build_aisetup() -> int:
    """AI로 3D 작업 환경 만들기 (/ai-setup/ + 분야별 /ai-setup/<분야>/) — 2026-12-09 재설계.
    카드 격자 + 난이도·주의·검색 필터(JS 없어도 전부 보임), 분야 칩은 진짜 링크(검색 노출·뒤로 가기), ItemList·FAQ 구조화 데이터."""
    import aisetup
    import linkcheck
    import guides as _gd
    items = linkcheck.keep(aisetup.load())
    if not items:
        return 0
    howto = {g["doc"].rstrip("/").lower(): g for g in visible_guides() if str(g.get("doc", "")).startswith("http")}
    for x in items:
        x["_g"] = howto.get(x["url"].rstrip("/").lower())
    items.sort(key=lambda x: (not x["_g"], -int(x.get("stars") or 0)))  # 한국어 사용법 있는 것 먼저, 그다음 인기순
    lvl = {"쉬움": "easy", "보통": "mid", "어려움": "hard"}

    def area_of(x):
        return next((pg for pg in AISETUP_PAGES if x["area"].startswith(pg[1])), AISETUP_PAGES[-1])

    def card(x, root):
        owner, name = x["repo"].split("/", 1)
        lv = x.get("level", "")
        g = x["_g"]
        acts = (f'<a class="as-btn pri" href="{root}{learn_url(g)}">한국어 설치·사용법</a>' if g else "") \
            + f'<a class="as-btn" href="{e(x["url"])}" target="_blank" rel="noopener">GitHub에서 보기 ↗</a>'
        q = (name + " " + x.get("what", "") + " " + x.get("need", "")).lower()
        return (f'<li class="as-card" data-lv="{lvl.get(lv, "")}" data-warn="{1 if x.get("risk") else 0}" data-q="{e(q)}">'
                f'<div class="as-top"><h3>{e(name)}</h3><span class="as-own">{e(owner)}</span></div>'
                f'<div class="as-meta"><span class="as-lv {lvl.get(lv, "")}">{e(lv or "난이도 ?")}</span>'
                f'<span>★ {int(x.get("stars") or 0):,}</span><span>{e(x.get("license") or "라이선스 표시 없음")}</span>'
                + ('<span class="as-ko">한국어 가이드</span>' if g else "") + '</div>'
                f'<p class="as-what">{e(x.get("what", ""))}</p>'
                + (f'<p class="as-need"><b>필요한 것</b>{e(x["need"])}</p>' if x.get("need") else "")
                + (f'<p class="as-warn" role="note"><b>주의</b>{e(x["risk"])}</p>' if x.get("risk") else "")
                + f'<div class="as-acts">{acts}</div></li>')

    def chip(href, label, n, on):
        cur = ' aria-current="page"' if on else ""
        return f'<a href="{href}" class="as-chip{" on" if on else ""}"{cur}>{e(label)} <b>{n}</b></a>'

    def chips(cur, root):
        out = chip(f"{root}ai-setup/", "전체", len(items), cur is None)
        for pg in AISETUP_PAGES:
            n = sum(1 for x in items if area_of(x) is pg)
            if n:
                out += chip(f"{root}ai-setup/{pg[0]}/", pg[1], n, cur is pg)
        return f'<nav class="as-chips" aria-label="분야">{out}</nav>'

    tools = ('<div class="as-tools" role="search"><label class="as-search"><span class="sr-only">이름·설명으로 찾기</span>'
             '<input type="search" id="as-q" placeholder="찾기 — 예: 블렌더, 텍스처, RTX" autocomplete="off"></label>'
             '<div class="as-seg" role="group" aria-label="난이도"><button type="button" data-lv="" aria-pressed="true">모든 난이도</button>'
             '<button type="button" data-lv="easy" aria-pressed="false">쉬움</button><button type="button" data-lv="mid" aria-pressed="false">보통</button>'
             '<button type="button" data-lv="hard" aria-pressed="false">어려움</button></div>'
             '<label class="as-tog"><input type="checkbox" id="as-safe"> 주의 없는 것만</label></div>'
             '<p class="as-count" id="as-count" aria-live="polite"></p>')
    js = ('<script>(()=>{const q=document.getElementById("as-q"),s=document.getElementById("as-safe"),c=document.getElementById("as-count"),'
          'cs=[...document.querySelectorAll(".as-card")],bs=[...document.querySelectorAll(".as-seg button")];let lv="";'
          'function f(){const t=q.value.trim().toLowerCase();let n=0;for(const x of cs){const ok=(!lv||x.dataset.lv===lv)&&(!s.checked||x.dataset.warn==="0")&&(!t||x.dataset.q.includes(t));'
          'x.hidden=!ok;n+=ok}for(const sec of document.querySelectorAll(".as-sec"))sec.hidden=!sec.querySelector(".as-card:not([hidden])");'
          'c.textContent=n===cs.length?"":n?n+"개 보는 중":"맞는 자료가 없어요. 조건을 줄여 보세요."}'
          'bs.forEach(b=>b.onclick=()=>{lv=b.dataset.lv;bs.forEach(x=>x.setAttribute("aria-pressed",x===b));f()});q.oninput=f;s.onchange=f})()</script>')

    def ld(xs, url, title):
        return jsonld({"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "url": url, "inLanguage": "ko",
                       "mainEntity": {"@type": "ItemList", "numberOfItems": len(xs), "itemListElement": [
                           {"@type": "ListItem", "position": k, "item": {
                               "@type": "SoftwareSourceCode", "name": x["repo"].split("/")[1], "codeRepository": x["url"],
                               "description": x.get("what", ""), **({"license": x["license"]} if x.get("license") else {})}}
                           for k, x in enumerate(xs, 1)]}})

    start = ('<section class="as-start"><h2>처음이라면 이 순서로</h2><ol class="as-steps">'
             '<li><b>MCP 연결</b><span>지금 쓰는 3D 툴의 MCP를 AI 앱(Claude 등)에 연결하면 “의자 하나 만들어 줘”처럼 말로 시킬 수 있어요.</span></li>'
             '<li><b>스킬 넣기</b><span>AI가 3D 작업을 더 정확히 하도록 작업 요령을 담은 파일이에요. MCP와 같이 쓰면 결과가 좋아져요.</span></li>'
             '<li><b>로컬 AI 3D</b><span>이미지 한 장으로 3D 모델을 만들어요. 대부분 NVIDIA 그래픽카드가 필요하니 “필요한 것”부터 보세요.</span></li></ol>'
             '<p class="k">난이도는 프로그래머가 아닌 3D 작업자 기준이에요. “주의”는 라이선스 원문을 자동으로 읽어 찾은 내용(한국 제외·비상업용·표시 없음)이니, 설치 전에 각 저장소 안내를 꼭 확인하세요. <a href="/ai-setup/license/">주요 AI 3D 도구 라이선스 한눈에 보기 →</a> · <a href="/ai-setup/pipeline-map/">3D 자동화 공정 지도 →</a></p></section>')
    faq = [("MCP가 뭔가요?", "AI 앱이 블렌더·언리얼 같은 프로그램을 직접 조작할 수 있게 이어 주는 연결 방식이에요. 설치하면 말로 모델링·배치를 시킬 수 있어요."),
           ("그래픽카드가 없어도 되나요?", "MCP와 스킬은 일반 PC면 충분해요. 이미지로 3D를 만드는 로컬 AI는 대부분 NVIDIA 그래픽카드(VRAM 8GB 이상)가 필요해요."),
           ("회사 작업에 써도 되나요?", "저장소마다 라이선스가 달라요. 카드의 “주의” 표시(한국 제외·비상업용)를 먼저 보고, 원문 라이선스를 직접 확인하세요.")]
    faq_html = ('<section class="as-faq"><h2>자주 묻는 질문</h2>'
                + "".join(f'<details><summary>{e(a)}</summary><p>{e(b)}</p></details>' for a, b in faq) + '</section>')
    faq_ld = jsonld({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": a, "acceptedAnswer": {"@type": "Answer", "text": b}} for a, b in faq]})

    def answer(xs, pg):
        """AI 검색이 그대로 인용할 답 한 단락 — 기준일·개수·별 많은 순 대표 (2026-12-20 AI 검색 인용 점검)."""
        top = sorted(aisetup.pick(xs, 7), key=lambda x: -x["stars"])  # 툴(검색어)마다 대표 1개씩 — 마야·후디니도 보이게
        names = ", ".join(f'{x["repo"].split("/")[1]}(★{x["stars"]:,}, {x.get("license") or "라이선스 확인"})' for x in top)
        free = sum(1 for x in xs if not x.get("risk"))
        return (f'<p class="as-answer"><b>{datetime.now(timezone(timedelta(hours=9))):%Y년 %m월} 기준</b> {e(pg[2].split(" — ")[0])}은 {len(xs)}개를 정리했어요. '
                f'GitHub 별이 많은 순으로 {e(names)}이에요. 이 중 {free}개는 라이선스 주의 사항이 없어요. '
                '링크와 별 수는 매일 다시 확인해요.</p>')

    d = OUT / "ai-setup"
    d.mkdir(exist_ok=True)
    root = "../"
    secs = ""
    for pg in AISETUP_PAGES:
        xs = [x for x in items if area_of(x) is pg]
        if xs:
            secs += (f'<section class="as-sec"><div class="as-sh"><h2>{e(pg[2].split(" — ")[0])}</h2>'
                     f'<a href="{root}ai-setup/{pg[0]}/">이 분야만 보기 →</a></div>'
                     f'<ul class="as-grid">{"".join(card(x, root) for x in xs)}</ul></section>')
    title = "AI로 3D 작업 환경 만들기 — 블렌더 MCP·스킬·로컬 AI 3D 생성"
    nguide = sum(1 for x in items if x["_g"])
    body = ('<article class="as-page"><div class="as-hero"><p class="as-eyebrow">AI 3D</p><h1>AI로 3D 작업 환경 만들기</h1>'
            '<p class="lead">AI가 블렌더·언리얼을 직접 조작하게 하는 MCP부터 내 PC에서 이미지로 3D를 만드는 로컬 AI까지, 3D 작업에 쓰는 것만 골라 모았어요.</p>'
            f'<ul class="as-stats"><li><b>{len(items)}</b>개 자료</li><li><b>{nguide}</b>개 한국어 가이드</li><li>링크 <b>매일</b> 확인</li></ul></div>'
            f'<nav class="as-quick" aria-label="직접 정리한 비교표"><a href="{root}ai-3d/"><span aria-hidden="true">🧊</span><b>AI 3D 시작하기</b><small>뜻·도구 비교·만드는 순서</small></a><a href="{root}ai-setup/license/"><span aria-hidden="true">⚖️</span><b>AI 3D 라이선스 한눈에</b><small>상업 사용·한국 적용·VRAM</small></a>'
            f'<a href="{root}ai-setup/pipeline-map/"><span aria-hidden="true">🏭</span><b>3D 자동화 공정 지도</b><small>CAD·사진 → 최적화·UV·베이크</small></a></nav>'
            + chips(None, root) + start + tools + secs + faq_html + feedback_html() + '</article>' + js)
    (d / "index.html").write_text(page(
        f"{title} - {SITE_TITLE}", body, root,
        desc="블렌더·언리얼 MCP 연결, Claude 스킬, 로컬 AI 3D 생성(TRELLIS·Hunyuan3D), ComfyUI 3D 워크플로를 분야별·난이도별로 정리. 라이선스 주의(한국 제외·비상업용)까지 표시.",
        canonical=f"{BASE_URL}/ai-setup/", extra_head=ld(items, f"{BASE_URL}/ai-setup/", title) + faq_ld), encoding="utf-8")

    root = "../../"  # 분야별 페이지 — '블렌더 MCP', '이미지로 3D 만들기' 같은 검색어마다 입구
    for pg in AISETUP_PAGES:
        xs = [x for x in items if area_of(x) is pg]
        if not xs:
            continue
        sd = d / pg[0]
        sd.mkdir(exist_ok=True)
        body = (f'<article class="as-page"><nav class="crumb"><a href="{root}ai-setup/">AI로 3D 작업 환경 만들기</a> › {e(pg[1])}</nav>'
                f'<div class="as-hero"><p class="as-eyebrow">AI 3D · {e(pg[1])}</p><h1>{e(pg[2].split(" — ")[0])}</h1><p class="lead">{e(pg[3])}</p></div>'
                + answer(xs, pg) + chips(pg, root) + tools + f'<section class="as-sec"><ul class="as-grid">{"".join(card(x, root) for x in xs)}</ul></section>'
                + start + faq_html + feedback_html() + '</article>' + js)
        (sd / "index.html").write_text(page(
            f"{pg[2]} - {SITE_TITLE}", body, root, desc=pg[3],
            canonical=f"{BASE_URL}/ai-setup/{pg[0]}/", extra_head=ld(xs, f"{BASE_URL}/ai-setup/{pg[0]}/", pg[2]) + faq_ld), encoding="utf-8")
    return len(items)


def build_roadmaps() -> int:
    """도구별 독학 로드맵 (/learn/roadmap/<도구>/) — '3ds Max 독학', '블렌더 기초 순서' 같은 큰 검색어의 입구 (2026-12-07)."""
    import guides as _g
    import roadmaps as _r
    import projects as _p
    cur = core.curation_state()
    by = {g["id"]: g for g in _g.load_all() if cur.get("learn:" + g["id"]) != "hide"}
    pjs = {x["id"]: x for x in _p.load_all()}
    items = _r.load_all()
    for x in items:
        d = OUT / "learn" / "roadmap" / x["id"]
        d.mkdir(parents=True, exist_ok=True)
        root = "../../../"
        weeks = ""
        for i, w in enumerate(x["weeks"], 1):
            rows = "".join(f'<li><a href="{root}{learn_url(by[gid])}">{e(by[gid]["title"])}</a></li>' for gid in w["guide_ids"] if gid in by)
            weeks += (f'<li class="rm-week"><span class="pj-n">{i}</span><div><h2>{e(w["title"])}</h2><p>{e(w["goal"])}</p><ol>{rows}</ol></div></li>')
        proj = "".join(f'<li><a href="{root}projects/{e(pid)}/">{e(pjs[pid]["title"])}</a> — {e(pjs[pid]["goal"])}</li>' for pid in x.get("projects") or [] if pid in pjs)
        sc = _r.SHORTCUTS.get(x["tool"]) or []
        sc_html = ('<h2>꼭 알아야 할 단축키</h2><div class="tblwrap"><table class="params"><thead><tr><th>단축키</th><th>하는 일</th></tr></thead><tbody>'
                   + "".join(f'<tr><th scope="row"><kbd>{e(k)}</kbd></th><td>{e(v)}</td></tr>' for k, v in sc) + "</tbody></table></div>") if sc else ""
        if sc:  # 한 장짜리 단축키 표: 브라우저 인쇄로 PDF 저장 (카페 공지·책상 옆에 붙이기용)
            sd = d / "shortcuts"
            sd.mkdir(exist_ok=True)
            rows2 = "".join(f"<tr><td><kbd>{e(k)}</kbd></td><td>{e(v)}</td></tr>" for k, v in sc)
            (sd / "index.html").write_text(f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(x['tool'])} 기본 단축키 한 장 정리 (PDF 저장) - {SITE_TITLE}</title><link rel="canonical" href="{BASE_URL}/learn/roadmap/{x['id']}/shortcuts/">
<meta name="description" content="{e(x['tool'])} 처음 배울 때 꼭 쓰는 기본 단축키 {len(sc)}개를 한 장으로. 인쇄하거나 PDF로 저장하세요.">
<style>body{{font-family:'Pretendard','Malgun Gothic',sans-serif;max-width:720px;margin:32px auto;padding:0 20px;color:#111}}h1{{font-size:26px;margin:0 0 4px}}p{{color:#555;margin:0 0 18px}}
table{{width:100%;border-collapse:collapse;font-size:16px}}td{{padding:10px 12px;border-bottom:1px solid #ddd}}td:first-child{{width:38%}}
kbd{{font:700 15px/1 Consolas,monospace;padding:5px 8px;border:1px solid #bbb;border-radius:6px;background:#f4f4f4}}
.bar{{display:flex;gap:10px;margin:0 0 20px}}.bar a,.bar button{{min-height:44px;padding:0 18px;border-radius:99px;border:1px solid #111;background:#111;color:#fff;font:700 15px sans-serif;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center}}
.bar a{{background:#fff;color:#111}}footer{{margin-top:18px;font-size:13px;color:#777}}@media print{{.bar{{display:none}}body{{margin:0}}}}</style></head><body>
<div class="bar"><button onclick="print()">인쇄 / PDF로 저장</button><a href="../">← {e(x['tool'])} 독학 로드맵</a></div>
<h1>{e(x['tool'])} 기본 단축키</h1><p>처음 4주 동안 손에 익혀야 할 {len(sc)}개 (기본 설정 기준)</p>
<table>{rows2}</table><footer>3dflowhub.kr/learn/roadmap/{x['id']}/ — 무료 기초 가이드·독학 로드맵</footer></body></html>""", encoding="utf-8")
            sc_html += f'<p><a class="rm-cta" href="shortcuts/">단축키 한 장으로 받기 (인쇄·PDF) →</a></p>'
        faq = "".join(f"<details><summary>{e(f['q'])}</summary><p>{e(f['a'])}</p></details>" for f in x.get("faq") or [])
        ld = [{"@context": "https://schema.org", "@type": "Course", "name": f"{x['tool']} 독학 로드맵 (4주)", "description": x["intro"],
               "inLanguage": "ko", "provider": {"@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/"}}]
        if x.get("faq"):
            ld.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}} for f in x["faq"]]})
        body = (f'<article class="doc guide kind-roadmap"{tool_attr(x["tool"])}><p class="crumb"><a href="{root}learn/">기초 가이드</a> › '
                f'<a href="{root}{learn_tool_url(x["tool"])}">{e(x["tool"])}</a> › 독학 로드맵</p>'
                f'<h1>{e(x["tool"])} 독학 로드맵 — 4주 기초 순서</h1><p class="lead">{e(x["intro"])}</p>'
                f'<ol class="rm-weeks">{weeks}</ol>'
                + (f'<h2>배운 걸로 만들어 보기</h2><ul>{proj}</ul>' if proj else "") + sc_html
                + (f'<h2>자주 묻는 질문</h2>{faq}' if faq else "") + feedback_html()
                + f'<p class="crumb"><a href="{root}{learn_tool_url(x["tool"])}">← {e(x["tool"])} 기초 가이드 전체</a></p></article>')
        (d / "index.html").write_text(page(
            f"{x['tool']} 독학 로드맵 — 4주 기초 순서·단축키 - {SITE_TITLE}", body, root,
            desc=f"{x['tool']} 독학 순서: 4주 동안 무엇을 배울지 주차별로. {x['intro'][:90]}",
            canonical=f"{BASE_URL}/learn/roadmap/{x['id']}/",
            extra_head="".join(f'<script type="application/ld+json">{json.dumps(j, ensure_ascii=False)}</script>' for j in ld)), encoding="utf-8")
    return len(items)


def build_projects() -> int:
    """따라 만들기 (/projects/) — 가이드 4~6개를 엮어 결과물 하나. 단계마다 그 가이드로 바로 감 (2026-12-06)."""
    import guides as _g
    import projects as _p
    items = _p.load_all()
    by = {g["id"]: g for g in _g.load_all()}
    (OUT / "projects").mkdir(exist_ok=True)
    for x in items:
        d = OUT / "projects" / x["id"]
        d.mkdir(parents=True, exist_ok=True)
        root = "../../"
        steps = []
        for i, st in enumerate(x["steps"], 1):
            g = by.get(st["guide_id"])
            if not g:
                continue
            v = (g.get("videos") or [None])[0]
            th = (f'<img src="https://i.ytimg.com/vi/{e(v["id"])}/mqdefault.jpg" alt="" loading="lazy">' if v
                  else '<span class="gl-ph" aria-hidden="true"></span>')
            steps.append(f'<li class="pj-step"><span class="pj-n">{i}</span><div class="pj-b"><p class="pj-do">{e(st["do"])}</p>'
                         f'<a class="pj-g" href="{root}{learn_url(g)}">{th}<span><b>{e(g["title"])}</b>'
                         f'<small>가이드 보기 · {e(g.get("group", ""))}</small></span></a></div></li>')
        finish = "".join(f"<li>{e(t)}</li>" for t in x.get("finish") or [])
        ld = {"@context": "https://schema.org", "@type": "HowTo", "name": x["title"], "description": x["goal"], "inLanguage": "ko",
              **({"totalTime": f"PT{x['minutes']}M"} if x.get("minutes") else {}),
              "step": [{"@type": "HowToStep", "position": i + 1, "text": st["do"]} for i, st in enumerate(x["steps"])]}
        body = (f'<article class="doc guide kind-project"{tool_attr(x["tool"])}><p class="crumb"><a href="{root}projects/">따라 만들기</a> › {e(x["tool"])}</p>'
                f'<h1>{e(x["title"])}</h1>'
                f'<p class="pj-meta"><span>{e(x["tool"])}</span><span>{e(x.get("level", "입문"))}</span>'
                + (f'<span>약 {x["minutes"]}분</span>' if x.get("minutes") else "") + f'<span>{len(steps)}단계</span></p>'
                f'<p class="lead">{e(x["goal"])}</p><ol class="pj-steps">{"".join(steps)}</ol>'
                + (f'<h2>마무리</h2><ul>{finish}</ul>' if finish else "")
                + feedback_html() + f'<p class="crumb"><a href="{root}projects/">← 따라 만들기 전체</a> · <a href="{root}{learn_tool_url(x["tool"])}">{e(x["tool"])} 기초 가이드</a></p></article>')
        (d / "index.html").write_text(page(f"{x['title']} — {x['tool']} 따라 만들기 - {SITE_TITLE}", body, root, desc=x["goal"],
                                           canonical=f"{BASE_URL}/projects/{x['id']}/",
                                           extra_head=f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'),
                                      encoding="utf-8")
    cards = "".join(
        f'<a class="lt-tile pj-card" href="{x["id"]}/" style="--tool:{TOOL_COLORS.get(x["tool"], "#5E5E66")}"><span class="lt-b"><b>{e(x["title"])}</b>'
        f'<span class="n">{len(x["steps"])}단계</span><span class="lt-g">{e(x["tool"])} · {e(x.get("level", ""))}'
        + (f' · 약 {x["minutes"]}분' if x.get("minutes") else "") + f'</span><span class="lt-g">{e(x["goal"])}</span></span></a>' for x in items)
    (OUT / "projects" / "index.html").write_text(page(
        f"따라 만들기 — 결과물 하나 완성하는 3D 코스 - {SITE_TITLE}",
        '<div class="doc"><h1>따라 만들기</h1><p class="desc">기능 하나씩 배운 걸 엮어서 <b>결과물 하나</b>를 완성해 보세요. '
        '단계마다 해당 기초 가이드로 바로 이어져요. 완성작은 <a href="https://cafe.naver.com/3dmaxs" target="_blank" rel="noopener">네이버 카페</a>에 자랑해 주세요.</p></div>'
        + (f'<div class="lt-grid">{cards}</div>' if items else "<p>첫 프로젝트를 준비 중이에요.</p>"), "../",
        desc="3ds Max·Blender 기초 가이드를 엮어 의자·컵 같은 결과물을 완성하는 따라 만들기 코스"), encoding="utf-8")
    return len(items)


def visible_compares() -> list[dict]:
    """보이는 툴 비교: 원문 확인된 가이드와 대조해 맞거나(compare.verified) 검색 노출이 있는 것만. 나머지는 파일만 남김."""
    import compare as _cmp
    idx, srch = _cmp.grounded_index(visible_guides()), _searched()
    return [x for x in _cmp.load_all() if _cmp.verified(x, idx) or f"{BASE_URL}/compare/{x['id']}/" in srch]


def build_compare() -> int:
    """주제별 툴 비교 (/compare/) — 같은 작업을 툴마다 어디서·어떻게. 만든 페이지 수 반환."""
    import compare as _cmp
    items = sorted(visible_compares(), key=lambda x: x["title"])
    (OUT / "compare").mkdir(exist_ok=True)
    ul = lambda xs: "".join(f"<li>{e(x)}</li>" for x in xs)  # noqa: E731
    searched = searched_urls()
    for x in items:
        d = OUT / "compare" / x["id"]
        d.mkdir(parents=True, exist_ok=True)
        root, url = "../../", f"{BASE_URL}/compare/{x['id']}/"
        tools = ", ".join(r["tool"] for r in x["rows"])
        rows = "".join(f'<tr><th scope="row">{e(r["tool"])}</th><td><code>{e(r.get("where", ""))}</code></td>'
                       f'<td>{e(r.get("how", ""))}</td><td>{e(r.get("strength", ""))}</td><td>{e(r.get("limit", ""))}</td></tr>'
                       for r in x["rows"])
        picks = "".join(f'<li><b>{e(p["case"])}</b> → {e(p.get("tool", ""))} — {e(p.get("why", ""))}</li>' for p in x["pick"])
        ld = {"@context": "https://schema.org", "@type": "TechArticle", "headline": f"{x['title']} 툴별 비교"[:110],
              "description": x["summary"][:300], "inLanguage": "ko-KR", "url": url, "about": tools,
              "datePublished": iso_tz(x.get("at", "")), "dateModified": iso_tz(x.get("at", "")),
              "author": {"@type": "Organization", "name": SITE_TITLE, "url": BASE_URL + "/"}}
        chips = "".join(f'<span class="tchip" style="--tool:{TOOL_COLORS.get(r["tool"], "#5E5E66")}">{e(r["tool"])}</span>' for r in x["rows"])
        body = (f'<article class="doc guide kind-compare"><p class="crumb"><a href="{root}compare/">툴 비교</a></p><div class="tchips">{chips}</div>'
                f'<h1>{e(x["title"])} — 툴별 비교</h1>'
                f'<p class="aiby">🤖 AI 가 정리 · 비교 툴: {e(tools)} · 작성 {e(x.get("at", "")[:10])} · '
                + report_button("[3dflowhub] 툴 비교 제보: " + x["title"][:40], "틀린 내용 제보") + '</p>'
                f'<p class="lead">{e(x["summary"])}</p>' + updates_html(x)
                + ('<h2>🎬 툴마다 영상으로 보기</h2><div class="tvids">' + "".join(
                    f'<div><h3>{e(r["tool"])}</h3>{yt_facade(r["video"])}</div>' for r in x["rows"] if r.get("video")) + "</div>"
                   if any(r.get("video") for r in x["rows"]) else "")
                + '<h2>툴마다 어디서·어떻게</h2><div class="tblwrap"><table class="params"><thead><tr><th>툴</th><th>메뉴·기능</th>'
                f'<th>방법</th><th>장점</th><th>한계</th></tr></thead><tbody>{rows}</tbody></table></div>'
                + (f"<h2>상황별 추천</h2><ul>{picks}</ul>" if picks else "")
                + (f'<h2>툴 사이에서 넘길 때</h2><ul>{ul(x["handoff"])}</ul>' if x["handoff"] else "")
                + (f'<h2>이렇게 응용하기</h2><ul>{ul(x["apply"])}</ul>' if x["apply"] else "")
                + (f'<h2>자주 하는 실수</h2><ul class="warn">{ul(x["pitfalls"])}</ul>' if x["pitfalls"] else "")
                + feedback_html()
                + f'<p class="crumb"><a href="{root}compare/">← 툴 비교 전체</a> · <a href="{root}learn/">기초 가이드</a> · '
                  f'<a href="{root}fix/">오류 해결</a></p></article>')
        (d / "index.html").write_text(page(
            f"{x['title']} 툴별 비교 ({'·'.join(r['tool'].split(' (')[0] for r in x['rows'][:5])}) - {SITE_TITLE}", body, root,
            desc=x["summary"], canonical=url,
            extra_head=f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>'
            + ("" if url in searched else '<meta name="robots" content="noindex,follow">')), encoding="utf-8")  # 검증 장치 없음 → 검색 노출 있는 것만 색인
    idx = "<ul>" + "".join(f'<li><a href="{x["id"]}/">{e(x["title"])}</a> <span class="crumb">{e(x["summary"][:60])}…</span></li>'
                           for x in items) + "</ul>" if items else "<p>준비 중입니다. 매일 몇 개씩 추가됩니다.</p>"
    (OUT / "compare" / "index.html").write_text(page(
        f"3D 툴 비교 — 작업별로 Blender·3ds Max·Maya·Houdini·Unreal - {SITE_TITLE}",
        '<div class="doc"><h1>⚖️ 툴 비교</h1><p class="desc">최적화·UV·베이크·리깅·내보내기 같은 같은 작업을 툴마다 어디서, '
        '어떻게 하는지 한 장으로 비교합니다. 상황별 추천과 툴 사이에서 넘길 때 주의점까지 함께 정리했습니다.</p>'
        f'{idx}</div>', "../", canonical=f"{BASE_URL}/compare/", desc="3D 작업별 Blender·3ds Max·Maya·Houdini·Unreal 비교"),
        encoding="utf-8")
    return len(items)


def build_assets() -> int:
    """무료 에셋 모음 (/assets/) — 새 무료 텍스처·재질·HDRI·3D 모델을 종류별 카드로. 받기는 원래 사이트에서."""
    import assets as _assets
    import linkcheck
    items = linkcheck.keep(_assets.load())
    d = OUT / "assets"
    d.mkdir(exist_ok=True)
    if not items:
        (d / "index.html").write_text(page(f"무료 텍스처·HDRI 모음 - {SITE_TITLE}", '<div class="doc"><h1>무료 에셋 모음</h1>'
                                           '<p>준비 중입니다.</p></div>', "../"), encoding="utf-8")
        return 0
    secs = ""
    for kind, label in (("texture", "🧱 텍스처·재질"), ("hdri", "🌅 HDRI 환경맵"), ("model", "🪑 3D 모델")):
        xs = sorted([x for x in items if x["type"] == kind], key=lambda x: not x.get("image"))[:60]  # 미리보기 있는 것 먼저
        if not xs:
            continue
        cards = "".join(
            f'<a class="asset" href="{e(x["url"])}" target="_blank" rel="noopener">'
            + (f'<img src="{e(x["image"])}" alt="" loading="lazy" width="256" height="256">' if x.get("image")
               else '<span class="ph" aria-hidden="true">🧱</span>')
            + f'<b>{e(x["title"])}</b><small>{e(x["source"])} · {e(x["license"])}'
            + (f' · {e(x["date"])}' if x.get("date") else "") + '</small></a>' for x in xs)
        secs += f'<h2 class="sec" id="{kind}">{label} <small>{len(xs)}</small></h2><div class="assets">{cards}</div>'
    srcs = sorted({x["source"] for x in items})
    body = ('<div class="doc"><h1>🎁 무료 텍스처·재질·HDRI 모음</h1>'
            '<p class="desc">상업적으로도 쓸 수 있는 무료 에셋 사이트에 <b>새로 올라온 것</b>을 매일 모아 둡니다. '
            '카드를 누르면 원래 사이트에서 받을 수 있어요. 라이선스는 카드마다 표시된 출처 기준입니다.</p>'
            '<p class="quick"><a class="btn ghost" href="#texture">텍스처·재질</a><a class="btn ghost" href="#hdri">HDRI</a>'
            '<a class="btn ghost" href="#model">3D 모델</a></p></div>' + secs
            + f'<p class="crumb">출처: {e(" · ".join(srcs))} — 이미지는 각 출처의 미리보기입니다.</p>')
    (d / "index.html").write_text(page(f"무료 텍스처·재질·HDRI 모음 (매일 업데이트) - {SITE_TITLE}", body, "../",
                                       desc="Poly Haven·ambientCG 등 무료 PBR 텍스처·HDRI·3D 모델 새 소식을 매일 모아 둔 페이지",
                                       canonical=f"{BASE_URL}/assets/"), encoding="utf-8")
    return len(items)

def archived(p: dict, views: dict, days: int) -> bool:
    """오래된 소식 중 아무도 안 보고(방문 0) 빈약한 글은 사이트에서 내림 — 데이터는 저장소에 그대로 (Pages 1GB 한도 대비).
    에디터 추천 글은 유지. 기초 가이드·오류 해결·툴 비교 같은 오래 보는 콘텐츠는 해당 없음."""
    if p.get("pick"):
        return False
    seen = views.get(p["id"], {}).get("views")
    cfg = core.load_config()
    # 애드센스 '가치 낮은 콘텐츠' 거절(2026-11-30) 대응 — 아무도 안 본 요약 소식은 짧게만 보여 주고 사이트에서 내림(데이터는 보관):
    # 얇은 글은 thin_keep_days(7일), 나머지 요약 소식은 news_keep_days(30일). 본 사람이 있거나 에디터 추천이면 유지.
    keep = int(cfg.get("thin_keep_days", days)) if is_thin(p) else int(cfg.get("news_keep_days", days))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=min(days, keep))).isoformat()
    return (p.get("collected_at") or "") < cutoff and not seen


def build() -> dict:
    posts = load_posts()
    try:  # 보관 기간(기본 365일)은 품질 성적표가 사이트 용량을 보고 조절
        import scorecard
        keep_days = scorecard.knob("archive_days")
    except Exception:  # noqa: BLE001
        keep_days = 365
    views = (core._load_json(core.ROOT / "memory" / "performance.json", {}).get("pages") or {}).get("posts", {})
    posts = [p for p in posts if not archived(p, views, keep_days)]
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "assets").mkdir(parents=True)
    (OUT / "assets" / "style.css").write_text(themed_css(CSS), encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    static = ROOT / "static"  # 검색엔진 소유확인 파일 등 그대로 복사 (예: Google Search Console html)
    if static.exists():
        shutil.copytree(static, OUT, dirs_exist_ok=True)

    by_dom: dict[str, list] = defaultdict(list)
    by_cat: dict[tuple, list] = defaultdict(list)
    for p in posts:
        by_dom[p["domain"]].append(p)
        by_cat[(p["domain"], p.get("category") or "기타")].append(p)
    assign_slugs(by_cat.keys())

    # 홈: 히어로 → 많이 본 글 → 이번 주 요약 → 분야 → 최신 글 카드 → 전체 목록
    weeks = sorted({w for w in (iso_week(p) for p in posts) if w}, reverse=True)
    tools_n = len({(d, c) for (d, c) in by_cat})
    tiles = []
    for d in board_domains():
        cats = sorted({c for (dd, c) in by_cat if dd == d}, key=lambda c: -len(by_cat[(d, c)]))
        lis = "".join(f'<li><a href="{{ROOT}}{cat_url(d, c)}">{e(c)}</a><span class="n">{len(by_cat[(d, c)])}</span></li>'
                      for c in cats[:8])
        tiles.append(f'<div class="box"><h3><span aria-hidden="true">{e(DOMAIN_ICON[d])}</span> '
                     f'<a href="{{ROOT}}{cat_url(d)}">{e(d)}</a><small class="n">{len(by_dom[d])}</small></h3>'
                     f'<ul>{lis or "<li>준비 중</li>"}</ul>'
                     f'<a class="more" href="{{ROOT}}{cat_url(d)}">게시판 전체 →</a></div>')
    picks = [p for p in posts if p.get("pick")]
    import guides as _guides
    gstate = core.curation_state()  # 현황판 '기초 가이드 검토': 숨김은 제외, 검토 완료는 표시
    learn_guides = [g for g in _guides.load_all() if gstate.get("learn:" + g["id"]) != "hide"]
    tip_map = core.tips()
    for g in learn_guides:
        g["reviewed"] = gstate.get("learn:" + g["id"]) == "ok"
        g["tip"] = tip_map.get("learn:" + g["id"]) or g.get("tip", "")  # 현황판에서 쓴 팁이 우선, 없으면 가이드에 적힌 운영자 팁
    roundups = load_roundups(posts)
    guide_sec = (f'<h2 class="sec">도구별 정리 <a href="{{ROOT}}guide/">전체 보기 →</a></h2><div class="rank">'
                 + "".join(f'<a href="{{ROOT}}{guide_url(r["domain"], r["tool"])}"><span><span class="t">{e(r["title"])}</span>'
                           f'<br><span class="k">{e(r["domain"])} › {e(r["tool"])}</span></span></a>' for r in roundups[:6])
                 + "</div>") if roundups else ""
    pop = popular(posts, 8)
    rank = "".join(f'<a href="{{ROOT}}p/{p["id"]}.html"><span><span class="t">{e(p["title_ko"])}</span><br>'
                   f'<span class="k">{e(p["domain"])} › {e(p.get("category") or "")}</span></span></a>' for p in pop)
    latest = "".join(card(p, "{ROOT}") for p in posts[:5])
    week_card = ""
    if weeks:
        wk = [p for p in posts if iso_week(p) == weeks[0]]
        week_card = (f'<h2 class="sec">이번 주 요약 <a href="{{ROOT}}weekly/{weeks[0]}/">전체 보기 →</a></h2>'
                     f'<div class="cards">{"".join(card(p, "{ROOT}") for p in popular(wk, 3, days=10))}</div>')
    by_tool: dict[str, list] = defaultdict(list)
    for g in learn_guides:
        by_tool[g["tool"]].append(g)
    def learn_tile(t: str, gs: list[dict]) -> str:
        """홈 '도구별 기초 배우기' 상자: 대표 영상 썸네일(▶) + 가이드마다 작은 썸네일 — 글보다 영상을 선호하는 독자용."""
        lead = next((g for g in gs if g.get("videos")), gs[0])
        lv = (lead.get("videos") or [None])[0]
        hero = (f'<a class="lt-hero" href="{{ROOT}}{learn_url(lead)}" aria-label="{e(lead["title"])} 영상 가이드">'
                f'<img src="https://i.ytimg.com/vi/{e(lv["id"])}/mqdefault.jpg" alt="" loading="lazy">'
                f'<span class="lt-play" aria-hidden="true">▶</span><span class="lt-cap">{e(lead["title"].split(" — ")[0])}</span></a>'
                if lv else "")
        rows = "".join([
            f'<li><a href="{{ROOT}}{learn_url(g)}">'
            + (f'<img class="lt-th" src="https://i.ytimg.com/vi/{e(g["videos"][0]["id"])}/default.jpg" alt="" loading="lazy">'
               if g.get("videos") else '<span class="lt-th lt-ph" aria-hidden="true">📚</span>')
            + f'<span class="lt-t">{e(g["title"].split(" — ")[0])}</span>'
            + ('<span class="lt-v" title="영상 포함" aria-label="영상 포함">▶ 영상</span>' if g.get("videos") else "") + '</a></li>'
            for g in gs if g is not lead][:4])
        return (f'<div class="box lt"><h3><span aria-hidden="true">📚</span> <a href="{{ROOT}}{learn_tool_url(t)}">{e(t)}</a>'
                f'<small class="n">{len(gs)}</small></h3>{hero}<ul class="lt-list">{rows}</ul>'
                f'<a class="more" href="{{ROOT}}{learn_url(gs[0])}">처음부터 배우기 →</a></div>')

    learn_tiles = "".join(learn_tile(t, gs) for t, gs in list(by_tool.items())[:6])  # 홈은 6개만 (15개면 3천px — 나머지는 전체 보기)
    import events as _ev  # 홈: 마감 임박 공모전·게임 잼 4개
    ev_cards = "".join(event_card(x, "{ROOT}") for x in _ev.load_all()[:4])
    # 인기 기초 가이드: 실제 조회수(방문 통계) 상위 → 없으면 영상 있는 최신 가이드
    views = (core._load_json(core.ROOT / "memory" / "performance.json", {}).get("pages") or {}).get("learn") or {}
    by_id = {g["id"]: g for g in learn_guides}
    hot = [by_id[i] for i, _ in sorted(views.items(), key=lambda kv: -int((kv[1] or {}).get("views", 0))) if i in by_id][:6]
    hot += [g for g in sorted(learn_guides, key=lambda g: g.get("at", ""), reverse=True)
            if g.get("videos") and g not in hot][:6 - len(hot)]
    hot_html = "".join(guide_card(g, "{ROOT}") for g in hot)
    pics = [p for p in posts if (p.get("media") or {}).get("image")][:120]
    wall = pics[:5]  # 80.lv 처럼: 큰 그림 하나 + 작은 그림 넷 (2×2 + 4칸이 빈틈 없이 맞음), 제목은 그림 위에
    wall_html = "".join(
        f'<a class="wall-item{" big" if i == 0 else ""}" href="{{ROOT}}p/{e(p["id"])}.html">'
        f'<img src="{e(p["media"]["image"])}" alt="" loading="{"eager" if i < 3 else "lazy"}" referrerpolicy="no-referrer">'
        f'<span class="wall-cap"><small>{e(p.get("category") or p["domain"])}</small>{e(p["title_ko"])}</span></a>'
        for i, p in enumerate(wall))
    # 첫 화면 뒤 그림: 논문 표·그래프는 빼고 보기 좋은 것부터 (작품·제작 사례 → 일반 그림 → 유튜브 썸네일)
    used = {p["id"] for p in wall}
    pool = [p for p in pics if p["id"] not in used and "arxiv.org" not in p["media"]["image"]
            and p.get("topic") != "연구·논문"]
    pool.sort(key=lambda p: (p.get("topic") != "작품·제작 사례", "ytimg.com" in p["media"]["image"]))
    pool = pool[:40]
    mosaic = "".join(f'<img src="{e(p["media"]["image"])}" alt="" loading="lazy" referrerpolicy="no-referrer">'
                     for p in pool[:24])
    mosaic_pool = json.dumps([p["media"]["image"] for p in pool], ensure_ascii=False)
    # 홈 v2 — 위에서 아래로 '브리핑 → 실무 인덱스 → 레이더 → 그림' 순으로 밀도가 높아짐 (거대 히어로·이모지·3열 카드 반복 없음)
    shown = {p["id"] for p in posts[:5]}  # '지금 3D 소식'에 이미 나온 글은 반복하지 않음
    feat_main = next((p for p in posts[5:40] if (p.get("media") or {}).get("image") and p.get("summary")), None)
    side = [p for p in (popular([p for p in posts if iso_week(p) == weeks[0]], 12, days=10) if weeks else posts[5:11])
            if p["id"] not in shown and (not feat_main or p["id"] != feat_main["id"])][:5]
    feat_html = ""
    if feat_main:
        feat_html = (
            f'<section class="feat" aria-label="이번 주 핵심"><a class="fmain" href="{{ROOT}}p/{e(feat_main["id"])}.html">'
            f'<img src="{e(feat_main["media"]["image"])}" alt="" loading="eager" referrerpolicy="no-referrer">'
            f'<span class="fk">{e(feat_main.get("category") or feat_main["domain"])} · {kst_date(feat_main.get("collected_at") or "")}</span>'
            f'<span class="ft">{e(feat_main["title_ko"])}</span><p class="fs">{e(feat_main.get("summary") or "")}</p></a>'
            f'<div><ol>' + "".join(
                f'<li><a href="{{ROOT}}p/{e(p["id"])}.html"><span class="k">{e(p.get("category") or p["domain"])}</span>'
                f'<span class="t">{e(p["title_ko"])}</span></a></li>' for p in side)
            + (f'</ol><p style="margin:12px 0 0;font-size:14px"><a href="{{ROOT}}weekly/{weeks[0]}/">이번 주 요약 전체 →</a></p>' if weeks else "</ol>")
            + '</div></section>')

    def _ev_row(x: dict) -> str:
        try:
            left = (datetime.fromisoformat(x["deadline"]).date() - datetime.now(timezone(timedelta(hours=9))).date()).days
        except ValueError:
            left = None
        d = "오늘" if left == 0 else (f"D-{left}" if left is not None and left > 0 else "")
        return (f'<li><a href="{e(x["url"])}" target="_blank" rel="noopener"><span class="t">{e(x["title"])}</span>'
                f'<span class="d{" hot" if left is not None and left <= 7 else ""}">{d}</span>'
                f'<span class="k">{e(x["kind"])}{" · " + e(x["host"]) if x.get("host") else ""}</span></a></li>')
    _seen_ev, _evs = set(), []
    for x in _ev.load_all():  # 같은 공모전이 여러 출처에서 들어와 두 번 보이던 것 제거
        k = re.sub(r"\W+", "", x.get("title", "")).lower()
        if k and k not in _seen_ev:
            _seen_ev.add(k)
            _evs.append(x)
    ev_rows = "".join(_ev_row(x) for x in _evs[:6])
    # 레이더: 최신순이되 한 분야(예: 가우시안 스플래팅)가 다 차지하지 않게 분야당 2개까지
    radar, _per = [], {}
    for p in posts:
        if not (p["domain"] == "AI 3D" or (p.get("topic") or "").startswith("AI")):
            continue
        c = p.get("category") or p["domain"]
        if _per.get(c, 0) < 2:
            _per[c] = _per.get(c, 0) + 1
            radar.append(p)
        if len(radar) >= 6:
            break
    radar_rows = "".join(
        f'<li><a href="{{ROOT}}p/{e(p["id"])}.html"><span class="t">{e(p["title_ko"])}</span>'
        f'<span class="d">{kst_date(p.get("collected_at") or "")[5:]}</span>'
        f'<span class="k">{e(p.get("category") or p["domain"])}</span></a></li>' for p in radar)
    split_html = ""
    if ev_rows or radar_rows:
        split_html = ('<div class="split">'
                      + (f'<section><h2 class="sec">AI 3D 레이더 <a href="{{ROOT}}radar/">전체 →</a></h2><ul class="dlist">{radar_rows}</ul></section>' if radar_rows else "")
                      + (f'<section><h2 class="sec">마감 임박 공모전·게임 잼 <a href="{{ROOT}}events/">전체 →</a></h2><ul class="dlist">{ev_rows}</ul></section>' if ev_rows else "")
                      + '</div>')
    home_head = (
        f'<section class="bento" aria-label="3dflowhub 한눈에">'
        f'<div class="b-intro"><span class="b-lab">AI × 3D · 매일 갱신</span><h1>AI로 3D 작업하기,<br>기초 툴부터 최신 AI까지</h1>'
        f'<p>3D 생성 AI·MCP·가우시안 스플래팅 소식과 AI로 3D 작업 환경을 만드는 법을 매일 한국어로. 결과물을 다듬는 3ds Max·Blender·Houdini·언리얼 기초도 영상과 따라 하기로 익혀요.</p>'
        f'<p class="actions"><a class="btn primary" href="{{ROOT}}ai-setup/">AI 3D 작업 환경 만들기 <span class="arr" aria-hidden="true">↗</span></a> '
        f'<a class="btn ghost" href="{{ROOT}}learn/">기초 가이드</a></p></div>'
        f'<a class="b-stat" href="{{ROOT}}learn/"><b data-count="{len(learn_guides)}">{len(learn_guides)}</b><span>기초 가이드</span><i aria-hidden="true">↗</i></a>'
        f'<a class="b-stat" href="{{ROOT}}weekly/"><b data-count="{len(posts)}">{len(posts)}</b><span>최근 소식</span><i aria-hidden="true">↗</i></a>'
        f'<a class="b-tile" href="{{ROOT}}fix/"><span class="b-lab">문제 해결</span><b>오류 해결</b><i aria-hidden="true">↗</i></a>'
        f'<a class="b-tile" href="{{ROOT}}changes/"><span class="b-lab">업데이트</span><b>버전별 바뀐 점</b><i aria-hidden="true">↗</i></a>'
        f'<a class="b-tile dark" href="{{ROOT}}ai-setup/"><span class="b-lab">AI 3D · 매일 갱신</span><b>AI로 3D 작업 환경 만들기</b>'
        f'<small>블렌더·언리얼 MCP · 로컬 AI 3D 생성 · AI로 만든 작품</small><i aria-hidden="true">↗</i></a>'
        f'<a class="b-tile" href="{{ROOT}}assets/"><span class="b-lab">무료</span><b>텍스처·HDRI</b><i aria-hidden="true">↗</i></a>'
        f'<a class="b-tile" href="{{ROOT}}events/"><span class="b-lab">일정</span><b>공모전·게임 잼</b><i aria-hidden="true">↗</i></a>'
        f'</section>'
        # 12/20 애드센스 재신청 전: 홈 첫 화면은 직접 정리한 비교·모음과 가이드 → 소식(요약, 검색 제외)은 그 아래
        + '<h2 class="sec">직접 정리한 비교·모음 <a href="{ROOT}ai-setup/">전체 보기 →</a></h2><div class="links">'
        + "".join(f'<a href="{{ROOT}}ai-setup/{k}/"><b>{e(t.split(" — ")[0])}</b><span>{e(dsc[:60])}</span></a>' for k, _, t, dsc in AISETUP_PAGES[:4])
        + '<a href="{ROOT}ai-3d/"><b>AI 3D란? 도구 비교</b><span>웹 서비스·무료 프로그램 비교와 만드는 순서</span></a>'
        + '<a href="{ROOT}ai-setup/license/"><b>AI 3D 라이선스 한눈에</b><span>상업 사용·한국 적용·필요한 VRAM 비교표</span></a>'
        + '<a href="{ROOT}ai-setup/pipeline-map/"><b>3D 자동화 공정 지도</b><span>CAD·사진·스캔에서 게임용 3D까지 단계별 도구</span></a>'
        + ('<a href="{ROOT}compare/"><b>작업별 툴 비교</b><span>같은 작업을 툴마다 어디서·어떻게</span></a>' if visible_compares() else "")
        + '<a href="{ROOT}radar/"><b>AI 3D 레이더</b><span>허깅페이스·GitHub·Civitai·Kaggle 의 3D 생성 AI, 상업 사용 여부</span></a></div>'
        + (f'<h2 class="sec">도구별 기초 배우기 <a href="{{ROOT}}learn/">전체 보기 →</a></h2><div class="grid">{learn_tiles}</div>'
           if learn_tiles else "")
        + feat_html
        + split_html
        + f'<h2 class="sec">지금 3D 소식 <a href="#all">전체 글 ↓</a></h2><div class="cards lead-grid">{latest}</div>'
        + (f'<h2 class="sec">지금 눈에 띄는 작업</h2><div class="wall">{wall_html}</div>' if len(wall) >= 5 else "")
        + f'<h2 class="sec">분야별 소식 게시판</h2><div class="grid">{"".join(tiles)}</div>'
        + guide_sec
        + f'<h2 class="sec">많이 본 글</h2><div class="rank">{rank}</div>'
        f'<h2 class="sec">사이트 안내</h2><div class="links">'
        f'<a href="{{ROOT}}about/"><b>소개 · 큐레이션 기준</b><span>무엇을 어떻게 고르고 정리하는지</span></a>'
        f'<a href="{{ROOT}}weekly/"><b>주간 요약</b><span>매주 월요일 갱신</span></a>'
        f'<a href="{{ROOT}}guide/"><b>도구별 정리</b><span>도구마다 한 달 흐름과 핵심</span></a>'
        + (f'<a href="{{ROOT}}compare/"><b>작업별 툴 비교</b><span>같은 작업, 툴마다 어떻게 다른지</span></a>' if visible_compares() else "") +
        f'<a href="{{ROOT}}feed.xml"><b>RSS 구독</b><span>새 글이 올라오면 바로</span></a>'
        f'<a href="{{ROOT}}contact/"><b>문의·제보</b><span>자료 제보·의견·저작권 요청</span></a></div>'
        f'<h2 class="sec" id="all">전체 글</h2>')
    board_pages(posts, OUT, "", "전체 글", home_head, "", header_more='<h1>전체 글</h1>')

    # 도메인 게시판 + 세부 카테고리 게시판
    for d in board_domains():
        cats = sorted({c for (dd, c) in by_cat if dd == d}, key=lambda c: -len(by_cat[(d, c)]))

        def tabs(active: str | None, root: str) -> str:
            t = f'<a class="{"on" if active is None else ""}" href="{root}{cat_url(d)}">전체<span class="n">{len(by_dom[d])}</span></a>'
            return '<div class="tabs">' + t + "".join(
                f'<a class="{"on" if c == active else ""}" href="{root}{cat_url(d, c)}">{e(c)}<span class="n">{len(by_cat[(d, c)])}</span></a>'
                for c in cats) + "</div>"

        board_pages(by_dom[d], OUT / cat_url(d).rstrip("/"), "../../", d,
                    f"<h1>{e(DOMAIN_ICON[d])} {e(d)}</h1>" + tabs(None, "{ROOT}"), d)
        for c in cats:
            folder = OUT / "c" / DOMAIN_SLUG[d] / SLUG_MAP[(d, c)]
            items = by_cat[(d, c)]
            by_topic = {t: [p for p in items if p.get("topic") == t] for t in TOPIC_SLUG}

            def chips(active: str | None) -> str:
                up = "{ROOT}" + cat_url(d, c)  # 루트 기준 → page/2/ 같은 하위 페이지에서도 링크 유지
                base = f'<a class="{"on" if active is None else ""}" href="{up}">전체<span class="n">{len(items)}</span></a>'
                return '<div class="tabs chips">' + base + "".join(
                    f'<a class="{"on" if t == active else ""}" href="{up}{TOPIC_SLUG[t]}/">{e(t)}'
                    f'<span class="n">{len(ps)}</span></a>' for t, ps in by_topic.items() if ps) + "</div>"

            gd = next((r for r in roundups if (r["domain"], r["tool"]) == (d, c)), None)
            gd_link = (f'<p class="crumb"><a href="{{ROOT}}{guide_url(d, c)}">🧭 {e(gd["title"])} →</a></p>' if gd else "")
            # 게시판 소개 2~3줄 (목록만 있는 '얇은 페이지' 방지): 도구별 정리 요약 → 없으면 유형·최근 주제로 구성
            kinds = ", ".join(t for t, ps in sorted(by_topic.items(), key=lambda kv: -len(kv[1])) if ps)
            tool_guides = [g for g in learn_guides if g["tool"].lower() in c.lower() or c.lower() in g["tool"].lower()]
            intro = (gd["intro"].split(". ")[0].rstrip(".") + "." if gd else
                     f"{c} 관련 소식 {len(items)}개를 모았습니다 ({kinds}).")
            intro_html = (f'<p class="desc">{e(intro)} 새 글은 매일 자동으로 정리되며, 아래 유형 버튼으로 '
                          f'업데이트·튜토리얼·플러그인만 골라 볼 수 있어요.'
                          + (f' 처음이라면 <a href="{{ROOT}}{learn_url(tool_guides[0])}">📚 {e(c)} 기초 가이드</a>부터 보세요.'
                             if tool_guides else "") + "</p>")
            board_pages(items, folder, "../../../", f"{d} › {c}",
                        f"<h1>{e(DOMAIN_ICON[d])} {e(d)} › {e(c)}</h1>" + intro_html + gd_link + tabs(c, "{ROOT}")
                        + chips(None), d)
            for t, ps in by_topic.items():
                if ps:
                    board_pages(ps, folder / TOPIC_SLUG[t], "../../../../", f"{d} › {c} › {t}",
                                f"<h1>{e(DOMAIN_ICON[d])} {e(d)} › {e(c)} › {e(t)}</h1>" + tabs(c, "{ROOT}")
                                + chips(t), d, indexable=len(ps) >= MIN_INDEXABLE)

    # 소개 페이지
    build_about(posts, by_dom, by_cat)
    # 주간 요약 (매주 자동 생성)
    build_weekly(posts)
    # 도구별 정리 (evolve 가 주 1회 생성한 roundup)
    build_guides(posts, roundups)
    # 기초 가이드 (영상 + 단계별 사용법)
    _HUB_POSTS[:] = posts[:400]  # 도구별 홈의 최신 소식
    build_learn(learn_guides, posts)
    # 실무 파이프라인 (AI 3D 소식 → 작업 툴 스크립트)
    import recipes as _recipes
    recipes_ = [r for r in _recipes.load_all() if _recipes.published(r)]  # Blender 는 실행 검증 통과분만
    # 실무 파이프라인(중단): 옛 주소가 검색에 남아 있어 홈으로 이동 — 구글이 다시 읽으면 검색 결과에서 빠짐
    (OUT / "recipes").mkdir(exist_ok=True)
    for r in recipes_ + [{"id": ""}]:
        d = OUT / "recipes" / r["id"] if r["id"] else OUT / "recipes"
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(redirect_page(f"{BASE_URL}/", SITE_TITLE), encoding="utf-8")
    ref_fixes, ref_changes = build_refs()  # 오류 해결·버전별 바뀐 점
    build_compare()  # 주제별 툴 비교
    build_projects()  # 따라 만들기
    build_roadmaps()  # 도구별 독학 로드맵
    build_aisetup()  # AI로 3D 작업 환경 만들기
    build_ai3d_hub()  # AI 3D 대표 페이지
    build_ai3d_license()  # AI 3D 라이선스 한눈에 보기
    build_pipeline_map()  # 3D 자동화 공정 지도
    build_events()  # 공모전·게임 잼
    build_radar()  # AI 3D 레이더
    write_llms_txt(learn_guides)  # AI 검색용 안내
    build_manual(learn_guides)  # 명령별 심화 매뉴얼
    build_merged(learn_guides, _guides.load_all())
    n_assets = build_assets()  # 무료 텍스처·재질·HDRI 모음
    build_resources()
    build_showcase()

    # 저장한 글 (브라우저에만 저장 — static/user.js 가 그림)
    (OUT / "saved").mkdir(exist_ok=True)
    (OUT / "saved" / "index.html").write_text(page(
        f"저장한 글 - {SITE_TITLE}",
        '<div class="doc"><h1>☆ 저장한 글</h1><p class="desc">글·기초 가이드에서 <b>☆ 저장</b>을 누르면 여기에 모입니다. '
        '로그인 없이 <b>이 브라우저에만</b> 저장돼요 (다른 기기와는 공유되지 않음).</p></div>'
        '<div class="board" id="saved-list"></div>', "../", extra_head='<meta name="robots" content="noindex">'),
        encoding="utf-8")

    # 검색 결과 페이지 (static/search.js 가 ?q= 로 그림) — 상단 검색에서 Enter 를 누르면 여기로
    (OUT / "search").mkdir(exist_ok=True)
    (OUT / "search" / "index.html").write_text(page(
        f"검색 - {SITE_TITLE}",
        '<div class="srp"><h1 id="srp-title">검색</h1>'
        '<form class="srp-form" role="search" action="./" method="get"><input id="srp-q" name="q" type="search" '
        'placeholder="도구·기능·오류 메시지로 찾기 (예: Blender 모디파이어)" aria-label="검색어" autocomplete="off">'
        '<button type="submit">검색</button></form>'
        '<div class="srp-tabs" id="srp-tabs" role="tablist" aria-label="결과 종류"></div>'
        '<p class="srp-meta" id="srp-meta" aria-live="polite"></p><ol class="srp-list" id="srp-list"></ol>'
        '<nav class="pager" id="srp-more"></nav></div>', "../", extra_head='<meta name="robots" content="noindex">'),
        encoding="utf-8")

    # 404 페이지 (GitHub Pages 가 없는 주소에 이 파일을 보여줌 → 어느 경로에서든 동작하도록 절대 경로)
    _path = urlparse(BASE_URL).path.strip("/")
    abs_root = "/" + (_path + "/" if _path else "")  # 사용자 도메인이면 "/", github.io 하위 경로면 "/3dflowhub/"
    nf = (f'<div class="doc"><h1>페이지를 찾을 수 없어요</h1><p class="desc">주소가 바뀌었거나 삭제된 글일 수 있습니다. '
          f'위 검색창에 도구 이름(예: Blender, 3ds Max)이나 기능(예: Bend)을 입력해 보세요.</p>'
          f'<div class="actions"><a class="btn primary" href="{abs_root}">홈으로</a> '
          f'<a class="btn ghost" href="{abs_root}learn/">기초 가이드</a> <a class="btn ghost" href="{abs_root}weekly/">주간 요약</a></div></div>'
          f'<h2 class="sec">많이 본 글</h2><div class="cards">{"".join(card(q, abs_root) for q in popular(posts, 6))}</div>')
    (OUT / "404.html").write_text(page(f"페이지를 찾을 수 없어요 - {SITE_TITLE}", nf, abs_root,
                                       extra_head='<meta name="robots" content="noindex">'), encoding="utf-8")

    # 문의 안내 페이지
    (OUT / "contact").mkdir(exist_ok=True)
    contact = (f"<article><h1>📮 광고·제휴 문의</h1>"
               f"<p>{SITE_TITLE}는 3D DCC · 게임 엔진 · VFX · AI 3D 소식을 한국어로 정리하는 큐레이션 사이트입니다.</p>"
               f"<h2>이런 문의를 환영합니다</h2><ul><li>광고 · 스폰서 콘텐츠</li><li>제품·서비스 소개 및 리뷰 협업</li>"
               f"<li>콘텐츠 제휴 · 교육/강의 협업</li><li>저작권 관련 요청 (게시 중단·출처 수정)</li></ul>"
               f"<h2>연락처</h2><p class=\"lead\">✉️ 이메일: {mail_link()}</p>"
               f"<p class=\"crumb\">회사/브랜드명, 문의 내용, 회신받을 연락처를 함께 보내주시면 빠르게 답변드리겠습니다.</p></article>")
    (OUT / "contact" / "index.html").write_text(page(f"광고·제휴 문의 - {SITE_TITLE}", contact, "../"), encoding="utf-8")

    # 개인정보처리방침 (애드센스 승인 필수 페이지)
    (OUT / "privacy").mkdir(exist_ok=True)
    cfg = site_cfg()
    privacy = (f"<article><h1>개인정보처리방침</h1><p>{SITE_TITLE}(이하 '사이트')는 회원가입·로그인이 없으며 "
               + ("이름·연락처 등 개인정보를 직접 수집하지 않습니다. 단, 뉴스레터를 구독하는 경우에만 아래와 같이 이메일 주소를 받습니다.</p>"
                  "<h2>뉴스레터</h2><ul><li>수집 항목: 이메일 주소 (구독 시 본인이 직접 입력)</li>"
                  "<li>목적: 주간 3D 소식·가이드 뉴스레터 발송</li><li>보관 기간: 수신거부(구독 해지) 시까지, 해지 즉시 발송 중단</li>"
                  "<li>처리 위탁: Buttondown (뉴스레터 발송 서비스) — 구독 확인 메일을 거친 경우에만 발송</li>"
                  "<li>수신거부: 모든 메일 하단의 구독 해지 링크 또는 아래 문의 메일</li>"
                  "<li>다른 곳에서 수집한 이메일로는 보내지 않으며, 제3자에게 제공하지 않습니다.</li></ul><p>"
                  if cfg.get("newsletter") else "이름·연락처 등 개인정보를 직접 수집하지 않습니다.</p><p>")
               + "</p>"
               f"<h2>방문 통계</h2><p>{'방문 통계를 위해 GoatCounter 를 사용합니다. 쿠키를 사용하지 않으며 개인을 식별하지 않는 '
                                   '집계(페이지 조회수, 유입 경로, 브라우저 종류 등)만 수집합니다.' if cfg['goatcounter'] else '현재 별도의 방문 통계 도구를 사용하지 않습니다.'}</p>"
               f"<h2>광고</h2><p>사이트는 Google AdSense 등 제3자 광고를 게재할 수 있습니다. Google 을 비롯한 제3자 공급업체는 "
               f"쿠키를 사용해 사용자의 이전 방문 기록을 바탕으로 광고를 게재할 수 있으며, 사용자는 "
               f'<a href="https://adssettings.google.com" target="_blank" rel="noopener">Google 광고 설정</a>에서 '
               f"맞춤 광고를 해제할 수 있습니다. 자세한 내용은 "
               f'<a href="https://policies.google.com/technologies/ads" target="_blank" rel="noopener">Google 광고 정책</a>을 참고하세요.</p>'
               f"<h2>문의</h2><p>개인정보·저작권 관련 문의: {mail_link('[3dflowhub] 개인정보·저작권 문의')}</p>"
               f"<p class=\"crumb\">시행일: 2026-10-16 · 개정: 2026-10-19 (뉴스레터 항목)</p></article>")
    (OUT / "privacy" / "index.html").write_text(page(f"개인정보처리방침 - {SITE_TITLE}", privacy, "../"), encoding="utf-8")
    if re.fullmatch(r"ca-pub-\d{10,20}", cfg["adsense"]):  # 애드센스 판매자 인증 파일
        (OUT / "ads.txt").write_text(f"google.com, {cfg['adsense'].replace('ca-', '')}, DIRECT, f08c47fec0942fa0\n",
                                     encoding="utf-8")

    # 글 페이지
    aside_html = ('<section class="aside"><h2 class="sec">많이 본 글</h2><div class="cards">'
                  + "".join(card(q, "../") for q in popular(posts, 3)) + "</div></section>")
    (OUT / "p").mkdir(exist_ok=True)
    try:  # 관련 글: 같은 분류가 아니라 내용이 가까운 글 (rag 검색), 실패하면 분류 기준
        import rag
        rix = rag.index(refresh=True)
    except Exception:  # noqa: BLE001
        rix = None
    by_id = {q["id"]: q for q in posts}
    for p in posts:
        related = []
        if rix:
            hits = rix.search(f"{p['title_ko']} {p.get('summary', '')}", k=3, kinds=("post",), exclude={p["id"]}, min_score=3.0)
            related = [by_id[h["id"]] for h in hits if h["id"] in by_id]
            p["learn"] = [{"url": h["url"], "title": h["title"]} for h in rix.search(
                f"{p['title_ko']} {p.get('summary', '')}", k=3, kinds=("guide", "fix", "compare"), min_score=4.0)]
        related = related or [r for r in by_cat[(p["domain"], p.get("category") or "기타")] if r["id"] != p["id"]][:3] or \
            [r for r in by_dom[p["domain"]] if r["id"] != p["id"]][:3]
        (OUT / "p" / f"{p['id']}.html").write_text(
            page(f"{p['title_ko']} - {SITE_TITLE}", post_html(p, "../", related) + aside_html, "../", p["domain"],
                 p.get("summary") or SITE_DESC, f"{BASE_URL}/p/{p['id']}.html", post_head(p)), encoding="utf-8")

    # 검색 인덱스·RSS·사이트맵
    # 검색 인덱스: 글(p) + 기초 가이드(g) + 도구별 정리(r). o = 원문 영어 제목(영어 검색용)
    # s = 요약 한 줄(검색 결과 페이지의 설명), d = 날짜 — 결과가 맞는지 열기 전에 판단할 수 있게
    index = [{"u": f"p/{p['id']}.html", "k": "p", "t": p["title_ko"], "o": p.get("title", "")[:120],
              "c": f'{p["domain"]} › {p.get("category") or ""}', "g": " ".join(p.get("tags") or []),
              "s": (p.get("summary") or "")[:90], "d": kst_date(p.get("collected_at") or "")} for p in posts]
    index += [{"u": learn_url(g), "k": "g", "t": g["title"], "o": f"{g['tool']} {g['name']}",
               "c": f"{g['tool']} › {g['group']}", "g": " ".join(g.get("related") or []),
               "s": (g.get("summary") or "")[:90]} for g in learn_guides]
    index += [{"u": guide_url(r["domain"], r["tool"]), "k": "r", "t": r["title"], "o": r["tool"],
               "c": f"{r['domain']} › {r['tool']}", "g": ""} for r in roundups]
    index += [{"u": f"recipes/{r['id']}/", "k": "r", "t": r["title"], "o": f"{r['host']} {r['category']}",
               "c": f"{r['category']} → {r['host']}", "g": ""} for r in recipes_]
    # 한글↔영문 도구 이름 (용어집): '블렌더' 로 찾아도 'Blender' 제목이 제목 일치로 잡히도록
    alias: dict[str, str] = {}
    for canon, (_rx, ko) in core.GLOSSARY.items():
        if ko:
            alias[ko.lower()] = canon.lower()
            alias[ko.replace(" ", "").lower()] = canon.lower()
            alias[canon.lower()] = ko.lower()
    for k, v in SEARCH_SYNONYMS.items():
        alias.setdefault(k, v)
    (OUT / "search.json").write_text(json.dumps({"a": alias, "s": SEARCH_STOP, "i": index}, ensure_ascii=False, separators=(",", ":")),
                                     encoding="utf-8")
    items = "".join(f"<item><title>{e(p['title_ko'])}</title><link>{BASE_URL}/p/{p['id']}.html</link>"
                    f"<guid>{BASE_URL}/p/{p['id']}.html</guid><category>{e(p['domain'])}</category>"
                    f"<pubDate>{rfc822(p.get('collected_at'))}</pubDate>"
                    f"<description>{e(p.get('summary') or '')}</description></item>" for p in posts[:50])
    (OUT / "feed.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><?xml-stylesheet href="feed.xsl" type="text/xsl"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
                                  f'<atom:link href="{BASE_URL}/feed.xml" rel="self" type="application/rss+xml"/>'
                                  f"<title>{SITE_TITLE}</title><link>{BASE_URL}/</link><description>{e(SITE_DESC)}"
                                  f"</description>{items}</channel></rss>", encoding="utf-8")
    srch = searched_urls()
    urls = [f"{BASE_URL}/", f"{BASE_URL}/about/", f"{BASE_URL}/weekly/", f"{BASE_URL}/contact/", f"{BASE_URL}/privacy/"] + \
           [f"{BASE_URL}/weekly/{w}/" for w in sorted({w for w in (iso_week(p) for p in posts) if w})] + \
           [f"{BASE_URL}/learn/"] + [f"{BASE_URL}/{learn_url(g)}" for g in learn_guides if guide_indexed(g)] + \
           [f"{BASE_URL}/guide/"] + [f"{BASE_URL}/{guide_url(r['domain'], r['tool'])}" for r in roundups] + \
           [f"{BASE_URL}/resources/"] + ([f"{BASE_URL}/showcase/"] if showcase_indexable() else []) + \
           ([f"{BASE_URL}/assets/"] if n_assets else []) + \
           [f"{BASE_URL}/fix/"] + [f"{BASE_URL}/fix/{x['id']}/" for x in ref_fixes if fix_indexed(x, srch)] + \
           [f"{BASE_URL}/changes/"] + [f"{BASE_URL}/changes/{x['id']}/" for x in ref_changes] + \
           [f"{BASE_URL}/p/{p['id']}.html" for p in posts if post_indexed(p)]
    # 수정일 신호: 글은 수집일, 가이드는 작성일 (Google 이 다시 크롤할 페이지를 고를 때 사용)
    lastmod = {f"{BASE_URL}/p/{p['id']}.html": (p.get("collected_at") or "")[:10] for p in posts}
    lastmod.update({f"{BASE_URL}/{learn_url(g)}": (g.get("at") or "")[:10] for g in learn_guides})
    lastmod[f"{BASE_URL}/ai-3d/"] = max(AI3D_TEST_DATE, core._load_json(core.ROOT / "content" / "ai3d_services.json", {}).get("checked", ""))
    lastmod.update({f"{BASE_URL}/fix/{x['id']}/": x.get("at", "")[:10] for x in ref_fixes})
    lastmod.update({f"{BASE_URL}/changes/{x['id']}/": x.get("at", "")[:10] for x in ref_changes})
    # 빠짐없이: 실제로 만들어진 페이지 중 검색 노출(noindex 아님)인 것은 모두 넣음 (게시판 2쪽 이후 등)
    listed = {unquote(u) for u in urls}
    for f in sorted(OUT.rglob("index.html")) + sorted((OUT / "p").glob("*.html")):
        rel = f.relative_to(OUT).as_posix()
        # 사이트맵 규격: 주소의 한글은 %인코딩 (그대로 넣은 21개 때문에 Search Console '일시적인 처리 오류', 2026-11-10)
        u = f"{BASE_URL}/{quote(rel[:-len('index.html')] if rel.endswith('index.html') else rel)}"
        if unquote(u) in listed or f.parent.name in ("saved",):
            continue
        head = f.read_text(encoding="utf-8", errors="ignore")[:6000]
        if 'name="robots" content="noindex' not in head:
            urls.append(u)
            listed.add(unquote(u))
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/'
                                     'schemas/sitemap/0.9">' + "".join(
                                         f"<url><loc>{e(u)}</loc>" + (f"<lastmod>{lastmod[u]}</lastmod>" if lastmod.get(u) else "")
                                         + "</url>" for u in urls)
                                     + "</urlset>", encoding="utf-8")
    (OUT / "CNAME").write_text("3dflowhub.kr" + chr(10), encoding="utf-8")  # 사용자 도메인 (Pages 설정의 Custom domain 과 같아야 함)
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n", encoding="utf-8")
    return {"posts": len(posts), "boards": len(by_cat) + len(core.DOMAINS)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", action="store_true", help="노션 글을 content/posts 로 복원")
    ap.add_argument("--indexnow", action="store_true", help="최근 새 페이지를 IndexNow(네이버·Bing 등)에 알림 (배포 후)")
    ap.add_argument("--indexnow-all", action="store_true", help="사이트맵 전체를 IndexNow 에 알림 (도메인 이전 등 1회)")
    a = ap.parse_args()
    if a.indexnow or a.indexnow_all:
        print("IndexNow:", indexnow_submit(full=a.indexnow_all))
        raise SystemExit(0)
    if a.backfill:
        print("노션 복원:", backfill_from_notion(), "개")
    print("빌드:", build())
