"""
이번 주 작품 소개 — 커뮤니티 포트폴리오를 '작가 허락을 받은 것만' 소개한다
==========================================================================
흐름: 후보 등록(운영자) → 허락 요청 메시지 복사해 작가에게 개별 전송(사람) → 허락 받음 기록(허락 내용 메모 필수)
      → 사이트 /showcase/ 에 게시. 거절·철회 요청은 즉시 내림.
- 이메일 등 연락처는 저장하지 않는다 (작가 이름·작품 링크·허락 메모만)
- 이미지는 작가가 사용을 허락한 주소만 (없으면 링크 카드만)
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

import core

PATH = core.ROOT / "content" / "showcase.json"
STATUS = {"candidate": "후보", "asked": "허락 요청함", "approved": "게시 중", "declined": "거절·철회"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load() -> list[dict]:
    return core._load_json(PATH, {"items": []}).get("items", [])


def save(items: list[dict]) -> None:
    core._save_json(PATH, {"note": "작가 허락을 받은 작품만 게시 (status=approved)", "items": items})


def add(artist: str, title: str, url: str, note: str = "", image: str = "") -> str:
    items = load()
    iid = hashlib.md5(url.strip().encode()).hexdigest()[:10]
    if any(i["id"] == iid for i in items):
        return ""
    items.append({"id": iid, "artist": artist.strip()[:60], "title": title.strip()[:80], "url": url.strip()[:300],
                  "image": image.strip()[:300], "note": note.strip()[:300], "status": "candidate", "at": _now()})
    save(items)
    return iid


def set_status(iid: str, status: str, consent: str = "") -> None:
    assert status in STATUS
    if status == "approved" and len(consent.strip()) < 5:
        raise ValueError("허락 받은 내용(언제·어디서·어떻게)을 적어야 게시할 수 있습니다")
    items = load()
    for i in items:
        if i["id"] == iid:
            i["status"] = status
            i[f"{status}_at"] = _now()
            if consent:
                i["consent"] = consent.strip()[:300]
    save(items)


def remove(iid: str) -> None:
    save([i for i in load() if i["id"] != iid])


def published() -> list[dict]:
    return sorted([i for i in load() if i.get("status") == "approved"], key=lambda i: i.get("approved_at", ""),
                  reverse=True)


def request_message(item: dict, lang: str = "ko") -> str:
    """작가에게 보낼 허락 요청문 (사람이 복사해 개별 전송). 대량 발송 금지."""
    site = "https://3dflowhub.kr/showcase/"
    if lang == "en":
        return (f"Hi {item['artist']},\n\nI run 3dflowhub, a small Korean site for 3D artists (DCC, game engines, VFX). "
                f"I really liked your work \"{item['title']}\" ({item['url']}) and would love to feature it in our "
                f"weekly showcase ({site}) with your name and a link back to your page.\n\n"
                "Would that be OK? If you'd prefer a specific image or credit text, just let me know. "
                "If not, no problem at all — thanks for sharing your work!\n")
    return (f"안녕하세요 {item['artist']}님,\n\n3D 작업자를 위한 소식·가이드 사이트 3dflowhub 를 운영하고 있습니다. "
            f"올려 주신 \"{item['title']}\" 작품({item['url']})이 인상 깊어서, 저희 '이번 주 작품' 코너({site})에 "
            "작가님 이름과 원본 링크를 함께 소개해도 될지 여쭙고 싶습니다.\n\n"
            "괜찮으시면 사용해도 되는 이미지나 원하시는 표기 방식을 알려 주세요. "
            "원치 않으시면 편하게 거절하셔도 됩니다. 좋은 작업 공유해 주셔서 감사합니다!\n")


# ─────────── 자동 소개: 작가가 '다른 사이트에 넣기'를 이미 허용한 작품만 (허락 요청 불필요) ───────────
# Sketchfab 스태프 픽(임베드 공개) · 유튜브 브레이크다운(퍼가기 허용, oEmbed 로 확인). 작가 이름·원본 링크 필수,
# 한국어 '볼 포인트' 해설을 붙여 공부 자료로. 그림을 내려받아 저장하지 않고 원래 서비스의 임베드·썸네일 주소만 씀.
AUTO_PATH = core.ROOT / "content" / "showcase_auto.json"
AUTO_KEEP = 60  # 매일 수집(2026-12-08)이라 늘림
INDEX_MIN = 6  # 이만큼 쌓이기 전에는 검색 제외 (빈·얇은 페이지 방지)
YT_QUERIES = ["3d environment breakdown", "character sculpt breakdown zbrush", "houdini fx breakdown",
              "unreal engine environment breakdown", "blender animation breakdown", "substance painter texturing breakdown"]


# 사장님이 직접 확인하고 고른 웹 작품 — collect_auto 가 덮어써도 늘 붙는다 (stars 는 넣은 날 기준)
PINNED = [{
    "id": "gh-xxxxskyxxx-joycg-3d", "kind": "web", "title": "JOYCG 3D", "artist": "xxxxskyxxx",
    "artist_url": "https://github.com/xxxxskyxxx", "url": "https://xxxxskyxxx.github.io/JOYCG-3D/demo/",
    "repo": "https://github.com/xxxxskyxxx/JOYCG-3D", "embed": "", "stars": 3, "license": "",
    "thumb": "https://raw.githubusercontent.com/xxxxskyxxx/JOYCG-3D/HEAD/docs/images/overview_ko.jpg",
    "info": "free web-based 3D modeler with animation and AI render",
    "note": "브라우저에서 바로 여는 무료 3D 모델러예요. 모델링·애니메이션·AI 이미지/영상 렌더를 한곳에서 하고 한국어도 지원해요.",
    "at": "2026-12-12T00:00:00+00:00", "ai_made": False,
    "idea": "[글감·링크만 · 라이선스 표시 없음] 설치 없이 브라우저에서 3D·AI 렌더를 해 보는 입문 가이드 주제로 소개",
    "risk": "개인 개발 신규 툴, 라이선스 표시 없음 — 상업 작업 전 제작자에게 확인",
}]


def auto_items() -> list[dict]:
    items = core._load_json(AUTO_PATH, {"items": []}).get("items", [])
    have = {i["id"] for i in items}
    return items + [p for p in PINNED if p["id"] not in have]


def _sketchfab(n: int = 6) -> list[dict]:
    import requests
    r = requests.get("https://api.sketchfab.com/v3/models", timeout=20,
                     params={"staffpicked": "true", "sort_by": "-publishedAt", "count": 24})
    r.raise_for_status()
    out = []
    for m in r.json().get("results", []):
        if m.get("isAgeRestricted") or not m.get("embedUrl") or not m.get("uid"):
            continue
        thumbs = sorted((t for t in (m.get("thumbnails") or {}).get("images", []) if t.get("width", 0) >= 400),
                        key=lambda t: t["width"])
        user = m.get("user") or {}
        out.append({"id": "sf-" + m["uid"], "kind": "sketchfab", "title": (m.get("name") or "")[:80],
                    "artist": (user.get("displayName") or user.get("username") or "")[:60],
                    "artist_url": user.get("profileUrl", ""), "url": f"https://sketchfab.com/3d-models/{m['uid']}",
                    "embed": m["embedUrl"], "thumb": thumbs[0]["url"] if thumbs else "",
                    "info": (m.get("description") or "")[:400]})
        if len(out) >= n:
            break
    return out


def _youtube(week: int) -> list[dict]:
    import guides
    out = []
    for q in (YT_QUERIES[week % len(YT_QUERIES)], YT_QUERIES[(week + 3) % len(YT_QUERIES)]):
        for v in guides.find_videos(q, n=1):
            out.append({"id": "yt-" + v["id"], "kind": "youtube", "title": v["title"][:80], "artist": v["author"][:60],
                        "artist_url": "", "url": f"https://www.youtube.com/watch?v={v['id']}",
                        "embed": f"https://www.youtube-nocookie.com/embed/{v['id']}",
                        "thumb": f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg", "info": q})
    return out


WEB_TOPICS = ["threejs", "react-three-fiber", "webgl", "webgpu", "gaussian-splatting", "blender-addon"]


# 데모 주소가 영상·SNS·저장소면 '직접 열어 보는 작품'이 아님 (사장님 2026-12-08: 데모 열기 → 유튜브만 나옴)
NOT_DEMO = ("youtube.com", "youtu.be", "bilibili.com", "tiktok.com", "instagram.com", "x.com", "twitter.com",
            "facebook.com", "vimeo.com", "github.com", "npmjs.com", "pypi.org", "discord.gg", "linktr.ee")


def _not_demo(url: str) -> bool:
    from urllib.parse import urlparse
    host = urlparse(url).netloc.lower().removeprefix("www.")
    return any(host == d or host.endswith("." + d) for d in NOT_DEMO)


def _preview_image(home: str, full_name: str) -> str:
    """작품 자체의 그림 — ① 데모 페이지의 대표 이미지(og:image) ② README 첫 그림(배지 제외). 없으면 ''.
    GitHub 저장소 소개 카드(글자 그림)는 작품과 안 맞아서 쓰지 않음 (사장님 2026-12-09)."""
    import requests
    from urllib.parse import urljoin
    ua = {"User-Agent": "Mozilla/5.0 3dflowhub"}
    bad = ("opengraph.githubassets", "avatars.githubusercontent", "?size=", "shields.io", "badge", ".svg", "favicon", "logo")
    try:
        h = requests.get(home, headers=ua, timeout=12).text[:200000]
        m = (re.search(r"""<meta[^>]+(?:property|name)=["'](?:og:image|twitter:image)["'][^>]+content=["']([^"']+)""", h)
             or re.search(r"""<meta[^>]+content=["']([^"']+)["'][^>]+(?:property|name)=["'](?:og:image|twitter:image)""", h))
        if m and not any(x in m.group(1).lower() for x in bad):
            return urljoin(home, m.group(1))
    except requests.RequestException:
        pass
    try:
        r = requests.get(f"https://api.github.com/repos/{full_name}/readme", timeout=12,
                         headers={**ua, "Accept": "application/vnd.github.raw"})
        for u in re.findall(r"""!\[[^\]]*\]\(([^)\s]+)|<img[^>]+src=["']([^"']+)""", r.text if r.ok else ""):
            u = u[0] or u[1]
            if any(x in u.lower() for x in bad):
                continue
            return u if u.startswith("http") else f"https://raw.githubusercontent.com/{full_name}/HEAD/{u.lstrip('./')}"
    except requests.RequestException:
        pass
    return ""


