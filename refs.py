"""참고 페이지 — 검색으로 많이 찾아오는 두 가지를 '근거가 있는' 형태로 만든다.

① 오류 해결 (/fix/): 실제 오류 메시지 원문을 제목으로 — 원인 → 해결 순서 → 다시 안 생기게.
   Blender 파이썬 오류는 화면 없는 Blender 에서 '오류가 나는 코드'와 '고친 코드'를 실제로 실행해
   재현·해결을 확인한 뒤 ✔ 검증 표시 (recipe_check 워크플로가 실행).
② 버전별 바뀐 점 (/changes/): 공식 릴리스 노트 본문(+하위 페이지)을 근거로 한국어 정리 — 근거 없는 내용 금지.

저장: content/fixes/*.json, content/changes/*.json → build_site 가 페이지로. 하루 상한으로 몰아치기 방지.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests

import core

FIX_DIR = core.ROOT / "content" / "fixes"
CHANGE_DIR = core.ROOT / "content" / "changes"
FIXES_DAILY_MAX = 10
UA = {"User-Agent": "Mozilla/5.0 (3dflowhub reference builder)"}

# (도구, 오류 메시지 원문, 한국어 제목, 재현 {"bad": 오류가 나는 코드, "good": 고친 코드} 또는 None)
# 재현 코드는 --factory-startup 장면(Cube·Camera·Light)에서 화면 없이 실행된다.
FIXES: list[tuple[str, str, str, dict | None]] = [
    ("Blender", "RuntimeError: Operator bpy.ops.object.mode_set.poll() Context missing active object",
     "mode_set.poll() Context missing active object — 편집 모드 전환이 안 될 때",
     {"bad": "import bpy\nfor o in bpy.context.view_layer.objects: o.select_set(False)\nbpy.context.view_layer.objects.active = None\nbpy.ops.object.mode_set(mode='EDIT')",
      "good": "import bpy\ncube = bpy.data.objects['Cube']\nbpy.context.view_layer.objects.active = cube\ncube.select_set(True)\nbpy.ops.object.mode_set(mode='EDIT')\nbpy.ops.object.mode_set(mode='OBJECT')"}),
    ("Blender", "AttributeError: 'NoneType' object has no attribute 'data'",
     "'NoneType' object has no attribute 'data' — 활성 오브젝트가 없을 때",
     {"bad": "import bpy\nbpy.context.view_layer.objects.active = None\nprint(bpy.context.active_object.data)",
      "good": "import bpy\nobj = bpy.context.active_object or bpy.data.objects.get('Cube')\nif obj is not None:\n    print(obj.data)"}),
    ("Blender", "KeyError: 'bpy_prop_collection[key]: key \"Cube.001\" not found'",
     "bpy_prop_collection key not found — 이름으로 오브젝트를 못 찾을 때",
     {"bad": "import bpy\nprint(bpy.data.objects['Cube.001'])",
      "good": "import bpy\nobj = bpy.data.objects.get('Cube.001')\nprint('없음' if obj is None else obj.name)"}),
    ("Blender", "TypeError: Converting py args to operator properties: enum \"WRONG\" not found in",
     "enum not found — 오퍼레이터 옵션 값이 틀렸을 때",
     {"bad": "import bpy\nbpy.ops.object.select_all(action='WRONG')",
      "good": "import bpy\nbpy.ops.object.select_all(action='DESELECT')"}),
    ("Blender", "AttributeError: Calling operator \"bpy.ops.mesh.primitive_cube_ad\" error, could not be found",
     "operator could not be found — 오퍼레이터 이름 오타·애드온 미활성",
     {"bad": "import bpy\nbpy.ops.mesh.primitive_cube_ad()",
      "good": "import bpy\nbpy.ops.mesh.primitive_cube_add()"}),
    ("Blender", "TypeError: bpy_struct: item.attr = val: enum \"BADMODE\" not found in",
     "bpy_struct enum not found — 속성에 없는 값을 넣었을 때",
     {"bad": "import bpy\nbpy.context.scene.render.engine = 'BADMODE'",
      "good": "import bpy\nbpy.context.scene.render.engine = 'CYCLES'"}),
    ("Blender", "Error: Python: Traceback ... Add-on not loaded: missing bl_info or register()", "애드온 설치 후 켜지지 않을 때 (bl_info·register 누락)", None),
    ("Blender", "Normals are flipped (black faces / inverted shading)", "면이 검게 보이거나 음영이 뒤집힐 때 — 노멀 뒤집힘", None),
    ("Blender", "Cycles: CUDA error: Out of memory", "Cycles CUDA error: Out of memory — GPU 메모리 부족", None),
    ("Blender", "Textures are pink (missing image files)", "텍스처가 분홍색으로 나올 때 — 이미지 경로 끊김", None),
    ("Blender", "Boolean modifier produces no result or holes", "Boolean 모디파이어 결과가 비거나 구멍 날 때", None),
    ("Blender", "Scale is not applied (modifiers and bevel look wrong)", "베벨·모디파이어가 이상할 때 — 스케일 미적용", None),
    ("3ds Max", "-- Unknown property: \"xxx\" in undefined", "MAXScript Unknown property in undefined — 대상이 없을 때", None),
    ("3ds Max", "-- Type error: Call needs function or class, got: undefined", "MAXScript Call needs function or class, got: undefined", None),
    ("3ds Max", "-- Runtime error: Cannot set property on deleted node", "MAXScript 삭제된 노드에 접근할 때", None),
    ("3ds Max", "Missing external files (bitmap path not found)", "누락된 외부 파일(텍스처 경로) 해결", None),
    ("3ds Max", "Application error: 3ds Max has encountered a problem and must close", "3ds Max 가 강제 종료될 때 점검 순서", None),
    ("3ds Max", "V-Ray: Out of memory during light cache", "V-Ray 메모리 부족 — Light Cache 단계", None),
    ("3ds Max", "FBX export: smoothing groups not exported", "FBX 내보내기 스무딩 그룹 문제", None),
    ("Maya", "# Error: RuntimeError: No object matches name", "Maya No object matches name — 이름 불일치", None),
    ("Maya", "# Error: line 1: Cannot find procedure", "Maya MEL Cannot find procedure", None),
    ("Maya", "Viewport 2.0 shows black or flickering objects", "Viewport 2.0 검게·깜빡이게 보일 때", None),
    ("Maya", "Arnold render is black or noisy", "Arnold 렌더가 검거나 노이즈가 심할 때", None),
    ("Unreal Engine", "Lighting needs to be rebuilt", "Lighting needs to be rebuilt 메시지 해결", None),
    ("Unreal Engine", "Shader compilation stuck (Compiling Shaders)", "셰이더 컴파일이 끝나지 않을 때", None),
    ("Unreal Engine", "Out of video memory trying to allocate a rendering resource", "Out of video memory — GPU 메모리 부족", None),
    ("Unreal Engine", "Nanite mesh not displaying correctly", "Nanite 메시가 이상하게 보일 때", None),
    ("Unreal Engine", "Failed to package project (UATHelper error)", "프로젝트 패키징 실패 (UATHelper) 점검", None),
    ("Houdini", "Error: Invalid source (Copy to Points / Object Merge)", "Houdini Invalid source 오류", None),
    ("Houdini", "VEX error: Read-only expression given for read/write parameter", "VEX Read-only expression 오류", None),
    ("Substance 3D", "Substance Painter: baking produces artifacts or black areas", "Substance Painter 베이킹 얼룩·검은 부분", None),
    ("ZBrush", "ZBrush: Divide button greyed out (cannot subdivide)", "ZBrush Divide 가 비활성일 때", None),
    ("NVIDIA Omniverse", "Omniverse Launcher no longer available (deprecated)", "Omniverse 런처가 없어졌을 때 — 지금 설치하는 법", None),
    ("NVIDIA Omniverse", "USD export has missing textures in Omniverse", "USD 로 보냈더니 텍스처가 없을 때", None),
]

# (도구, 버전, 공식 릴리스 노트 주소)
CHANGES: list[tuple[str, str, str]] = [
    ("Blender", "4.2 LTS", "https://developer.blender.org/docs/release_notes/4.2/"),
    ("Blender", "4.3", "https://developer.blender.org/docs/release_notes/4.3/"),
    ("Blender", "4.4", "https://developer.blender.org/docs/release_notes/4.4/"),
    ("Blender", "4.5 LTS", "https://developer.blender.org/docs/release_notes/4.5/"),
    ("Blender", "5.0", "https://developer.blender.org/docs/release_notes/5.0/"),
    ("Blender", "5.1", "https://developer.blender.org/docs/release_notes/5.1/"),
    ("Houdini", "20.5", "https://www.sidefx.com/docs/houdini/news/20_5/"),
    ("Houdini", "21", "https://www.sidefx.com/docs/houdini/news/21/"),
    ("Godot", "4.x 최신", "https://godotengine.org/releases/"),
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def rid(*parts: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", " ".join(parts).lower()).strip("-")[:50]
    return base + "-" + hashlib.md5("|".join(parts).encode()).hexdigest()[:5]


TOPICS_PATH = core.ROOT / "memory" / "ref_topics.json"   # AI 가 보강한 오류 주제 (FIXES 에 더해짐)
REFILL_BELOW = 8      # 남은 오류 주제가 이보다 적으면 새 주제를 만든다
TOOLS = ["Blender", "3ds Max", "Maya", "Unreal Engine", "Houdini", "ZBrush", "Substance 3D", "NVIDIA Omniverse"]


def all_fixes() -> list[tuple]:
    extra = [tuple(x) + (None,) for x in core._load_json(TOPICS_PATH, []) if isinstance(x, list) and len(x) == 3]
    known = {(t[0], t[1].lower()) for t in FIXES}
    return FIXES + [t for t in extra if (t[0], t[1].lower()) not in known]


def pending_fixes() -> list[tuple]:
    have = {f.stem for f in FIX_DIR.glob("*.json")} if FIX_DIR.exists() else set()
    return [t for t in all_fixes() if rid(t[0], t[1]) not in have]


def refill_topics(n: int = 16) -> list[str]:
    """남은 오류 주제가 적으면, 실제로 자주 보는 오류 메시지 원문을 도구별로 새로 고른다 (AI 1회).
    원문처럼 보이지 않는 것(너무 짧거나 문장형)은 버리고, 이미 있는 것과 겹치면 뺀다."""
    if len(pending_fixes()) >= REFILL_BELOW or not core.background_ok(2):
        return []
    have = [t[1] for t in all_fixes()]
    try:  # 실제로 사이트에 들어온 검색어 중 오류·문제 관련 (Search Console) — 이미 찾는 사람이 있는 주제부터 (2026-12-01)
        import gsc
        hints = [q for q in gsc.top_queries(60) if re.search(r"error|fail|crash|오류|에러|안\s?됨|안\s?되|깨짐|멈춤|느림|not working|missing", q, re.I)][:15]
    except Exception:  # noqa: BLE001
        hints = []
    prompt = (("Our visitors searched these (prefer topics matching them): " + json.dumps(hints, ensure_ascii=False) + "\n" if hints else "")
              + "List real, frequently searched error messages or symptoms 3D artists hit in these tools: "
              + ", ".join(TOOLS) + ".\nAlready covered (do not repeat): " + json.dumps(have[-80:], ensure_ascii=False)
              + f"\nReturn JSON {{\"items\": [{{\"tool\": one of the tools, \"error\": the exact message text as shown "
                f"(or the precise symptom in English), \"title_ko\": Korean page title with the message first}}]}} — {n} items, "
                "spread across tools, only messages you are confident are real.")
    out = _ask(prompt, 1600)
    added = []
    cur = core._load_json(TOPICS_PATH, [])
    seen = {x.lower() for x in have}
    for it in out.get("items") or []:
        if not isinstance(it, dict):
            continue
        tool, err, title = str(it.get("tool", "")), str(it.get("error", "")).strip(), str(it.get("title_ko", "")).strip()
        if tool not in TOOLS or len(err) < 12 or len(title) < 6 or err.lower() in seen:
            continue
        if len(error_phrase(err).split()) >= 4 and not error_seen(err, tool):  # 실제 글에서 못 찾은 문구 = 지어냈을 수 있음 (2026-12-20)
            continue
        seen.add(err.lower())
        cur.append([tool, err[:200], title[:80]])
        added.append(f"{tool}: {err[:60]}")
    if added:
        core._save_json(TOPICS_PATH, cur[-400:])
    return added


def load(kind: str) -> list[dict]:
    d = FIX_DIR if kind == "fix" else CHANGE_DIR
    out = []
    for f in sorted(d.glob("*.json")) if d.exists() else []:
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


# ─────────────────────────── 근거 텍스트 ───────────────────────────
def page_text(url: str, limit: int = 14000, follow: int = 8) -> str:
    """공식 페이지 본문 + 같은 경로 아래 하위 페이지 몇 개 (Blender 릴리스 노트는 분야별 하위 페이지로 나뉨)."""
    from bs4 import BeautifulSoup

    def one(u: str) -> tuple[str, list[str]]:
        try:
            r = requests.get(u, headers=UA, timeout=20)
            if not r.ok:
                return "", []
        except requests.RequestException:
            return "", []
        soup = BeautifulSoup(r.text, "html.parser")
        links = [urljoin(u, a["href"]).split("#")[0] for a in soup.select("a[href]")]
        for t in soup(["script", "style", "nav", "header", "footer", "aside"]):
            t.decompose()
        main = soup.find("main") or soup.find("article") or soup.body or soup
        return re.sub(r"\s+", " ", main.get_text(" ", strip=True)), links

    text, links = one(url)
    subs = [l for l in dict.fromkeys(links) if l.startswith(url) and l.rstrip("/") != url.rstrip("/")][:follow]
    for s in subs:
        if len(text) >= limit:
            break
        t, _ = one(s)
        text += f"\n[{s.rsplit('/', 2)[-2]}] " + t
    return text[:limit]


# ─────────────────────────── 생성 ───────────────────────────
def _ask(prompt: str, tokens: int = 1800) -> dict:
    try:
        return core._parse_json(core.llm(prompt, system="You are a senior 3D technical director writing precise Korean help pages."
                                         + core.playbook("common", "guide_writer", limit=6000) + core.playbook("seo_writing", "humanize_ko", limit=7000), max_tokens=tokens, json_mode=True))
    except core.LLMBudgetExceeded:
        raise
    except Exception as e:
        core.log.warning("참고 페이지 생성 실패: %s", e)
        return {}


def make_fix(tool: str, error: str, title: str, repro: dict | None) -> dict | None:
    from guides import _site_context
    site = _site_context(f"{tool} {error} {title}")
    prompt = site + (
        f"Write a Korean troubleshooting page for this {tool} error message:\n{error}\n"
        + (f"Verified reproduction (Blender, headless): this code raises the error:\n{repro['bad']}\n"
           f"and this fixed code runs without error:\n{repro['good']}\nExplain using exactly this cause and fix.\n" if repro else
           "Use only well-established, version-independent facts. If unsure about a detail, leave it out.\n")
        + "Keep official English UI/API names. Return JSON:\n"
          ' "summary": 1-2 sentences — what the message means,\n'
          ' "causes": 2-4 strings — common causes (most likely first),\n'
          ' "steps": 3-7 strings — how to fix, in order (menu paths / code),\n'
          ' "check": 1-2 strings — how to confirm it is fixed,\n'
          ' "prevent": 1-3 strings — how to avoid it next time,\n'
          ' "keywords": up to 5 Korean search phrases people type for this problem'
    )
    out = _ask(prompt)
    if not out.get("steps") or len(out.get("causes") or []) < 1:
        return None
    fx = core.fix_terms
    lst = lambda k, n: [fx(str(x)) for x in (out.get(k) or []) if x][:n]  # noqa: E731
    return {"id": rid(tool, error), "kind": "fix", "tool": tool, "error": error, "title": fx(title),
            "summary": fx(str(out.get("summary", ""))), "causes": lst("causes", 4), "steps": lst("steps", 7),
            "check": lst("check", 2), "prevent": lst("prevent", 3), "keywords": lst("keywords", 5),
            "repro": repro, "verified": None, "at": _now()}


def make_change(tool: str, version: str, url: str) -> dict | None:
    src = page_text(url)
    if len(src) < 600:
        core.log.warning("릴리스 노트를 읽지 못함: %s", url)
        return None
    prompt = (
        f"Official release notes of {tool} {version} (ground truth — use ONLY facts in this text):\n{src}\n\n"
        "Write a Korean summary for working artists. Return JSON:\n"
        ' "summary": 2-3 sentences — the most important changes,\n'
        ' "highlights": 6-12 {"area": e.g. Modeling/Rendering/Animation/Python API, "change": what changed, '
        '"why": one line — what it means for an artist},\n'
        ' "breaking": up to 5 strings — things that may break old files/scripts/add-ons (empty if none in the text),\n'
        ' "keywords": up to 5 Korean search phrases'
    )
    out = _ask(prompt, 2600)
    hl = [h for h in (out.get("highlights") or []) if isinstance(h, dict) and h.get("change")]
    if len(hl) < 4:
        return None
    fx = core.fix_terms
    return {"id": rid(tool, version), "kind": "change", "tool": tool, "version": version, "source": url,
            "title": f"{tool} {version} 바뀐 점 정리", "summary": fx(str(out.get("summary", ""))),
            "highlights": [{"area": str(h.get("area", ""))[:30], "change": fx(str(h["change"]))[:300],
                            "why": fx(str(h.get("why", "")))[:200]} for h in hl[:12]],
            "breaking": [fx(str(x)) for x in (out.get("breaking") or []) if x][:5],
            "keywords": [str(x) for x in (out.get("keywords") or [])][:5], "at": _now()}


def write(max_fixes: int = 2, max_changes: int = 1) -> list[str]:
    """아직 없는 페이지를 조금씩 (오류 해결은 하루 상한, 바뀐 점은 남은 것부터)."""
    if not core.background_ok(max_fixes + max_changes):
        return []
    refilled = refill_topics()  # 주제가 바닥나기 전에 스스로 보강
    have = {f.stem for d in (FIX_DIR, CHANGE_DIR) if d.exists() for f in d.glob("*.json")}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    made_today = sum(1 for x in load("fix") if x.get("at", "").startswith(today))
    done = []
    for t in pending_fixes()[:max(0, min(max_fixes, FIXES_DAILY_MAX - made_today))]:
        try:
            p = make_fix(*t)
        except core.LLMBudgetExceeded:
            break
        if p:
            core._save_json(FIX_DIR / f"{p['id']}.json", p)
            done.append(p["title"])
    for t in [t for t in CHANGES if rid(t[0], t[1]) not in have][:max_changes]:
        try:
            p = make_change(*t)
        except core.LLMBudgetExceeded:
            break
        if p:
            core._save_json(CHANGE_DIR / f"{p['id']}.json", p)
            done.append(p["title"])
    if refilled:
        done.append(f"오류 주제 {len(refilled)}개 보강")
    return done


# ─────────────────────────── Blender 재현 검증 ───────────────────────────
def _fix_len(x: dict) -> int:
    return sum(len(str(x.get(k) or "")) for k in ("summary", "causes", "steps", "check", "prevent", "variants", "faq"))


def fix_needs_work(x: dict, min_len: int = 1400) -> bool:
    """보강 '완료' 기준 = 보강 형식(비슷한 다른 경우)을 갖춤. 형식이 모자라 저장 못 한 글은 2번까지 다시 시도 (2026-12-10:
    길이만 보면 보강한 글도 '짧음'으로 잡히고, improved_at 만 보면 실패한 11개가 영영 얇은 채로 남았음)."""
    if x.get("variants") or _fix_len(x) >= min_len:
        return False
    return int(x.get("improve_tries") or (1 if x.get("improved_at") else 0)) < 2


def improve_fixes(max_n: int = 8, min_len: int = 1400) -> list[str]:
    """짧은(얇은) 오류 해결 글부터 보강 — 원인 구별법·자세한 순서·비슷한 다른 경우·FAQ (애드센스 '가치 낮은 콘텐츠' 대응, 2026-12-08).
    완료 기준은 fix_needs_work. 형식이 모자라면 저장하지 않고 시도 횟수만 올림 (2번까지)."""
    if not core.background_ok(max_n + 2):
        return []
    todo = sorted((x for x in load("fix") if fix_needs_work(x, min_len)
                   and not (x.get("error_checked_at") and not x.get("error_source"))),  # 실재 확인 안 된 문구엔 AI 안 씀
                  key=_fix_len)[:max_n]
    done = []
    for x in todo:
        out = _ask(
            f"Improve this Korean troubleshooting page for {x['tool']} error: {x['error']}. Keep facts conservative and "
            "only well-established; keep English UI names and exact menu paths. Never invent menu items, node parameters or error texts — if unsure, say the location may differ by version; when an identifier differs by version, name the version. Current JSON:\n"
            + json.dumps({k: x.get(k) for k in ("title", "summary", "causes", "steps", "check", "prevent")}, ensure_ascii=False)
            + "\nReturn JSON with keys: summary (100-160 Korean chars: symptom + main cause + fix), "
              'causes (3-4 strings, each "원인 — 어떻게 알아보는지"), steps (4-7 detailed steps with menu paths/shortcuts), '
              "check (2-3), prevent (2-3), variants (2-3 strings: similar symptom with a different cause → what to do), "
              'faq (2 items {"q","a"} beginners search)', tokens=2200)
        fx = core.fix_terms
        lst = lambda k, lo: [fx(str(v)) for v in (out.get(k) or []) if str(v).strip()] if len(out.get(k) or []) >= lo else None
        new = dict(x, improved_at=_now(), improve_tries=int(x.get("improve_tries") or (1 if x.get("improved_at") else 0)) + 1)
        parts = {"causes": lst("causes", 3), "steps": lst("steps", 4), "check": lst("check", 2), "prevent": lst("prevent", 2),
                 "variants": lst("variants", 2)}
        mixed = bool(re.search(r"[\u4e00-\u9fff]", json.dumps(out, ensure_ascii=False)))  # 중국어가 섞여 나오면 버림 (2026-12-10 점검에서 3건)
        if parts["causes"] and parts["steps"] and not mixed:  # 핵심 두 칸이 제대로 와야 저장
            new.update({k: v for k, v in parts.items() if v})
            if 60 <= len(str(out.get("summary", ""))) <= 200:
                new["summary"] = fx(str(out["summary"]))
            faq = [{"q": str(f.get("q", ""))[:80], "a": fx(str(f.get("a", "")))[:240]} for f in out.get("faq") or []
                   if isinstance(f, dict) and f.get("q") and f.get("a")][:2]
            if faq:
                new["faq"] = faq
            done.append(x["id"])
        core._save_json(FIX_DIR / f"{x['id']}.json", new)
    return done


def run_repro(code: str, timeout: int = 120) -> tuple[bool, str]:
    """화면 없는 Blender 에서 코드를 실행 → (오류 없이 끝났나, 오류 메시지)."""
    import recipes
    exe = recipes.blender_bin()
    if not exe:
        return None, "Blender 없음"
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "t.py"
        f.write_text("import sys, traceback\ntry:\n" + "\n".join("    " + l for l in code.splitlines())
                     + "\nexcept Exception:\n    traceback.print_exc()\n    sys.exit(3)\n", encoding="utf-8")
        try:
            r = subprocess.run([exe, "-b", "--factory-startup", "--python-exit-code", "4", "--python", str(f)],
                               capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return False, "시간 초과"
        return r.returncode == 0, (r.stdout + r.stderr)[-1500:]


def verify_fixes(limit: int = 20) -> list[str]:
    """재현 코드가 있는 오류 페이지: 나쁜 코드는 그 오류로 실패하고, 고친 코드는 성공해야 ✔."""
    out = []
    for p in [p for p in load("fix") if p.get("repro") and p.get("verified") is None][:limit]:
        bad_ok, bad_log = run_repro(p["repro"]["bad"])
        if bad_ok is None:
            return out
        good_ok, good_log = run_repro(p["repro"]["good"])
        key = re.split(r"[:(]", p["error"], 1)[0].strip()  # 예: RuntimeError, AttributeError
        reproduced = (bad_ok is False) and key.split()[0] in bad_log
        p["verified"] = bool(reproduced and good_ok)
        p["verify_log"] = {"bad": bad_log[-400:], "good": good_log[-300:], "at": _now()}
        core._save_json(FIX_DIR / f"{p['id']}.json", p)
        out.append(f"{'✔' if p['verified'] else '✘'} {p['title']}")
    return out


if __name__ == "__main__":
    import sys
    if "--verify" in sys.argv:
        print(verify_fixes())
    else:
        print(write(int(sys.argv[1]) if len(sys.argv) > 1 else 2))


# ─────────────────────────── 오류 문구 실재 확인 (2026-12-20) ───────────────────────────
# AI 가 떠올린 오류 문구 중엔 그럴듯하게 지어낸 것이 섞임 → 공개 Q&A·공식 포럼·GitHub 이슈 본문에 그 문구가 실제로 있는지 확인.
# 찾으면 error_source(주소)를 남기고 검색 색인 대상(build_site.fix_indexed). 못 찾으면 색인 제외 그대로 (지우지는 않음).
FORUMS = {"Blender": ["https://devtalk.blender.org", "https://blenderartists.org"],
          "Unreal Engine": ["https://forums.unrealengine.com"], "Godot": ["https://forum.godotengine.org"]}
SE_SITES = {"Blender": ["blender", "stackoverflow"], "Unreal Engine": ["gamedev", "stackoverflow"]}


def error_phrase(err: str) -> str:
    """검색·대조용 핵심 문구: 앞 꾸밈('# Error:', '--', 'Error: Python:') 과 따옴표 속 예시값을 빼고 앞 8단어."""
    s = re.sub(r"^\s*(#\s*)?(--\s*)?((Error|Warning|Runtime error|Python)\s*:\s*)*", "", err, flags=re.I)
    s = re.split(r"[\"'“”]", s)[0] if len(re.split(r"[\"'“”]", s)[0].split()) >= 4 else re.sub(r"[\"'“”][^\"'“”]*[\"'“”]", " ", s)
    s = re.sub(r"\(.*?\)|\.\.\.|…", " ", s)
    return " ".join(re.findall(r"[\w.:]+", s)[:8]).strip(" .:")


def _norm(t: str) -> str:
    return " ".join(re.findall(r"[\w.:]+", re.sub(r"<[^>]+>", " ", __import__("html").unescape(t or "")).lower()))


def _hits(phrase: str, tool: str) -> list[tuple[str, str]]:
    """(주소, 본문 조각) 후보 — Stack Exchange · Discourse 포럼 · GitHub 이슈."""
    out, q = [], f'"{phrase}"'
    for site in SE_SITES.get(tool, ["stackoverflow"]):
        try:
            r = requests.get("https://api.stackexchange.com/2.3/search/excerpts", timeout=20,
                             params={"order": "desc", "sort": "relevance", "q": phrase, "site": site, "pagesize": 10})
            out += [(f"https://{site}.stackexchange.com/q/{x.get('question_id')}" if site != "stackoverflow"
                     else f"https://stackoverflow.com/q/{x.get('question_id')}", f"{x.get('title', '')} {x.get('excerpt', '')} {' '.join(x.get('tags') or [])}")
                    for x in r.json().get("items", [])] if r.ok else []
        except (requests.RequestException, ValueError):
            pass
    for base in FORUMS.get(tool, []):
        try:
            r = requests.get(f"{base}/search.json", params={"q": q}, headers=UA, timeout=20)
            out += [(f"{base}/t/{x.get('topic_id')}", x.get("blurb", "")) for x in r.json().get("posts", [])] if r.ok else []
        except (requests.RequestException, ValueError):
            pass
    tok = __import__("os").getenv("GITHUB_TOKEN")
    if tok:
        try:
            r = requests.get("https://api.github.com/search/issues", params={"q": f"{q} in:title,body", "per_page": 10},
                             headers={"Authorization": f"Bearer {tok}"}, timeout=20)
            out += [(x["html_url"], f"{x.get('title', '')} {x.get('body') or ''}") for x in r.json().get("items", [])] if r.ok else []
        except (requests.RequestException, ValueError):
            pass
    return out


TOOL_WORDS = {"3ds Max": r"3ds ?max|maxscript|autodesk", "Maya": r"\bmaya\b|pymel|\bmel\b", "Blender": r"blender|\bbpy\b|mathutils",
              "Unreal Engine": r"unreal|\bue[45]\b", "Houdini": r"houdini|sidefx", "NVIDIA Omniverse": r"omniverse|isaac|\busd\b",
              "ZBrush": r"zbrush|pixologic", "Substance 3D": r"substance", "Unity": r"unity"}


def _about(tool: str, url: str, text: str) -> bool:
    """그 프로그램 이야기인지 — GitHub·StackOverflow 는 아무 프로그램이나 섞여 있어 'Permission denied' 류가 남의 저장소에 걸렸음 (12/23: 20개 중 여러 개)."""
    if "github.com" not in url and "//stackoverflow.com" not in url:
        return True  # 그 프로그램 전용 포럼
    return bool(re.search(TOOL_WORDS.get(tool, re.escape(tool)), f"{url} {text}", re.I))


def error_seen(err: str, tool: str, hits=None) -> str:
    """오류 문구가 실제 글 본문에 있으면 그 주소, 없으면 ''. 핵심 문구가 4단어 미만(증상 설명 등)이면 판단 안 함('')."""
    phrase = error_phrase(err)
    if len(phrase.split()) < 4:
        return ""
    want = _norm(phrase)
    for url, text in (hits if hits is not None else _hits(phrase, tool)):
        if want in _norm(text) and _about(tool, url, text):
            return url
    return ""


def fix_hidden(x: dict, searched: set[str] | frozenset = frozenset()) -> bool:
    """오류 문구를 실제 출처(포럼·이슈)와 대조했는데 못 찾았고, 실행 확인도 검색 노출도 없는 글 — 사이트에서 숨김 (2026-12-20 사장님 결정).
    파일은 지우지 않음: 나중에 출처가 확인되면(error_source) 자동으로 다시 보임."""
    return bool(x.get("error_checked_at") and not x.get("error_source") and not x.get("verified") and not x.get("checked_at")
                and f"https://3dflowhub.kr/fix/{x['id']}/" not in searched)


def check_errors(limit: int = 15) -> list[str]:
    """아직 확인 안 한 오류 해결 글의 문구를 실제 출처와 대조 (하루 1회 정도 — 외부 API 호출 아끼기)."""
    done = []
    for x in [x for x in load("fix") if not x.get("error_checked_at")][:limit]:
        src = error_seen(x["error"], x["tool"])
        x["error_checked_at"] = _now()
        if src:
            x["error_source"] = src
        core._save_json(FIX_DIR / f"{x['id']}.json", x)
        done.append(("✔ " if src else "· ") + x["title"][:50])
        __import__("time").sleep(1.5)
    return done
