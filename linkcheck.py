"""바깥 링크 생존 검사 — 무료 에셋·추천 자료·AI 3D 레이더의 원본 주소를 매일 조금씩 확인 (2026-12-08).

하루 MAX_PER_DAY 개, 오래 확인 안 한 것부터 → 수백 개라도 며칠에 한 바퀴. 2번 연속 안 열리면 '죽음'으로 보고
빌드에서 뺀다 (일시 장애로 멀쩡한 자료를 내리지 않게). 다시 열리면 자동으로 돌아온다.
기록: memory/linkcheck.json {"at": iso, "urls": {url: {"fails": n, "at": iso}}} — 스냅샷 파일(최신본 하나만, core.SNAPSHOT_FILES)
"""
from __future__ import annotations

from datetime import datetime, timezone

import core

PATH = core.ROOT / "memory" / "linkcheck.json"
MAX_PER_DAY = 120
DEAD_AFTER = 2


def _alive(url: str) -> bool:
    import showcase
    return showcase._alive(url)


def urls() -> list[str]:
    import aisetup
    import assets
    import radar
    res = core._load_json(core.ROOT / "content" / "resources.json", {}).get("items") or []
    return list(dict.fromkeys(x["url"] for x in assets.load() + radar.load() + res + aisetup.load() if str(x.get("url", "")).startswith("http")))


def run(max_n: int = MAX_PER_DAY, check=_alive) -> dict:
    st = core._load_json(PATH, {}).get("urls", {})
    todo = sorted(urls(), key=lambda u: st.get(u, {}).get("at", ""))[:max_n]  # 확인 안 한 것·오래된 것부터
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for u in todo:
        st[u] = {"fails": 0 if check(u) else st.get(u, {}).get("fails", 0) + 1, "at": now}
    core._save_json(PATH, {"at": now, "urls": st})
    return {"checked": len(todo), "dead": len(dead())}


def dead() -> set[str]:
    return {u for u, v in core._load_json(PATH, {}).get("urls", {}).items() if v.get("fails", 0) >= DEAD_AFTER}


def keep(items: list[dict]) -> list[dict]:
    """빌드용: 죽은 링크 자료를 뺀다."""
    d = dead()
    return [x for x in items if x.get("url") not in d] if d else items


if __name__ == "__main__":
    print(run())