SPAM_TOPIC = ("-setup", "-windows", "-windows-11", "-pc", "-download", "-crack", "-free", "-keygen", "-desktop", "-pro")


def _spam_repo(x: dict) -> bool:
    """상용 프로그램 '설치 파일' 미끼 저장소 (12/21 Octane·Megascans 가짜 다운로드 페이지 — 악성코드 유포 흔한 수법).
    주제(topic)를 '이름-windows·-setup·-pc' 식으로 도배하는 게 공통 표시."""
    ts = x.get("topics") or []
    return sum(t.endswith(SPAM_TOPIC) or t.startswith(("install-", "how-to-install", "how-to-setup")) for t in ts) >= 2  # 주제 수만으론 안 됨: 정상 작품도 16~20개 (HoloBurn·LumReels 등)


INSTALL_LURE = re.compile(r"\binstall\b[^<]{0,80}\bfor windows\b", re.I)


def _install_lure(url: str) -> bool:
    """데모 주소가 '작품'이 아니라 'Install X for Windows' 설치 유도 페이지인가 (12/29 Marvelous Designer·Blender 4.3 사칭:
    열면 PowerShell 명령을 복사·실행하게 함). 글자만 읽고 실행·다운로드는 안 함. 못 읽으면 False (_alive 가 따로 봄)."""
    import requests
    try:
        h = requests.get(url, headers={"User-Agent": "Mozilla/5.0 3dflowhub"}, timeout=12).text[:20000]
    except requests.RequestException:
        return False
    return bool(INSTALL_LURE.search(h))


