"""공식 문서 주소 찾기 (2026-12-14) — 가이드의 doc 이 검색 결과 주소(구글·사이트 검색)라 원문 대조가 불가능했음(약 1,500개).
도구별 공식 목차·사이트맵에서 가이드 이름과 제목이 맞는 실제 문서 페이지를 찾아 doc 을 바꾸고, 원문 대조(guides.improve)가 다시 보게 함.
목차를 읽을 수 없는 곳(Autodesk 도움말·Adobe·Maxon·DaVinci PDF)은 건드리지 않음 — 그 가이드는 검색 제외(noindex) 유지.
    python docmap.py            # 미리보기 (몇 개 바뀌는지)
    python docmap.py --apply    # 적용
"""
from __future__ import annotations

import json
import re
import sys
import time
from functools import lru_cache

import requests

import core
import guides

UA = {"User-Agent": "Mozilla/5.0 (3dflowhub docmap)"}
STOP = {"the", "and", "a", "an", "of", "in", "to", "for", "with", "basics", "using", "use", "how", "setup", "settings",
        "modifier", "tool", "tools", "node", "sop", "mode", "workflow", "overview", "introduction", "guide",
        "unreal", "engine", "ue5", "editor", "reference", "component", "window", "mod", "mtl", "tex"}


def _get(url: str, timeout: int = 60) -> str:
    r = requests.get(url, headers=UA, timeout=timeout)
    r.raise_for_status()
    return r.text


@lru_cache(maxsize=None)
def blender() -> list[tuple[str, str]]:
    base = "https://docs.blender.org/manual/en/latest/"
    t = _get(base + "searchindex.js")
    d = json.loads(t[t.index("(") + 1:t.rindex(")")])
    return [(title, base + doc + ".html") for title, doc in zip(d["titles"], d["docnames"])]


@lru_cache(maxsize=None)
def unity() -> list[tuple[str, str]]:
    out = []

    def walk(n):
        if n.get("link") and n.get("title"):
            out.append((n["title"], f"https://docs.unity3d.com/Manual/{n['link']}.html"))
        for c in n.get("children") or []:
            walk(c)
    walk(json.loads(_get("https://docs.unity3d.com/Manual/docdata/toc.json")))
    return [x for x in out if not guides.STUB_DOC.search(x[1])]


@lru_cache(maxsize=None)
def unreal() -> list[tuple[str, str]]:
    idx = re.findall(r"<loc>([^<]*unreal_engine/external[^<]*)", _get("https://dev.epicgames.com/documentation/sitemap.xml"))
    out = []
    for sm in idx:
        time.sleep(2)  # Epic 은 빠르게 연달아 받으면 429 (2026-12-14)
        try:
            xml = _get(sm)
        except requests.RequestException as e:
            core.log.info("Unreal 사이트맵 일부 못 읽음 %s: %s", sm, e)
            continue
        for u in re.findall(r"<loc>([^<]+)", xml):
            if "/documentation/unreal-engine/" in u:  # 주소 끝 ?lang=en-US 떼고 영어 문서 주소로
                slug = u.split("?")[0].rstrip("/").rsplit("/", 1)[-1]
                out.append((slug.replace("-", " "), f"https://dev.epicgames.com/documentation/en-us/unreal-engine/{slug}"))
    return out


@lru_cache(maxsize=None)
def houdini() -> list[tuple[str, str]]:
    out = []
    for ctx in ("sop", "dop", "vop", "lop", "obj", "out", "top", "cop", "chop"):
        base = f"https://www.sidefx.com/docs/houdini/nodes/{ctx}/"
        try:
            html = _get(base + "index.html")
        except requests.RequestException:
            continue
        for href, name in re.findall(r'href="([a-z0-9_\-]+\.html)"[^>]*>\s*([^<]{2,60})<', html):
            if href != "index.html":
                out.append((name.strip(), base + href))
    return out


@lru_cache(maxsize=None)
def vray() -> list[tuple[str, str]]:
    xml = _get("https://docs.chaos.com/sitemap.xml", timeout=120)
    return [(u.rsplit("/", 1)[-1].replace("+", " "), u) for u in re.findall(r"<loc>(https://docs\.chaos\.com/display/VMAX/[^<]+)", xml)]


