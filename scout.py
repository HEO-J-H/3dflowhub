"""이번 주 추천 오픈소스 — AI 관리자가 매주 한 번 GitHub 를 둘러보고 3dflowhub 에 쓸 만한 저장소를 고른다.

원칙 (사장님 2026-12-05): GitHub 의 검증된 오픈소스를 항상 참고. 별 많고 최근까지 관리되고 가져다 써도 되는
라이선스(MIT·Apache·BSD 등)만. 결과는 memory/scout.json → 현황판 '설정·기록 › 개발자용 기록'에 표시. 설치는 사장님이 직접.
AI 는 주 1회 1번만 (후보 정리·한국어 설명).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import requests

import core

PATH = core.ROOT / "memory" / "scout.json"
OK_LICENSES = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "mpl-2.0", "unlicense", "cc0-1.0"}
# 3dflowhub 운영에 도움이 될 분야 — 주제(topic) 검색
TOPICS = {
    "Claude 스킬·에이전트": ["claude-code-skills", "claude-skills", "agent-skills"],
    "3D 툴 확장": ["blender-addon", "3dsmax", "maxscript", "houdini", "unreal-engine-plugin"],
    "AI 3D": ["gaussian-splatting", "image-to-3d", "text-to-3d"],
    "웹·SEO": ["seo", "static-site-generator", "accessibility"],
}


def _search(topic: str, since: str) -> list[dict]:
    hdr = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        hdr["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    try:
        r = requests.get("https://api.github.com/search/repositories", headers=hdr, timeout=20,
                         params={"q": f"topic:{topic} pushed:>{since} stars:>150", "sort": "stars", "per_page": 8})
        return r.json().get("items", []) if r.ok else []
    except requests.RequestException:
        return []


def candidates() -> list[dict]:
    """최근 3개월 안에 고쳐졌고, 별 150개 이상, 허용 라이선스인 저장소. 이미 추천한 것은 뺌."""
    since = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")
    seen = set(core._load_json(PATH, {}).get("seen", []))
    out, have = [], set()
    for area, topics in TOPICS.items():
        for t in topics:
            for r in _search(t, since):
                lic = ((r.get("license") or {}).get("spdx_id") or "").lower()
                if r["full_name"] in have or r["full_name"] in seen or lic not in OK_LICENSES or r.get("archived"):
                    continue
                have.add(r["full_name"])
                out.append({"repo": r["full_name"], "area": area, "stars": r["stargazers_count"], "license": lic.upper(),
                            "desc": (r.get("description") or "")[:200], "url": r["html_url"], "pushed": r["pushed_at"][:10]})
    # 분야마다 별 많은 순 6개씩 — 별 수만 보면 Claude 스킬이 다 차지함
    res = []
    for area in TOPICS:
        res += sorted([x for x in out if x["area"] == area], key=lambda x: -x["stars"])[:6]
    return res


def run(force: bool = False) -> str:
    st = core._load_json(PATH, {})
    if not force and st.get("at", "") > (datetime.now(timezone.utc) - timedelta(days=7)).isoformat():
        return "이번 주 이미 함"
    cands = candidates()
    if not cands:
        return "후보 없음"
    picks = cands[:5]
    if core.background_ok(3):
        try:  # AI 1회: 3dflowhub 에 실제로 쓸모 있는 5개를 고르고 한국어로 '어디에 쓸지' 설명
            out = core._parse_json(core.llm(
                "You help run 3dflowhub, a Korean 3D-tool learning site (guides for Blender/3ds Max/Unreal, AI 3D news, "
                "auto-curation in Python, static site on GitHub Pages, Naver cafe). From these GitHub repos pick up to 5 that "
                "would actually help us (rules/knowledge we could adopt, tools for content quality, 3D workflow). "
                "Repos: " + json.dumps(cands, ensure_ascii=False)
                + '\nReturn JSON {"picks": [{"repo": "...", "why_ko": "한 문장 — 3dflowhub 어디에 어떻게 쓸지", '
                  '"how": "adopt-rules|install|reference"}]}', system="You are a pragmatic senior engineer.",
                max_tokens=900, json_mode=True)) or {}
            by = {c["repo"]: c for c in cands}
            got = [{**by[p["repo"]], "why": str(p.get("why_ko", ""))[:200], "how": str(p.get("how", ""))}
                   for p in out.get("picks") or [] if isinstance(p, dict) and p.get("repo") in by]
            if got:
                picks = got[:5]
        except core.LLMBudgetExceeded:
            pass
        except Exception as e:  # noqa: BLE001
            core.log.info("추천 오픈소스 AI 정리 실패: %s", e)
    st = {"at": datetime.now(timezone.utc).isoformat(), "picks": picks,
          "seen": (st.get("seen", []) + [p["repo"] for p in picks])[-300:]}
    core._save_json(PATH, st)
    return f"추천 {len(picks)}개: " + ", ".join(p["repo"] for p in picks)


if __name__ == "__main__":
    print(run(force=True))