def _github_web(n: int = 3, days: int = 21) -> list[dict]:
    """개인이 만든 3D 웹·툴 — 최근 만든 공개 저장소 중 데모 주소(homepage)가 있고 별이 붙기 시작한 것.
    홍보가 부족한 개인 작업을 소개 (사장님 2026-12-08: AI 관리자가 찾아서 게시, 개입 최소)."""
    import os
    import requests
    from datetime import timedelta
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    hdr = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        hdr["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    out, have = [], set()
    for t in WEB_TOPICS:
        r = requests.get("https://api.github.com/search/repositories", headers=hdr, timeout=20,
                         params={"q": f"topic:{t} created:>{since} stars:>3", "sort": "updated", "per_page": 8})
        if not r.ok:
            continue
        for x in r.json().get("items", []):
            home = (x.get("homepage") or "").strip()
            if x["full_name"] in have or x.get("fork") or x.get("archived") or _spam_repo(x) or not home.startswith("https://") or _not_demo(home) or _install_lure(home):
                continue
            have.add(x["full_name"])
            out.append({"id": "gh-" + x["full_name"].replace("/", "-").lower(), "kind": "web", "title": x["name"][:80],
                        "artist": x["owner"]["login"][:60], "artist_url": x["owner"]["html_url"], "url": home,
                        "repo": x["html_url"], "embed": "", "stars": x["stargazers_count"],
                        "thumb": _preview_image(home, x["full_name"]),
                        "license": ((x.get("license") or {}).get("spdx_id") or "NONE").lower(),
                        "info": f"{t} · {(x.get('description') or '')[:300]}"})
    return sorted(out, key=lambda i: -i["stars"])[:n]


def _notes(items: list[dict]) -> dict:
    """작품마다 '무엇을 눈여겨보면 배울 게 있나' 한국어 1~2문장 (AI 1회 호출)."""
    if not items:
        return {}
    lst = "\n".join(f'- {i["id"]} | {i["title"]} | {i["info"][:200]}' for i in items)
    prompt = ("For each 3D artwork or web/tool project below (skip anything not related to 3D, or spam/ads/crypto — just omit its id), write 1-2 Korean sentences telling a learner what to look at to learn from it "
              "(technique, workflow, topology, lighting, etc.). Only say what is plausible from the title/description; "
              "do not invent facts or praise. For web/tool projects (ids starting gh-) also: list in ai_made the ids whose "
              "description says they were built with AI (Claude, GPT, Cursor, vibe coding...), and in ideas give 1 Korean sentence "
              "only when a feature/idea could clearly improve 3dflowhub (a Korean 3D-tool learning site: guides, news, free assets, "
              "contests, static site) — otherwise omit. Return JSON {\"notes\": {\"<id>\": \"한국어 문장\"}, "
              "\"ai_made\": [\"<id>\"], \"ideas\": {\"<id>\": \"3dflowhub 에 이렇게 쓸 수 있음\"}}.\n" + lst)
    out = core._parse_json(core.llm(prompt, system="You are a senior 3D instructor. Output JSON only.",
                                    max_tokens=1200, json_mode=True)) or {}
    _notes.extra = {"ai_made": set(out.get("ai_made") or []), "ideas": {k: str(v)[:200] for k, v in (out.get("ideas") or {}).items() if str(v).strip()}}
    return {k: str(v).strip()[:220] for k, v in (out.get("notes") or {}).items() if str(v).strip()}


def _alive(url: str) -> bool:
    import requests
    try:
        r = requests.get(url, timeout=12, allow_redirects=True, headers={"User-Agent": "Mozilla/5.0 3dflowhub-linkcheck"}, stream=True)
        r.close()
        return r.status_code < 400 or r.status_code in (401, 403, 429)  # 봇 차단·요청 제한은 살아 있는 것으로 봄
    except Exception:  # noqa: BLE001
        return False


def check_alive(items: list[dict], check=_alive) -> list[dict]:
    """매일 소개 중인 작품 주소를 검사 — 2일 연속 안 열리면 내림 (일시 장애로 멀쩡한 작품을 내리지 않게) (2026-12-08)."""
    out = []
    for i in items:
        ok = check(i["url"]) and (not i.get("repo") or check(i["repo"]))
        i = {**i, "fails": 0 if ok else i.get("fails", 0) + 1, "checked_at": _now()}
        if i["fails"] < 2:
            out.append(i)
        else:
            core.log.info("작품 링크가 죽어 내림: %s", i["url"])
    return out


OK_LICENSES = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "mpl-2.0", "unlicense", "cc0-1.0"}


