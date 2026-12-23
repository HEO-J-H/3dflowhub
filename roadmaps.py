"""도구별 독학 로드맵 (/learn/roadmap/<도구>/) — '3ds Max 독학', '블렌더 기초 순서'처럼 큰 검색어의 입구 페이지.

이미 있는 기초 가이드를 4주 순서로 엮고, 주마다 목표와 따라 만들기를 붙인다 (2026-12-07, 방문 병목 대응 1번).
단축키 표는 확실한 것만 사람이 검수해 SHORTCUTS 에 넣는다 — AI 가 지어낸 단축키는 쓰지 않음.
저장: content/roadmaps/<slug>.json, AI 관리자가 하루 1개씩 남은 도구를 만든다.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import core

DIR = core.ROOT / "content" / "roadmaps"
TOOLS = ["3ds Max", "Blender", "Maya", "Unreal Engine", "Houdini", "ZBrush", "Substance 3D", "Unity", "V-Ray"]

# 검수한 기본 단축키 (기본 설정 기준). 도구를 추가할 때는 공식 문서로 확인한 것만.
SHORTCUTS = {
    "3ds Max": [("W / E / R", "이동 / 회전 / 크기"), ("Q", "선택 도구"), ("Z", "선택한 것 화면에 꽉 차게 (Zoom Extents Selected)"),
                ("Alt + W", "뷰포트 크게 / 원래대로"), ("F3", "와이어프레임 ↔ 셰이딩"), ("F4", "면 위에 엣지 함께 보기"),
                ("1 ~ 5", "Editable Poly 하위 요소 (점·엣지·경계·면·요소)"), ("Alt + X", "반투명 보기 (See-Through)"),
                ("Alt + Q", "선택한 것만 따로 보기 (Isolate)"), ("M", "재질 편집기"), ("F10", "렌더 설정"), ("Shift + Q", "빠른 렌더")],
    "Blender": [("G / R / S", "이동 / 회전 / 크기"), ("Tab", "편집 모드 ↔ 오브젝트 모드"), ("Shift + A", "새로 추가"),
                ("1 / 2 / 3", "편집 모드에서 점 / 엣지 / 면 선택"), ("E", "돌출 (Extrude)"), ("I", "인셋 (Inset)"),
                ("Ctrl + R", "루프 컷"), ("Ctrl + B", "베벨"), ("N", "오른쪽 사이드바"), ("Numpad .", "선택한 것 화면 가운데로"),
                ("Z", "보기 방식 원형 메뉴"), ("F12", "렌더")],
    "Maya": [("W / E / R", "이동 / 회전 / 크기"), ("Q", "선택 도구"), ("F", "선택한 것 화면에 꽉 차게"), ("A", "전체 화면에 꽉 차게"),
             ("4 / 5 / 6", "와이어프레임 / 셰이딩 / 텍스처 보기"), ("1 / 3", "부드럽게 미리보기 끄기 / 켜기"), ("Space (짧게)", "뷰 하나 ↔ 4분할"),
             ("F8", "오브젝트 ↔ 컴포넌트 선택"), ("F9 / F10 / F11", "점 / 엣지 / 면 선택"), ("Ctrl + D", "복제"), ("Ctrl + G", "그룹"),
             ("D (누른 채)", "피벗 옮기기")],
    "Unreal Engine": [("W / E / R", "이동 / 회전 / 크기"), ("F", "선택한 것에 카메라 맞추기"), ("G", "게임 화면 보기 (아이콘 숨김)"),
                      ("End", "선택한 것을 바닥에 붙이기"), ("Alt + 끌기", "끌면서 복제"), ("Ctrl + D", "복제"), ("H / Ctrl + H", "숨기기 / 모두 보이기"),
                      ("Alt + P", "에디터에서 플레이"), ("Esc", "플레이 끝내기"), ("Ctrl + Space", "콘텐츠 드로어 열기"),
                      ("우클릭 + W A S D", "뷰포트 날아다니기"), ("F11", "뷰포트 크게")],
}


def load_all() -> list[dict]:
    return [x for x in (core._load_json(f, None) for f in sorted(DIR.glob("*.json"))) if isinstance(x, dict)] if DIR.exists() else []


def make(tool: str) -> dict | None:
    import guides
    import projects
    cur = core.curation_state()
    gs = [g for g in guides.load_all() if g.get("tool") == tool and len(g.get("steps") or []) >= 4
          and cur.get("learn:" + g["id"]) != "hide"]
    if len(gs) < 12:
        return None
    menu = [{"id": g["id"], "name": g["name"], "group": g.get("group", "")} for g in gs][:160]
    out = core._parse_json(core.llm(
        f"Plan a 4-week self-study roadmap for a Korean beginner learning {tool} from zero. Use ONLY guide ids from this list, "
        f"3-6 per week, ordered from interface basics to modeling, materials, lighting/rendering: {json.dumps(menu, ensure_ascii=False)}\n"
        'Return JSON {"intro": 2 Korean sentences — who it is for and what they can make after 4 weeks, '
        '"weeks": [{"title": short Korean week title, "goal": one Korean sentence, "guide_ids": [ids]}] (exactly 4), '
        '"faq": [{"q": Korean question beginners search, "a": 1-2 Korean sentences}] (3 items, e.g. how long it takes, which version)}',
        system="You are a patient senior 3D instructor." + core.playbook("seo_writing", "humanize_ko", limit=7000),
        max_tokens=1600, json_mode=True)) or {}
    ids = {g["id"] for g in gs}
    weeks = []
    for w in (out.get("weeks") or [])[:4]:
        if not isinstance(w, dict):
            continue
        gid = [i for i in (w.get("guide_ids") or []) if i in ids][:6]
        if gid:
            weeks.append({"title": core.fix_terms(str(w.get("title", "")))[:40], "goal": core.fix_terms(str(w.get("goal", "")))[:160], "guide_ids": gid})
    if len(weeks) < 4:
        return None
    pj = [x["id"] for x in projects.load_all() if x.get("tool") == tool][:3]
    faq = [{"q": str(f.get("q", ""))[:80], "a": core.fix_terms(str(f.get("a", "")))[:240]}
           for f in out.get("faq") or [] if isinstance(f, dict) and f.get("q")][:3]
    return {"id": re.sub(r"[^a-z0-9]+", "-", tool.lower()).strip("-"), "tool": tool,
            "intro": core.fix_terms(str(out.get("intro", "")))[:300], "weeks": weeks, "projects": pj, "faq": faq,
            "at": datetime.now(timezone.utc).isoformat()}


def write(max_new: int = 1) -> list[str]:
    """아직 로드맵이 없는 도구부터 하루 1개."""
    if not core.background_ok(3):
        return []
    have = {x["tool"] for x in load_all()}
    done = []
    for tool in [t for t in TOOLS if t not in have][:max_new]:
        try:
            x = make(tool)
        except core.LLMBudgetExceeded:
            break
        if x:
            core._save_json(DIR / f"{x['id']}.json", x)
            done.append(tool)
    return done


if __name__ == "__main__":
    print(write(2))
