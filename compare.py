"""주제별 툴 비교 (/compare/) — 같은 작업(최적화·UV·베이크·리깅·내보내기 …)을 툴마다 어디서·어떻게 하는지 한 장에.

다른 사이트는 툴 하나씩만 설명한다. 3dflowhub 는 '이 작업을 Blender·Max·Maya·Houdini·Unreal 에서 각각' 비교하고,
상황별 추천·툴 사이 넘기기(파이프라인) 팁·응용까지 묶는다 → 툴을 바꾸거나 여러 툴을 쓰는 실무자가 검색해 들어오는 페이지.
근거: 사이트에 이미 있는 기초 가이드·오류 해결(rag 검색) — 서로 어긋나지 않게. 저장: content/compare/*.json, 하루 상한.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import json
import re

import core

DIR = core.ROOT / "content" / "compare"
DAILY_MAX = 4
TOOLS = ["Blender", "3ds Max", "Maya", "Houdini", "Unreal Engine"]

# (slug, 한국어 제목, 비교할 작업 설명(영어, AI 지시용), 추가로 비교할 툴)
TOPICS: list[tuple[str, str, str, list[str]]] = [
    ("poly-reduction", "폴리곤 줄이기·최적화 (Decimate·ProOptimizer·Reduce)", "polygon reduction / mesh optimization and LOD creation", []),
    ("lod", "LOD 만들기", "creating LODs for real-time / game engines", []),
    ("retopology", "리토폴로지", "retopology of high-poly / scanned meshes", ["ZBrush"]),
    ("uv-unwrap", "UV 펴기", "UV unwrapping, seams, packing", []),
    ("texture-bake", "텍스처 베이크 (노멀·AO)", "baking normal / ambient occlusion maps from high to low poly", ["Substance 3D"]),
    ("pbr-material", "PBR 머티리얼 만들기", "building a PBR material (base color, roughness, metallic, normal)", ["Substance 3D"]),
    ("hard-surface", "하드서페이스 모델링 (베벨·불리언)", "hard-surface modeling with bevel and boolean workflows", []),
    ("sculpting", "스컬핑 기본", "digital sculpting basics (brushes, dynamic topology / remesh)", ["ZBrush"]),
    ("rigging", "캐릭터 리깅 기본", "basic character rigging: skeleton, skinning / weight painting", []),
    ("keyframe-animation", "키프레임 애니메이션·그래프 에디터", "keyframe animation and curve / graph editing", []),
    ("particles-vfx", "파티클·VFX", "particle systems and VFX (sparks, smoke, debris)", []),
    ("cloth-sim", "천 시뮬레이션", "cloth simulation setup", []),
    ("fluid-smoke", "연기·불·유체 시뮬레이션", "smoke, fire and fluid simulation", []),
    ("fbx-export", "FBX 내보내기 (게임 엔진용)", "exporting FBX for game engines: scale, axis, smoothing, animation", []),
    ("gltf-usd", "glTF·USD 내보내기·가져오기", "glTF and USD export / import", ["NVIDIA Omniverse"]),
    ("import-cleanup", "가져온 모델 정리 (스케일·노멀·중복 점)", "cleaning up imported models: scale, normals, merged vertices", []),
    ("lighting", "조명 기본 (3점 조명·HDRI)", "lighting basics: three-point lighting and HDRI", []),
    ("render-settings", "렌더 설정·노이즈 줄이기", "render settings and noise reduction / denoising", []),
    ("instancing", "인스턴싱·스캐터 (대량 배치)", "instancing and scattering many objects", []),
    ("cad-to-realtime", "CAD 데이터를 실시간 3D 로 (테셀레이션·경량화)", "converting CAD (STEP, CATIA, SolidWorks) into optimized "
     "real-time meshes: tessellation, decimation, hidden part removal, export to game engines", ["Pixyz Studio", "NVIDIA Omniverse"]),
    ("scripting", "스크립트로 반복 작업 자동화", "automating repetitive tasks with scripting (Python / MAXScript / VEX / Blueprint)", []),
]


def load_all() -> list[dict]:
    if not DIR.exists():
        return []
    return [x for x in (core._load_json(f, None) for f in sorted(DIR.glob("*.json"))) if isinstance(x, dict)]


EXTRA_PATH = core.ROOT / "memory" / "compare_topics.json"  # AI 가 보충한 비교 주제 (TOPICS 가 다 끝나면)


def grounded_index(guides: list[dict]) -> dict[str, str]:
    """원문 확인된 기초 가이드의 툴별 이름·제목·메뉴 경로 (소문자) — 비교표 대조용."""
    out: dict[str, str] = {}
    for g in guides:
        if g.get("checked_at") or g.get("grounded"):
            out[g["tool"].lower()] = out.get(g["tool"].lower(), "") + " | " + " ".join(
                [g.get("name", ""), g.get("title", ""), " ".join(g.get("menu_path") or [])]).lower()
    return out


def verified(x: dict, idx: dict[str, str]) -> bool:
    """비교표 각 툴의 가장 구체적인 메뉴 이름(6자 이상)이 원문 확인된 우리 가이드에 있으면 그 칸은 확인됨.
    확인 가능한 칸이 3개 이상이고 그중 2/3 이상 맞으면 보임 (2026-12-20 사장님 결정: 근거 없는 비교는 숨기고 확인되면 복귀). AI 안 씀."""
    known = hit = 0
    for r in x.get("rows") or []:
        t = idx.get(str(r.get("tool", "")).lower())
        if not t:
            continue
        terms = sorted((w.strip() for w in re.split(r"[>›→/,()·|]| - ", str(r.get("where", ""))) if re.search("[A-Za-z]", w)),
                       key=len, reverse=True)
        terms = [w for w in terms if len(w) >= 6]
        known += 1
        hit += bool(terms) and terms[0].lower() in t
    return known >= 3 and hit / known >= 2 / 3


def pending() -> list[tuple]:
    have = {x["id"] for x in load_all() if not x.get("qa_redo")}  # QA 가 6점 미만이면 다시 만들기
    extra = [tuple(t[:3]) + (list(t[3]) if len(t) > 3 else [],) for t in core._load_json(EXTRA_PATH, [])]
    return [t for t in TOPICS + extra if t[0] not in have]


def refill(n: int = 6) -> list[str]:
    """비교 주제가 바닥나면 실무에서 자주 비교하는 작업을 새로 고름 (AI 1회, 2026-12-01 남는 AI 여력 활용)."""
    if pending() or not core.background_ok(3):
        return []
    st = core.load_strategy()  # 실패해도 매 실행 다시 묻지 않게 6시간에 한 번 (12/03~04 하루 7~8회 헛호출)
    if st.get("compare_refill_at", "") > (datetime.now(timezone.utc) - timedelta(hours=6)).isoformat():
        return []
    st["compare_refill_at"] = datetime.now(timezone.utc).isoformat()
    core._save_json(core.STRATEGY_PATH, st)
    have = [x["title"] for x in load_all()] + [t[1] for t in core._load_json(EXTRA_PATH, [])]
    out = core._parse_json(core.llm(
        "Suggest practical 3D workflow tasks that artists compare across tools (Blender, 3ds Max, Maya, Houdini, Unreal, "
        "Unity, Substance, ZBrush, Cinema 4D). Already covered: " + json.dumps(have, ensure_ascii=False)
        + f"\nReturn JSON {{\"items\": [{{\"slug\": short-english-slug, \"title_ko\": Korean title, \"task\": English task description, "
          f"\"extra_tools\": [optional extra tools]}}]}} — {n} items, concrete tasks (e.g. hair grooming, baking normal maps).",
        system="You are a senior 3D pipeline TD.", max_tokens=900, json_mode=True)) or {}
    cur = core._load_json(EXTRA_PATH, [])
    ids = {t[0] for t in TOPICS} | {t[0] for t in cur} | {x["id"] for x in load_all()}
    added = []
    for it in out.get("items") or []:
        if not isinstance(it, dict):
            continue
        sl = re.sub(r"[^a-z0-9-]", "", str(it.get("slug", "")).lower())[:40]
        if not sl or sl in ids or not it.get("title_ko") or not it.get("task"):
            continue
        ids.add(sl)
        cur.append([sl, str(it["title_ko"])[:60], str(it["task"])[:200], [str(x) for x in (it.get("extra_tools") or [])][:3]])
        added.append(str(it["title_ko"]))
    if added:
        core._save_json(EXTRA_PATH, cur)
    return added


def make(slug: str, title: str, task: str, extra: list[str]) -> dict | None:
    tools = TOOLS + extra
    try:
        from guides import _site_context
        site = _site_context(f"{title} {task} " + " ".join(tools))
    except Exception:  # noqa: BLE001
        site = ""
    prompt = (site + f"Write a Korean comparison page: how to do this task in each tool — {task}.\n"
              f"Tools: {', '.join(tools)}.\n"
              "Use only well-established facts; keep official English menu / node / modifier names. If a tool has no "
              "native way, say so (and name the common plugin only if well known). Never invent version numbers.\n"
              "Return JSON:\n"
              ' "summary": 2 Korean sentences — what this task is and why the tools differ,\n'
              ' "rows": one per tool {"tool", "where": exact menu / modifier / node name, "how": 1-2 Korean sentences, '
              '"strength": Korean short phrase, "limit": Korean short phrase},\n'
              ' "pick": 3-4 {"case": Korean situation, "tool": tool name, "why": Korean reason},\n'
              ' "handoff": 2-4 Korean tips for moving this work between tools (export settings, scale, axis, naming),\n'
              ' "apply": 3 Korean ideas to apply / combine this in real projects,\n'
              ' "pitfalls": 2-4 Korean common mistakes → fix')
    try:
        data = core._parse_json(core.llm(prompt, system="You are a senior 3D technical director who uses every major DCC "
                                         "daily, writing precise Korean comparison pages." + core.playbook("common", "guide_writer", limit=6000) + core.playbook("seo_writing", "humanize_ko", limit=7000),
                                         max_tokens=2600, json_mode=True))
    except core.LLMBudgetExceeded:
        raise
    except Exception as e:  # noqa: BLE001
        core.log.warning("툴 비교 생성 실패 %s: %s", slug, e)
        return None
    rows = [r for r in data.get("rows") or [] if isinstance(r, dict) and r.get("tool") and r.get("where")]
    if len(rows) < 3 or not data.get("summary"):  # 비교가 안 되는 응답은 올리지 않음
        return None
    return {"id": slug, "title": title, "task": task, "summary": str(data["summary"]), "rows": rows,
            "pick": [p for p in data.get("pick") or [] if isinstance(p, dict) and p.get("case")],
            "handoff": [str(x) for x in data.get("handoff") or []], "apply": [str(x) for x in data.get("apply") or []],
            "pitfalls": [str(x) for x in data.get("pitfalls") or []],
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def write(max_new: int = 2) -> list[str]:
    """아직 없는 비교 페이지를 조금씩 (하루 상한)."""
    if not core.background_ok(max_new):
        return []
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    import scorecard  # 하루 상한은 품질 성적표가 스스로 조절 (기본 DAILY_MAX)
    left = scorecard.knob("compare_daily") - sum(1 for x in load_all() if x.get("at", "").startswith(today))
    done = []
    try:
        refill()
    except Exception as e:  # noqa: BLE001
        core.log.info("비교 주제 보충 실패: %s", e)
    for t in pending()[:max(0, min(max_new, left))]:
        try:
            x = make(*t)
        except core.LLMBudgetExceeded:
            break
        if x:
            core._save_json(DIR / f"{x['id']}.json", x)
            done.append(x["title"])
    return done