def _autodesk(product: str) -> list[tuple[str, str]]:
    """Autodesk 도움말 — 화면은 스크립트로 그리지만 data/toctree.json 목차의 각 항목(ln)은 그냥 읽히는 정적 .htm (12/20 발견)."""
    d = json.loads(_get(f"https://help.autodesk.com/view/{product}/2026/ENU/data/toctree.json", timeout=120))
    out = []

    def walk(n):
        if n.get("ttl") and n.get("ln"):
            out.append((n["ttl"], "https://help.autodesk.com" + n["ln"].replace("\\/", "/")))
        for c in n.get("children") or []:
            walk(c)
    for b in d.get("books") or []:
        walk(b)
    return out


@lru_cache(maxsize=None)
def max3ds() -> list[tuple[str, str]]:
    return _autodesk("3DSMAX")


@lru_cache(maxsize=None)
def maya() -> list[tuple[str, str]]:
    return _autodesk("MAYAUL")


@lru_cache(maxsize=None)
def zbrush() -> list[tuple[str, str]]:
    """ZBrush(Maxon, MadCap) — 화면은 스크립트지만 Sitemap.xml 의 각 쪽은 본문이 그냥 읽힘 (12/22). 제목은 주소 끝 이름."""
    locs = re.findall(r"<loc>([^<]+)</loc>", _get("https://help.maxon.net/zbr/en-us/Sitemap.xml"))
    return [(u.rstrip("/").rsplit("/", 1)[-1].removesuffix(".html").replace("-", " "), u) for u in locs]


OMNI_BOOKS = ("", "usd/latest/", "extensions/latest/", "composer/latest/", "materials-and-rendering/latest/",
              "kit/docs/kit-manual/latest/", "workflows/latest/", "dev-guide/latest/")


@lru_cache(maxsize=None)
def omniverse() -> list[tuple[str, str]]:
    """NVIDIA Omniverse 문서(Sphinx) — 책마다 searchindex.js 의 제목·문서 이름 (12/20: 구글 검색 주소로 남은 95개)."""
    out = []
    for book in OMNI_BOOKS:
        base = f"https://docs.omniverse.nvidia.com/{book}"
        try:
            t = _get(base + "searchindex.js")
            d = json.loads(t[t.index("{"):t.rindex("}") + 1])
        except (requests.RequestException, ValueError) as e:
            core.log.info("Omniverse 목차 못 읽음 %s: %s", book, e)
            continue
        if "data" in d:  # NVIDIA 형식: 항목 목록 (페이지·섹션) — 페이지 제목만
            out += [(x["display_name"], base + x["filename"]) for x in d["data"] if x.get("type") == "page" or not x.get("anchor")]
        else:
            out += [(title, base + doc + ".html") for title, doc in zip(d.get("titles", []), d.get("docnames", []))]
    return out


KIND_PATH = {"modifier": "modifier", "constraint": "constraint", "sop": "/sop/", "shader": "shader"}
NOT_2D = ("2d",)  # 이름에 2D 가 없으면 2D 문서로 안 감 (Fixed Joint → Fixed Joint 2D 오연결)
OTHER_SECTIONS = (("grease_pencil", "grease"), ("/addons/", "add-on"), ("compositing/", "composit"), ("geometry_nodes/", "geometry"),
                  ("armatures/", "bone"), ("video_editing/", "video"), ("movie_clip/", "track"))

EXACT_ONLY = ("Unreal Engine",)

INDEXES = {"Blender": blender, "Unity": unity, "Unreal Engine": unreal, "Houdini": houdini, "V-Ray": vray, "NVIDIA Omniverse": omniverse, "3ds Max": max3ds, "Maya": maya, "ZBrush": zbrush}


def _toks(s: str) -> set[str]:
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)  # VRayBlendMtl → V Ray Blend Mtl
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 1}