def _idea(i: dict, idea: str) -> str:
    """코드를 가져다 쓸 수 있는 건 허용 라이선스일 때만 — 나머지는 '링크 소개·가이드 글감'으로만 (2026-12-08 사장님 검토)."""
    if not idea:
        return ""
    return f"[코드 적용 가능 · {i['license'].upper()}] {idea}" if i.get("license") in OK_LICENSES else f"[글감·링크만 · 라이선스 {i.get('license', '?').upper()}] {idea}"


def collect_auto() -> int:
    """매일 호출(evolve), 하루 3~5개. 새 작품 추가 수를 돌려준다."""
    have = [i for i in check_alive(auto_items()) if not (i.get("kind") == "web" and (_not_demo(i["url"]) or _install_lure(i["url"])))]  # 소개한 뒤 바뀐 페이지도 매일 내림
    seen = {i["id"] for i in have}
    week = int(datetime.now(timezone.utc).strftime("%V"))
    new = []
    for fn in (lambda: _sketchfab(2), lambda: _youtube(week), lambda: _github_web()):
        try:
            new += [i for i in fn() if i["id"] not in seen]
        except Exception as e:
            core.log.info("작품 자동 소개 수집 일부 실패: %s", e)
    try:
        notes = _notes(new)
    except Exception as e:
        core.log.info("작품 해설 생성 실패: %s", e)
        return 0
    now = _now()
    ex = getattr(_notes, "extra", {"ai_made": set(), "ideas": {}})
    new = [{**i, "note": notes[i["id"]], "at": now, "ai_made": i["id"] in ex["ai_made"], "idea": _idea(i, ex["ideas"].get(i["id"], ""))}
           for i in new if i["id"] in notes and i["artist"]]
    import aisetup  # 웹·툴은 라이선스 원문으로 한국 제외·비상업 주의 표시 (2026-12-08)
    for i in new:
        if i.get("kind") == "web":
            i["risk"] = aisetup.license_risk({"license": i.get("license", "none").upper(), "repo": i["repo"].split("github.com/")[-1]})
    core._save_json(AUTO_PATH, {"note": "작가가 임베드·퍼가기를 허용한 작품만 자동 소개 (Sketchfab·YouTube)",
                                "items": (new + have)[:AUTO_KEEP]})
    return len(new)
