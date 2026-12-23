"""따라 만들기 프로젝트 (/projects/) — 기초 가이드 4~6개를 엮어 결과물 하나를 완성하는 코스.

기능 하나씩 배우는 가이드만 있으면 '그래서 뭘 만들지'가 안 남는다 (2026-12-06 방향 제시 1번).
AI 관리자가 도구별로 이미 있는 가이드 목록에서 순서를 정하고, 각 단계에서 이 프로젝트에 그 기능을 어떻게 쓰는지 쓴다.
없는 가이드는 쓰지 않음(목록 안의 id 만). 저장: content/projects/*.json, 하루 1개.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import core

DIR = core.ROOT / "content" / "projects"
DAILY_MAX = 1
# 12/22: 한국어 자료가 거의 없는 틈새 도구를 앞에 — 같은 개수면 앞쪽부터 만들어 틈새에서 '결과물 나오는 실습'을 먼저 쌓음
TOOLS = ["AI 3D", "Pixyz Studio", "가우시안 스플래팅", "NVIDIA Omniverse", "3D 자동화 공정", "3ds Max", "Blender", "Maya", "Houdini", "Unreal Engine", "ZBrush", "Substance 3D"]


def load_all() -> list[dict]:
    """숨긴 가이드 단계는 빼고, 4단계 미만이 되면 내보내지 않음 — 숨긴 가이드 링크로 배포가 9시간 멈춤 (12/23)."""
    cur, out = core.curation_state(), []
    for f in sorted(DIR.glob("*.json")):
        x = core._load_json(f, None)
        if isinstance(x, dict):
            x["steps"] = [s for s in x.get("steps") or [] if cur.get("learn:" + s["guide_id"]) != "hide"]
            if len(x["steps"]) >= 4:
                out.append(x)
    return out


def _next_tool() -> str:
    have = [x.get("tool") for x in load_all()]
    return min(TOOLS, key=lambda t: (have.count(t), TOOLS.index(t)))


def make(tool: str) -> dict | None:
    import guides
    cur = core.curation_state()
    gs = [g for g in guides.load_all() if g.get("tool") == tool and len(g.get("steps") or []) >= 4
          and cur.get("learn:" + g["id"]) != "hide"]
    if len(gs) < 6:
        return None
    menu = [{"id": g["id"], "name": g["name"], "group": g.get("group", ""), "title": g["title"]} for g in gs][:120]
    done = [x["title"] for x in load_all() if x.get("tool") == tool]
    out = core._parse_json(core.llm(
        f"Design one beginner follow-along project for {tool} that ends with a finished result (e.g. a chair, a room render, "
        f"a stylized character head). Use ONLY guides from this list, 4-6 of them, in a sensible order: {json.dumps(menu, ensure_ascii=False)}\n"
        f"Already done (pick a different result): {json.dumps(done, ensure_ascii=False)}\n"
        'Return JSON {"slug": short-english-slug, "title": Korean title (the result), "goal": one Korean sentence — what you will have at the end, '
        '"level": "입문"|"초급", "minutes": total minutes (number), '
        '"steps": [{"guide_id": id from the list, "do": 1-2 Korean sentences — what to do with that feature IN THIS project}], '
        '"finish": 2-3 Korean tips to finish and show it off}',
        system="You are a friendly senior 3D instructor who designs short practical courses."
               + core.playbook("seo_writing", "humanize_ko", limit=7000),
        max_tokens=1400, json_mode=True)) or {}
    ids = {g["id"] for g in gs}
    steps = [{"guide_id": s["guide_id"], "do": core.fix_terms(str(s.get("do", "")))[:300]}
             for s in out.get("steps") or [] if isinstance(s, dict) and s.get("guide_id") in ids]
    sl = re.sub(r"[^a-z0-9-]", "", str(out.get("slug", "")).lower())[:40]
    if not (4 <= len(steps) <= 7) or not sl or not out.get("title"):
        return None
    return {"id": f"{re.sub(r'[^a-z0-9]+', '-', tool.lower()).strip('-')}-{sl}", "tool": tool,
            "title": core.fix_terms(str(out["title"]))[:80], "goal": core.fix_terms(str(out.get("goal", "")))[:200],
            "level": out.get("level") if out.get("level") in ("입문", "초급") else "입문",
            "minutes": int(out.get("minutes") or 0) if str(out.get("minutes", "")).isdigit() else 0,
            "steps": steps, "finish": [core.fix_terms(str(x))[:200] for x in (out.get("finish") or [])][:3],
            "at": datetime.now(timezone.utc).isoformat()}


def write(max_new: int = 1) -> list[str]:
    if not core.background_ok(3):
        return []
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if sum(1 for x in load_all() if x.get("at", "").startswith(today)) >= DAILY_MAX:
        return []
    done = []
    for _ in range(max_new):
        try:
            x = make(_next_tool())
        except core.LLMBudgetExceeded:
            break
        if x and not (DIR / f"{x['id']}.json").exists():
            core._save_json(DIR / f"{x['id']}.json", x)
            done.append(x["title"])
    return done


if __name__ == "__main__":
    print(write(1))