def best(tool: str, name: str) -> tuple[float, str, str] | None:
    """가이드 이름과 가장 잘 맞는 문서 (점수, 제목, 주소). 이름의 핵심 단어가 모두 제목에 있어야 후보."""
    if tool == "ZBrush":  # 주소 이름은 'dynamesh' 처럼 붙여 씀 — DynaMesh 를 쪼개지 않게 소문자로, 도구 이름은 빼고
        name = re.sub(r"(?i)zbrush", "", name).lower()
    want = _toks(name.replace("V-Ray", "").replace("VRay", ""))
    if not want:
        return None
    low = name.lower()
    kinds = [k for k in KIND_PATH if k in low]
    top = None
    for title, url in INDEXES[tool]():
        have = _toks(title.replace("V-Ray", "").replace("VRay", ""))
        if not want <= have:
            continue
        if any(KIND_PATH[k] not in url for k in kinds):
            continue  # '모디파이어' 가이드는 모디파이어 문서에서만 (Skin modifier → Rigify Skin 같은 오연결 방지)
        if any(sec in url and word not in low for sec, word in OTHER_SECTIONS):
            continue  # 그리스 펜슬·애드온·컴포지터 등 다른 영역의 같은 이름 페이지 제외
        if "2d" in have and "2d" not in want:
            continue
        if tool in EXACT_ONLY and (have != want or {"settings", "reference"} & set(title.lower().split())):
            continue  # Unreal 주소는 'lumen-...-on-mobile' 처럼 하위 주제가 많아 이름이 정확히 같은 문서만 (12/14 오연결 10개)
        score = len(want) / len(have)  # 제목에 군더더기가 적을수록 (예: 'Array' > 'Array Modifier Examples')
        if not top or score > top[0]:
            top = (score, title, url)
    return top


def run(apply: bool = False) -> dict:
    changed, missed, failed = [], [], set()
    for g in guides.load_all():
        u = g.get("doc") or ""
        if g["tool"] not in INDEXES or not ("query=" in u or "/search" in u or "google.com" in u):
            continue
        if g["tool"] in failed:
            continue
        try:
            m = best(g["tool"], g["name"])
        except requests.RequestException as e:  # 목차를 못 읽으면 그 도구는 이번 실행에서 다시 시도 안 함
            core.log.info("문서 목차 못 읽음 %s: %s", g["tool"], e)
            failed.add(g["tool"])
            continue
        if not m or m[0] < 0.6:  # 0.5 는 Unreal 에서 오연결 (Material Editor basics → material layers)
            missed.append(g["id"])
            continue
        changed.append((g["id"], g["name"], m[1], m[2]))
        if apply:
            new = {**g, "doc": m[2], "doc_old": u}
            for k in ("doc_verdict", "checked_at", "checked_by", "check_flag"):
                new.pop(k, None)  # 새 문서로 다시 대조
            core._save_json(guides.GUIDE_DIR / f"{g['id']}.json", new)
    return {"changed": changed, "missed": missed}


def recheck_no_doc(limit: int = 80) -> list[str]:
    """예전에 문서를 못 읽어 'no_doc' 판정이 남은 가이드 중, 지금은 본문이 읽히는 것의 판정을 지워 원문 대조가 다시 보게 (12/20: Blender 64개가 이렇게 묶여 있었음).
    읽기만 함(AI 안 씀). 스크립트로 그리는 문서(Autodesk·Epic)는 여전히 비어 있어 그대로 남음."""
    out = []
    js_only = ("help.autodesk.com/view/", "query=", "/search", "google.com")  # 검색 주소·스크립트 화면은 매번 비어 있어 건너뜀 (에픽 문서는 본문이 읽힘)
    for g in [g for g in guides.load_all() if g.get("doc_verdict") == "no_doc"
              and not any(h in str(guides._doc_url(g)) for h in js_only)][:limit]:
        if len(guides._doc_text(guides._doc_url(g)).strip()) >= 400:
            new = {k: v for k, v in g.items() if k != "doc_verdict"}
            core._save_json(guides.GUIDE_DIR / f"{g['id']}.json", new)
            out.append(g["id"])
        time.sleep(0.5)
    return out


if __name__ == "__main__":
    r = run(apply="--apply" in sys.argv)
    for c in r["changed"][:40]:
        print(c)
    print("바꿈", len(r["changed"]), "못 찾음", len(r["missed"]))
