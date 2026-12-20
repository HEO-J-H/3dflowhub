"""Google Search Console 연동 (선택) — 사이트가 실제로 어떤 검색어로 노출·클릭되는지 가져와
키워드 생성·전략 성찰에 넣는다. GitHub Secret GSC_SERVICE_ACCOUNT(서비스 계정 JSON 전체)가 있을 때만 동작.

설정 (한 번만):
  1) Google Cloud 콘솔 → 프로젝트 → 'Google Search Console API' 사용 설정
  2) IAM → 서비스 계정 만들기 → 키(JSON) 다운로드
  3) Search Console → 설정 → 사용자 및 권한 → 서비스 계정 이메일(client_email)을 '제한됨' 권한으로 추가
  4) GitHub 저장소 → Settings → Secrets → GSC_SERVICE_ACCOUNT 에 JSON 내용 붙여넣기
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from urllib.parse import quote

import core

SITE_URL = os.getenv("GSC_SITE_URL", "sc-domain:3dflowhub.kr")
OLD_SITE_URL = "https://heo-j-h.github.io/3dflowhub/"  # 도메인 이전 전 속성 — 새 속성에 서비스 계정 권한이 없으면 여기로
GSC_PATH = core.ROOT / "memory" / "search_console.json"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"


def enabled() -> bool:
    return bool(os.getenv("GSC_SERVICE_ACCOUNT", "").strip())


def _session():
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account
    info = json.loads(os.environ["GSC_SERVICE_ACCOUNT"])
    return AuthorizedSession(service_account.Credentials.from_service_account_info(info, scopes=[SCOPE]))


USED: dict = {}  # 이번 수집에서 실제로 읽은 속성 (현황판에 표시 — 새 도메인인지 예전 주소인지)


def _query(sess, dimension: str, days: int, limit: int) -> list[dict]:
    try:
        rows = _query_site(sess, SITE_URL, dimension, days, limit)
        USED["site"] = SITE_URL
        return rows
    except Exception as e:
        if SITE_URL == OLD_SITE_URL:
            raise
        core.log.warning("Search Console 새 속성(%s) 실패 → 예전 속성: %s", SITE_URL, e)
        USED["site"], USED["error"] = OLD_SITE_URL, str(e)[:200]
        return _query_site(sess, OLD_SITE_URL, dimension, days, limit)


def _query_site(sess, site: str, dimension: str, days: int, limit: int) -> list[dict]:
    dims = dimension.split(",")  # "page,query" → 어느 페이지가 어떤 검색어로 노출됐는지
    end = date.today() - timedelta(days=2)  # 검색 데이터는 2~3일 늦게 확정
    body = {"startDate": str(end - timedelta(days=days)), "endDate": str(end),
            "dimensions": dims, "rowLimit": limit}
    url = f"https://searchconsole.googleapis.com/webmasters/v3/sites/{quote(site, safe='')}/searchAnalytics/query"
    r = sess.post(url, json=body, timeout=30)
    r.raise_for_status()
    return [{"key": row["keys"][0], **({"query": row["keys"][1]} if len(dims) > 1 else {}), "clicks": row.get("clicks", 0), "impressions": row.get("impressions", 0),
             "ctr": round(row.get("ctr", 0), 4), "position": round(row.get("position", 0), 1)}
            for row in r.json().get("rows", [])]


def collect(days: int = 28) -> dict | None:
    """검색어·페이지별 노출/클릭을 memory/search_console.json 에 저장. 미설정이면 None."""
    if not enabled():
        return None
    sess = _session()
    data = {"at": core.datetime.now(core.timezone.utc).isoformat(), "days": days,
            "queries": _query(sess, "query", days, 100), "pages": _query(sess, "page", days, 100), **USED}
    try:  # 부가 정보 — 실패해도 검색어·페이지 통계는 저장
        data["page_queries"] = _query_site(sess, USED.get("site", SITE_URL), "page,query", days, 1000)
    except Exception as e:  # noqa: BLE001
        core.log.warning("Search Console 페이지별 검색어 실패: %s", e)
        data["page_queries_error"] = str(e)[:200]
    core._save_json(GSC_PATH, data)
    core.log.info("Search Console: 검색어 %d개, 페이지 %d개", len(data["queries"]), len(data["pages"]))
    return data


def top_queries(n: int = 15) -> list[str]:
    """노출이 많은 검색어 (키워드 생성 힌트용). 데이터가 없으면 []."""
    rows = core._load_json(GSC_PATH, {}).get("queries", [])
    return [r["key"] for r in sorted(rows, key=lambda r: -r["impressions"])[:n]]


def opportunities(n: int = 10) -> list[dict]:
    """노출은 많은데 클릭률이 낮은 검색어 (순위 8~20위) — 이 주제로 더 좋은 글을 쓰면 유입이 늘 여지가 큼."""
    rows = core._load_json(GSC_PATH, {}).get("queries", [])
    cands = [r for r in rows if r["impressions"] >= 3 and 8 <= r["position"] <= 20]  # 12/20: 10회 기준은 최다 8회인 지금 규모에선 늘 0개 → 3회
    return sorted(cands, key=lambda r: -r["impressions"])[:n]


def near_queries(path: str, n: int = 5) -> list[str]:
    """이 주소가 검색 2페이지 근처(평균 순위 8~20)에 걸린 검색어 — 본문을 이 검색 의도에 맞게 보강하면 1페이지로 올라올 가능성이 가장 큼 (12/20)."""
    rows = [r for r in core._load_json(GSC_PATH, {}).get("page_queries", [])
            if r["key"].endswith(path) and 8 <= (r.get("position") or 0) <= 20]
    return [r["query"] for r in sorted(rows, key=lambda r: -r["impressions"])[:n]]


def queries_for(path: str, n: int = 5) -> list[str]:
    """이 주소(예: '/learn/<id>/')로 노출된 검색어, 노출 많은 순. 제목·설명을 실제 검색어에 맞출 때 씀."""
    rows = [r for r in core._load_json(GSC_PATH, {}).get("page_queries", []) if r["key"].endswith(path)]
    return [r["query"] for r in sorted(rows, key=lambda r: -r["impressions"])[:n]]
