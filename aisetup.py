"""AI로 3D 작업 환경 만들기 (/ai-setup/) — MCP 연결·스킬·로컬 AI 3D 생성·ComfyUI·에이전트를 분야별로 모은다 (2026-12-08).

사장님: "AI를 활용해 제작하는 것에 관심이 많다 — 구축 방법 자료 수집". 범위는 3D 작업에 쓰는 것만 (AI 일반 에이전트 X: 주제 이탈·경쟁 과다).
GitHub 검색 → AI 1회로 3D 무관·성인·스팸 거르고 한국어 '무엇·필요한 것·난이도' → content/aisetup.json. 주 2회 갱신 (AI 분야별 1회, 5회).
링크만 소개하므로 라이선스는 표시만 한다 (가져다 쓰는 건 [[showcase._idea]] 기준).
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests

import core

PATH = core.ROOT / "content" / "aisetup.json"
AREAS = {
    "MCP 연결 (AI가 3D 툴을 직접 조작)": ["blender mcp", "unreal mcp", "maya mcp", "houdini mcp", "3ds max mcp", "godot mcp", "unity mcp"],
    "스킬·프롬프트 (Claude·Codex용 3D 지침)": ["blender skills", "threejs skills", "unreal skills"],
    "로컬 AI 3D 생성 (내 PC에서 이미지·글 → 3D)": ["image-to-3d", "text-to-3d", "hunyuan3d", "trellis 3d"],
    "ComfyUI 3D 워크플로": ["comfyui 3d", "comfyui texture"],
    "에이전트·자동화 (여러 단계를 AI가 이어서)": ["3d agent blender", "game agent unreal"],
    # 2026-12-13 사장님: 특정 도구가 아니라 공정 단계별로 폭넓게 (CAD·사진·최적화·UV·베이크·대량 처리)
    "3D 자동화 공정 (CAD·스캔·최적화·UV·베이크)": ["cad tessellation step", "photogrammetry pipeline", "mesh simplification lod",
                                             "auto uv unwrap", "texture baking automation", "retopology automatic", "ifc to gltf"],
}
PER_AREA = 8


def _search(q: str, since: str) -> list[dict]:
    hdr = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        hdr["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    try:
        r = requests.get("https://api.github.com/search/repositories", headers=hdr, timeout=20,
                         params={"q": f"{q} pushed:>{since} stars:>50", "sort": "stars", "per_page": 6})
        return r.json().get("items", []) if r.ok else []
    except requests.RequestException:
        return []


def candidates() -> list[dict]:
    since = (datetime.now(timezone.utc) - timedelta(days=180)).strftime("%Y-%m-%d")  # 반년 안에 관리된 것만
    out, have = [], set()
    for area, qs in AREAS.items():
        for q in qs:
            if not os.getenv("GITHUB_TOKEN"):
                time.sleep(6.5)  # 토큰 없으면 검색 1분 10회 제한
            for x in _search(q, since):
                if x["full_name"] in have or x.get("archived") or x.get("fork"):
                    continue
                have.add(x["full_name"])
                out.append({"id": x["full_name"].lower(), "area": area, "q": q, "repo": x["full_name"], "url": x["html_url"],
                            "stars": x["stargazers_count"], "pushed": x["pushed_at"][:10],
                            "license": ((x.get("license") or {}).get("spdx_id") or "NONE").upper(),
                            "desc": (x.get("description") or "")[:240]})
    return out


def pick(xs: list[dict], n: int) -> list[dict]:
    """검색어(툴)마다 별 많은 것 1개씩 먼저, 남는 자리는 별 순 — 별 순으로만 자르면 블렌더가 8자리를 다 차지해
    제목에 '마야 MCP'를 내걸고도 마야 MCP가 0개였음 (2026-12-20, 검색어 '마야 mcp' 노출 11·클릭 0)."""
    xs = sorted(xs, key=lambda x: -x["stars"])
    first, seen = [], set()
    for x in xs:
        if x.get("q") not in seen:
            seen.add(x.get("q"))
            first.append(x)
    return (first + [x for x in xs if x not in first])[:n]


def describe(cands: list[dict]) -> dict:
    lst = "\n".join(f'- {c["id"]} | {c["area"]} | {c["desc"]}' for c in cands)
    out = core._parse_json(core.llm(
        "These GitHub repos were found for 'building an AI-assisted 3D workflow'. Keep ONLY ones clearly useful for making 3D (including 3D asset pipelines: CAD/BIM conversion, photogrammetry, mesh optimization, UV, baking) "
        "(DCC tools like Blender/Maya/Unreal/Houdini/3ds Max/Unity/Godot, 3D generation, 3D textures). Drop adult/NSFW, "
        "unrelated, spam, crypto. For each kept id return Korean: what (1 sentence, what it lets you do), need (what you need: "
        "e.g. 'Claude Desktop + Blender 4.x', 'NVIDIA GPU 12GB+'), level (쉬움|보통|어려움 for a 3D artist who is not a programmer), idea (1 Korean sentence ONLY if it could clearly improve "
        "3dflowhub, a Korean AI-3D learning site — e.g. a guide topic or a site feature; else empty). "
        'Return JSON {"items": {"<id>": {"what": "", "need": "", "level": "", "idea": ""}}}\n' + lst,
        system="You are a senior technical artist. Output JSON only. Do not invent requirements you cannot infer; say '저장소 안내 참고' instead.",
        max_tokens=2500, json_mode=True)) or {}
    return out.get("items") or {}


def refresh() -> int:
    if not core.background_ok(3):
        return 0
    cands = candidates()
    if not cands:
        return 0
    info = {}
    for area in AREAS:  # 분야마다 1회 — 한 번에 넣으면 응답이 잘려 뒤쪽 분야가 비었음
        part = pick([c for c in cands if c["area"] == area], 20)
        if not part:
            continue
        try:
            info.update(describe(part))
        except core.LLMBudgetExceeded:
            break
        except Exception as e:  # noqa: BLE001
            core.log.info("AI 3D 환경 설명 실패 (%s): %s", area, e)
    items = [{**c, **{k: str(v)[:200] for k, v in info[c["id"]].items() if k in ("what", "need", "level", "idea")}}
             for c in cands if c["id"] in info and info[c["id"]].get("what") and "참고" not in str(info[c["id"]]["what"])]
    for x in items:
        x["risk"] = license_risk(x)
    res = []
    for area in AREAS:
        res += sorted(pick([x for x in items if x["area"] == area], PER_AREA), key=lambda x: -x["stars"])
    if res:
        core._save_json(PATH, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "items": res})
    return len(res)


OPEN = {"MIT", "APACHE-2.0", "BSD-2-CLAUSE", "BSD-3-CLAUSE", "ISC", "MPL-2.0", "UNLICENSE", "CC0-1.0", "GPL-2.0", "GPL-3.0",
        "LGPL-2.1", "LGPL-3.0", "AGPL-3.0", "ZLIB"}


def license_risk(x: dict, fetch=None) -> str:
    """방문자에게 보여 줄 라이선스 주의 문구 ('' = 표준 오픈소스). 표준이 아니면 LICENSE 원문에서 한국 제외·비상업 조항을 찾는다 (2026-12-08)."""
    lic = x.get("license", "NONE")
    if lic in OPEN:
        return ""
    if lic == "NONE":
        return "라이선스 표시 없음 — 원칙적으로 사용 권리가 없으니 만든 사람에게 확인"
    if fetch is None:
        def fetch(repo: str) -> str:
            import base64
            try:  # 파일 이름(LICENSE.txt·LICENSE.md 등)과 상관없이 GitHub가 찾아 준 라이선스 원문
                r = requests.get(f"https://api.github.com/repos/{repo}/license", timeout=15,
                                 headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"} if os.getenv("GITHUB_TOKEN") else {})
                return base64.b64decode(r.json().get("content", "")).decode("utf-8", "ignore") if r.ok else ""
            except (requests.RequestException, ValueError):
                return ""
    t = fetch(x["repo"]).upper()
    if "SOUTH KOREA" in t or "REPUBLIC OF KOREA" in t:
        return "라이선스가 한국을 사용 지역에서 제외 — 한국에서는 사용 권리가 보장되지 않음"
    if "NON-COMMERCIAL" in t or "NONCOMMERCIAL" in t:
        if "COMMERCIAL USE OF GENERATED" in t or "GENERATED ASSETS" in t:  # 프로그램은 비상업, 만든 결과물은 따로 허용하는 경우
            return "프로그램은 비상업용, 만든 결과물은 상업 사용 허용으로 적혀 있음 — 원문 확인"
        return "비상업용 라이선스 — 돈 버는 작업에는 쓸 수 없음"
    return "표준이 아닌 라이선스 — 사용 전 원문 확인"


# 검색에 안 잡히지만 사장님이 고른 항목 — refresh 가 덮어써도 load 에서 늘 붙는다 (stars 는 넣은 날 기준)
PINNED = [{
    "id": "call-me-sensei-app/angelo", "area": "에이전트·자동화 (여러 단계를 AI가 이어서)",
    "repo": "call-me-sensei-app/angelo", "url": "https://github.com/call-me-sensei-app/angelo",
    "stars": 294, "pushed": "2026-12-09", "license": "GPL-3.0",
    "desc": "Angelo by Call Me Sensei: AI-assisted 3D creation, built on Blender",
    "what": "AI 에이전트가 처음부터 들어간 Blender 5.3 수정판이에요. AI 없이 손으로도 쓸 수 있고 스튜디오용 도구가 더 들어 있어요. "
            "기존 Blender에 MCP를 붙이는 방식과 달리 설치 하나로 끝나요. 2026년 10월에 나온 신규 프로젝트이고, 속도 수치는 제작사 발표 기준이에요.",
    "need": "Windows·macOS (Linux 베타), 설치 파일은 angelo.studio 에서",
    "level": "쉬움",
    "risk": "라이선스 표기가 GitHub(GPL-3.0)와 사이트(GPL-2.0)에서 달라요 — 상업 작업 전 원문 확인",
    "idea": "'Blender + MCP 연결' 과 'AI 내장 Blender(Angelo)' 를 비교하는 한국어 가이드 — 설치 난이도·비용·할 수 있는 일",
}, {
    "id": "graphdeco-inria/gaussian-splatting", "area": "로컬 AI 3D 생성 (내 PC에서 이미지·글 → 3D)",
    "repo": "graphdeco-inria/gaussian-splatting", "url": "https://github.com/graphdeco-inria/gaussian-splatting",
    "stars": 24710, "pushed": "2025-10-17", "license": "NOASSERTION",
    "desc": "Original reference implementation of 3D Gaussian Splatting for Real-Time Radiance Field Rendering",
    "what": "사진·영상 여러 장으로 3D 장면을 만드는 가우시안 스플래팅의 원조 연구 코드예요(INRIA, SIGGRAPH 2023). "
            "기술의 출발점이라 배경을 이해하기 좋지만, 직접 돌리기는 어렵고 2025년 10월 이후 업데이트가 거의 없어요.",
    "need": "NVIDIA GPU(학습 시 VRAM 24GB 권장) + CUDA + COLMAP, 명령줄 작업",
    "level": "어려움",
    "risk": "연구·비상업용 전용 라이선스(Inria) — 상업 작업에 쓸 수 없어요. 상업용은 gsplat(Apache-2.0) 등을 확인",
    "idea": "사진으로 가우시안 스플래팅 만들기 입문 가이드 — 원조 코드는 배경, 실습은 SuperSplat·gsplat 같은 쉬운 도구로",
}]


def load() -> list[dict]:
    items = core._load_json(PATH, {}).get("items", [])
    have = {x["id"] for x in items}
    return items + [p for p in PINNED if p["id"] not in have]


if __name__ == "__main__":
    print(refresh())
