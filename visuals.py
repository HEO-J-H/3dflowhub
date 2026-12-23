"""참고 페이지에 '볼 것' 붙이기 — 글보다 그림·영상 (아티스트는 눈으로 고른다).

심화 매뉴얼: 원래 가이드의 영상·메뉴 경로 + 공식 문서 그림(재사용 허용 문서만) (+ Blender 값 비교 렌더는 manual_shots)
툴 비교: 툴마다 그 작업을 하는 튜토리얼 영상 1개
오류 해결: 그 오류를 고치는 영상 2개
버전별 바뀐 점: 공식 발표 페이지 대표 이미지(og:image) + 새 기능 소개 영상 2개
한 번 붙인 항목엔 visuals_at 표시 → 다시 하지 않음. evolve 가 주기적으로 조금씩 (새 페이지도 자동으로).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import requests

import core


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def og_image(url: str) -> str:
    try:
        html = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (3dflowhub)"}, timeout=15).text[:200000]
    except requests.RequestException:
        return ""
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', html) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image', html)
    return m.group(1) if m and m.group(1).startswith("http") else ""


def for_manual(x: dict) -> dict:
    import guides
    g = next((g for g in guides.load_all() if g["id"] == x["id"]), {})
    x["videos"] = g.get("videos") or guides.find_videos(f"{x['tool']} {x['name']} tutorial")
    x["menu_path"] = g.get("menu_path") or []
    x["images"] = guides.doc_images(x.get("doc"), n=6) if x.get("doc") else []
    return x


def for_compare(x: dict) -> dict:
    import guides
    short = x.get("task", x["title"]).split(":")[0][:60]
    for r in x["rows"]:
        if "video" not in r:
            v = guides.find_videos(f"{r['tool']} {short} tutorial", n=1)
            r["video"] = v[0] if v else None
    return x


def for_fix(x: dict) -> dict:
    import guides
    err = re.sub(r"[\"'`]", "", x.get("error", ""))[:70]
    x["videos"] = guides.find_videos(f"{x['tool']} {err} fix", f"{x['tool']} {x['title'][:40]}")
    return x


def for_change(x: dict) -> dict:
    import guides
    src = x.get("source") or x.get("url") or ""
    x["hero"] = og_image(src) if src else ""
    x["videos"] = guides.find_videos(f"{x['tool']} {x.get('version', '')} new features", n=2)
    return x


def for_recipe(x: dict) -> dict:
    import guides
    x["videos"] = guides.find_videos(f"{x['host']} {x['title'][:50]}", f"{x['host']} {x.get('category', '')} tutorial", n=1)
    return x


# ── 소식 글: 그림이 없는 글(현재 약 65%)에 출처별로 그림 찾기 ──
def post_image(p: dict) -> tuple[str, str]:
    """(그림 주소, 영상 주소) — 유튜브 썸네일, arXiv 논문 그림, reddit 미리보기, 원문 og:image, 마지막으로 관련 영상."""
    import html as _html
    from urllib.parse import urljoin
    url = p.get("url", "")
    if (m := re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})", url)):
        return f"https://i.ytimg.com/vi/{m.group(1)}/hqdefault.jpg", url
    if (m := re.search(r"arxiv\.org/(?:abs|pdf|html)/([\d.]+(?:v\d+)?)", url)):
        base = f"https://arxiv.org/html/{m.group(1)}"  # 끝에 / 를 붙이면 그림 주소에 논문 번호가 두 번 들어가 404 (2026-11-10)
        try:
            t = requests.get(base + "/", headers={"User-Agent": "Mozilla/5.0 (3dflowhub)"}, timeout=20).text
            if (im := re.search(r'<img[^>]+src="([^"]+\.(?:png|jpg|jpeg|gif))"', t, re.I)):
                return urljoin(base, im.group(1)), ""
        except requests.RequestException:
            pass
    if "reddit.com" in url:
        try:
            j = requests.get(url.rstrip("/") + ".json", headers={"User-Agent": "3dflowhub/1.0"}, timeout=15).json()
            d = j[0]["data"]["children"][0]["data"]
            src = (((d.get("preview") or {}).get("images") or [{}])[0].get("source") or {}).get("url", "")
            if src:
                return _html.unescape(src), ""
        except Exception:  # noqa: BLE001
            pass
    if "news.google.com" not in url:
        if (img := og_image(url)):
            return img, ""
    import guides
    v = guides.find_videos(p.get("title") or p.get("title_ko", ""), n=1)  # 원문 그림이 없으면 같은 주제 영상
    if v:
        return f"https://i.ytimg.com/vi/{v[0]['id']}/hqdefault.jpg", f"https://www.youtube.com/watch?v={v[0]['id']}"
    return "", ""


def check_post_images(limit: int = 40) -> int:
    """최근 글 그림이 실제로 열리는지 확인 — 404 등이면 비우고 다시 찾게 (깨진 그림 상자가 목록에 보이던 문제).
    확인한 글엔 img_ok 날짜를 남겨 매번 같은 글을 다시 보지 않음 (7일마다 다시)."""
    from datetime import timedelta
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    n = fixed = 0
    for f in sorted(core.POSTS_DIR.glob("*.json"), reverse=True)[:600]:
        if n >= limit:
            break
        p = core._load_json(f, {})
        img = (p.get("media") or {}).get("image", "")
        if not img or p.get("img_ok", "") > week_ago:
            continue
        n += 1
        try:
            r = requests.get(img, headers={"User-Agent": "Mozilla/5.0 (3dflowhub)"}, timeout=12, stream=True)
            ok = r.status_code < 400 and r.headers.get("content-type", "").startswith("image")
            r.close()
        except requests.RequestException:
            ok = True  # 접속 오류는 일시적일 수 있어 그대로 둠
        if ok:
            p["img_ok"] = _now()
        else:
            p["media"] = {**(p.get("media") or {}), "image": ""}
            p.pop("img_tried", None)  # backfill_posts 가 다시 찾음
            fixed += 1
        core._save_json(f, p)
    return fixed


VIDEO_DIRS = ("posts", "guides", "fixes", "manual", "recipes", "changes")


def _yt_id(v: str) -> str:
    m = re.search(r"(?:v=|embed/|youtu\.be/)([\w-]{11})", v or "")
    return m.group(1) if m else ""


def _yt_dead(vid: str) -> bool:
    """삭제·비공개·임베드 금지면 True. 접속 오류는 일시적일 수 있어 False."""
    try:
        r = requests.get("https://www.youtube.com/oembed", timeout=12,
                         params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"})
    except requests.RequestException:
        return False
    return r.status_code in (401, 403, 404)


def drop_dead_videos(p: dict, dead) -> int:
    """글 하나에서 끊긴 영상을 뺌 — videos 목록은 항목 삭제, media.video 는 비움. 뺀 개수."""
    n = 0
    def walk(o):
        nonlocal n
        if isinstance(o, dict):
            for k, v in list(o.items()):
                if k == "videos" and isinstance(v, list):
                    keep = [x for x in v if not (isinstance(x, dict) and x.get("id") and dead(x["id"]))]
                    n += len(v) - len(keep)
                    o[k] = keep
                elif k == "video" and isinstance(v, str) and _yt_id(v) and dead(_yt_id(v)):
                    o[k] = ""
                    n += 1
                else:
                    walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(p)
    return n


def check_videos(limit: int = 60) -> int:
    """붙어 있는 유튜브 영상이 아직 열리는지 — 처음 붙일 때만 보던 것을 30일마다 다시 (12/21 사장님: 영상 링크 끊김).
    가장 오래 확인 안 한 파일부터 limit 개."""
    from datetime import timedelta
    month_ago = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    files = [f for d in VIDEO_DIRS for f in (core.ROOT / "content" / d).glob("*.json")]
    todo = []
    for f in files:
        p = core._load_json(f, {})
        if isinstance(p, dict) and p.get("vid_ok", "") < month_ago and ('"videos"' in json.dumps(p) or (p.get("media") or {}).get("video")):
            todo.append((p.get("vid_ok", ""), f, p))
    fixed = 0
    for _, f, p in sorted(todo, key=lambda x: x[0])[:limit]:
        fixed += drop_dead_videos(p, _yt_dead)
        p["vid_ok"] = _now()
        core._save_json(f, p)
    return fixed


def review_videos(max_calls: int = 5, size: int = 40) -> int:
    """붙어 있는 영상이 그 쪽 주제를 가르치는지 AI로 한 번씩 확인하고 다른 주제면 뺌 (12/23 사장님: 명령줄 가이드에 수동 사용법 영상).
    공개 가이드에 영상이 하나도 안 남으면 visuals_at 을 지워 backfill 이 다시 찾게 함. 뺀 개수."""
    import guides
    cur = core.curation_state()
    batch: list[tuple] = []
    calls = cut = 0

    def flush() -> None:
        nonlocal calls, cut
        items = [{"key": f"{i}-{j}", "page": page, "video": v.get("title", "")}
                 for i, (_, p, page) in enumerate(batch) for j, v in enumerate(p["videos"])]
        ok = guides.videos_fit(items)
        calls += 1
        for i, (f, p, _) in enumerate(batch):
            got = [ok.get(f"{i}-{j}") for j in range(len(p["videos"]))]
            if None in got:  # 판정이 빠지면 그대로 두고 다음에 다시
                continue
            p["videos"] = [v for v, k in zip(p["videos"], got) if k]
            p["vid_fit"] = True
            cut += got.count(False)
            if not p["videos"] and f.parent.name == "guides":
                p.pop("visuals_at", None)
            core._save_json(f, p)
        batch.clear()

    for d in VIDEO_DIRS:
        for f in sorted((core.ROOT / "content" / d).glob("*.json")):
            p = core._load_json(f, {})
            if not isinstance(p, dict) or not p.get("videos") or p.get("vid_fit") or (d == "guides" and cur.get("learn:" + f.stem) == "hide"):
                continue
            page = " — ".join(str(p[k]) for k in ("tool", "name", "error", "title_ko", "title") if p.get(k))[:200]
            batch.append((f, p, page))
            if sum(len(b[1]["videos"]) for b in batch) >= size:
                if calls >= max_calls or not core.background_ok(2):
                    return cut
                flush()
    if batch and calls < max_calls and core.background_ok(2):
        flush()
    return cut


def backfill_posts(limit: int = 30) -> int:
    n = 0
    for f in sorted(core.POSTS_DIR.glob("*.json"), reverse=True):
        if n >= limit:
            break
        p = core._load_json(f, {})
        m = p.get("media") or {}
        if m.get("image") or m.get("video") or p.get("img_tried"):
            continue
        try:
            img, vid = post_image(p)
        except Exception:  # noqa: BLE001
            img, vid = "", ""
        p["media"] = {**m, "image": img or m.get("image", ""), "video": vid or m.get("video", "")}
        p["img_tried"] = True
        core._save_json(f, p)
        n += 1
    return n


def backfill(limit: int = 12) -> list[str]:
    """그림·영상이 아직 없는 페이지에 붙임 (한 번에 limit 개)."""
    import compare
    import manual
    import guides
    import recipes
    import refs
    hidden = core.curation_state()
    jobs = [(x, for_manual, manual.DIR) for x in manual.load_all()] + \
           [(x, for_compare, compare.DIR) for x in compare.load_all()] + \
           [(x, for_fix, refs.FIX_DIR) for x in refs.load("fix")] + \
           [(x, for_change, refs.CHANGE_DIR) for x in refs.load("change")] + \
           [(x, for_recipe, recipes.RECIPE_DIR) for x in recipes.load_all()] +\
           [(x, None, guides.GUIDE_DIR) for x in guides.load_all() if not x.get("videos") and hidden.get("learn:" + x["id"]) != "hide"]  # 영상 없는 기초 가이드
    done = []
    todo = [j for j in jobs if not j[0].get("visuals_at")][:limit]
    gs = [x for x, _, d in todo if d == guides.GUIDE_DIR]  # 기초 가이드는 한 번에 모아 판정
    if gs and core.background_ok(3):
        got = guides.find_videos_many({g["id"]: [f"{g['tool']} {g['name']} tutorial", f"{g['tool']} {g['name']}"] for g in gs})
        for g in gs if got is not None else []:  # 판정을 못 했으면 표시하지 않고 다음에 다시
            new = {**g, "videos": got[g["id"]], "visuals_at": _now()}
            if new["videos"]:
                new["vid_fit"] = True  # 방금 판정함 — review_videos 가 또 묻지 않게
            core._save_json(guides.GUIDE_DIR / f"{g['id']}.json", new)
            done.append(g["id"])
    for x, fn, d in [j for j in todo if j[2] != guides.GUIDE_DIR]:
        if not core.background_ok(3):  # 영상 고르기에 AI 를 씀 — 여력 없을 때 빈손으로 '찾음' 표시하지 않게
            break
        try:
            x = fn(x)
        except Exception as e:  # noqa: BLE001 — 그림이 없어도 페이지는 그대로
            core.log.warning("그림·영상 붙이기 실패 %s: %s", x.get("id"), e)
        x["visuals_at"] = _now()
        core._save_json(d / f"{x['id']}.json", x)
        done.append(x["id"])
    return done


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    print(len(backfill(n)), backfill_posts(int(sys.argv[2]) if len(sys.argv) > 2 else 30))
