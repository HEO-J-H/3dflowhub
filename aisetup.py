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
                out.append({"id": x["full_name"].lower(), "area": area, "repo": x["full_name"], "url": x["html_url"],
                            "stars": x["stargazers_count"], "pushed": x["pushed_at"][:10],
                            "license": ((x.get("license") or {}).get("spdx_id") or "NONE").upper(),
                            "desc": (x.get("description") or "")[:240]})
    return out


def describe(cands: list[dict]) -> dict:
    lst = "\n".join(f'- {c["id"]} | {c["area"]} | {c["desc"]}' for c in cands)
    out = core._parse_json(core.llm(
        "These GitHub repos were found for 'building an AI-assisted 3D workflow'. Keep ONLY ones clearly useful for making 3D "
        "(DCC tools like Blender/Maya/Unreal/Houdini/3ds Max/Unity/Godot, 3D generation, 3D textures). Drop adult/NSFW, "
        "unrelated, spam, crypto. For each kept id return Korean: what (1 sentence, what it lets you do), need (what you need: "
        "e.g. 'Claude Desktop + Blender 4.x', 'NVIDIA GPU 12GB+'), level (쉬움|보통|어려움 for a 3D artist who is not a programmer). "
        'Return JSON {"items": {"<id>": {"what": "", "need": "", "level": ""}}}\n' + lst,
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
        part = [c for c in cands if c["area"] == area][:20]
        if not part:
            continue
        try:
            info.update(describe(part))
        except core.LLMBudgetExceeded:
            break
        except Exception as e:  # noqa: BLE001
            core.log.info("AI 3D 환경 설명 실패 (%s): %s", area, e)
    items = [{**c, **{k: str(v)[:200] for k, v in info[c["id"]].items() if k in ("what", "need", "level")}}
             for c in cands if c["id"] in info and info[c["id"]].get("what") and "참고" not in str(info[c["id"]]["what"])]
    res = []
    for area in AREAS:
        res += sorted([x for x in items if x["area"] == area], key=lambda x: -x["stars"])[:PER_AREA]
    if res:
        core._save_json(PATH, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "items": res})
    return len(res)


def load() -> list[dict]:
    return core._load_json(PATH, {}).get("items", [])


if __name__ == "__main__":
    print(refresh())
