"""3dflowhub 대시보드 — 실행: streamlit run app.py"""
from __future__ import annotations

import json
import re
import os
import threading
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

import core

KST = ZoneInfo("Asia/Seoul")  # Streamlit Cloud 서버는 UTC — 날짜·시각은 모두 한국 시간으로
from growth import RISK_KO

st.set_page_config(page_title="3dflowhub", page_icon="🧊", layout="wide")

# 크롬 자동 번역이 화면을 바꾸면 Streamlit(React)이 'removeChild' 오류를 냄 → 한국어 페이지로 표시하고 번역 금지
st.html("""<script>
const d = document;  // st.html 은 iframe 없이 본문에 바로 삽입됨
d.documentElement.lang = "ko";
d.documentElement.setAttribute("translate", "no");
d.documentElement.classList.add("notranslate");
if (!d.querySelector('meta[name="google"]')) {
  const m = d.createElement("meta"); m.name = "google"; m.content = "notranslate"; d.head.appendChild(m);
}
</script>""", unsafe_allow_javascript=True)


def password_gate() -> None:
    """인터넷 현황판 잠금: Secrets 의 DASHBOARD_PASSWORD 와 같아야 열림 (비공개 앱 설정에 더한 2중 잠금).
    클라우드에서 비밀번호가 설정되지 않았으면 아예 열지 않음."""
    import hmac
    pw = os.getenv("DASHBOARD_PASSWORD", "")
    if not core.CLOUD and not pw:
        return  # 이 PC 에서는 잠금 없음
    if not pw:
        st.error("인터넷 현황판은 Secrets 에 DASHBOARD_PASSWORD 를 설정해야 열립니다.")
        st.stop()
    if st.session_state.get("auth_ok"):
        return
    st.markdown("### 🧊 3dflowhub 현황판")
    with st.form("login", border=True):
        typed = st.text_input("비밀번호", type="password")
        if st.form_submit_button("들어가기", type="primary"):
            if hmac.compare_digest(typed.encode(), pw.encode()):
                st.session_state.auth_ok = True
                st.rerun()
            st.error("비밀번호가 맞지 않습니다")
    st.stop()


password_gate()
REVENUE_CSV = Path(core.ROOT) / "memory" / "revenue.csv"
GH_REPO = os.getenv("GH_REPO", "HEO-J-H/3dflowhub")
GH_PAT = os.getenv("GH_PAT", "")  # workflow_dispatch 원격 트리거용 (repo: actions write)
SITE_URL = "https://3dflowhub.kr/"
INTERVAL_MIN = {"계속": 10, "10분 단위": 10, "1시간 단위": 60, "하루 단위": 1440, "1주일 단위": 10080}
# 패널·그림자는 글자색(currentColor)에서 계산 — 라이트/다크 어느 쪽이든 자동으로 맞음
# (서버에서 테마를 짐작하면 클라우드에서 틀려 라이트 화면에 검은 카드가 나왔음, 2026-11-22)
_CLAY = "0 6px 14px rgba(0,0,0,.07),0 2px 3px rgba(0,0,0,.08),inset 0 -4px 0 rgba(0,0,0,.06)"
_PANEL = "color-mix(in srgb, currentColor 4%, transparent)"
# 화면 스타일 — 휴먼 인터페이스: 중요한 것 먼저(할 일·이상), 한 화면 한 목적, 44px 터치, 또렷한 위계, 읽기 좋은 폭
# 디자인: 사이트와 같은 톤(Aigocy 참고) — 징크 뉴트럴, 빨간 포인트 1개, 둥근 입체 카드, 알약 버튼·탭, 제목 앞 빨간 점
st.markdown(("""<style>
@import url('https://fonts.googleapis.com/css2?family=Urbanist:wght@500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap');
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css');
:root{--clay:__CLAY__;--panel:__PANEL__;--accent:#FD3A25;--mono:"JetBrains Mono",ui-monospace,Consolas,monospace}
html,body,.stApp,[data-testid="stMarkdownContainer"],button,input,textarea,select{font-family:"Urbanist","Pretendard Variable","Pretendard",-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif !important}
.block-container{max-width:1440px;padding:64px 2rem 2rem !important}
.block-container>[data-testid="stVerticalBlock"]{gap:.6rem}
h1{font-size:clamp(1.6rem,3vw,2.3rem) !important;font-weight:800 !important;letter-spacing:-.03em;padding:.1rem 0 .2rem !important}
h2{font-size:1.3rem !important;font-weight:700 !important;letter-spacing:-.02em}
h3{font-size:1.1rem !important;font-weight:700 !important;letter-spacing:-.01em}
/* 섹션 제목 앞 빨간 점 — 어디서 새 덩어리가 시작되는지 한눈에 */
.block-container h2::before,.block-container h3::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--accent);margin-right:10px;vertical-align:.18em}
section[data-testid="stSidebar"] h3::before{display:none}
/* 숫자 카드: 둥글고 입체적, 숫자는 크게 */
[data-testid="stMetric"]{background:var(--panel);border-radius:20px;padding:16px 18px;box-shadow:var(--clay)}
[data-testid="stMetricLabel"] p{font-size:13px;opacity:.7;font-weight:600}
[data-testid="stMetricValue"]{font-size:1.9rem;font-weight:800;letter-spacing:-.03em}
[data-testid="stMetricDelta"]{font-family:var(--mono)}
/* 테두리 상자·접기 상자 = 카드 */
div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]){border-radius:22px}
[data-testid="stVerticalBlockBorderWrapper"][style*="border"],div[data-testid="stVerticalBlockBorderWrapper"].st-emotion-cache-border{background:var(--panel)}
[data-testid="stExpander"] details{border:0 !important;border-radius:20px !important;background:var(--panel);box-shadow:var(--clay)}
[data-testid="stExpander"] summary{min-height:48px;font-weight:600}
/* 버튼: 알약, 기본 버튼은 검정·눌린 그림자, 누르면 빨강 */
.stButton button,.stDownloadButton button,.stLinkButton a,[data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-primary"]{min-height:44px;border-radius:999px !important;font-weight:600;transition:transform .2s,background .2s}
[data-testid="stBaseButton-secondary"],.stLinkButton a{background:var(--panel) !important;border:0 !important;box-shadow:var(--clay)}
[data-testid="stBaseButton-primary"]{background:#18181B !important;color:#fff !important;border:0 !important;
  box-shadow:inset 0 -3px 0 #080808,inset 0 1px 0 rgba(255,255,255,.3),0 3px 3px rgba(0,0,0,.14),0 10px 14px rgba(0,0,0,.10)}
[data-testid="stBaseButton-primary"]:hover{background:var(--accent) !important}
.stButton button:hover,.stLinkButton a:hover{transform:translateY(-1px)}
button:focus-visible,a:focus-visible,[role="tab"]:focus-visible{outline:3px solid var(--accent) !important;outline-offset:2px}
/* 탭: 알약, 선택된 탭은 검정 */
[data-testid="stTabs"] [role="tablist"]{gap:6px;flex-wrap:wrap;border-bottom:none;padding:4px 0 8px}
[data-testid="stTabs"] [role="tab"]{min-height:42px;padding:0 16px;border-radius:999px;background:var(--panel);box-shadow:var(--clay)}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{background:var(--accent)}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p{color:#fff;font-weight:700}
[data-testid="stTabs"] [data-baseweb="tab-highlight"],[data-testid="stTabs"] [data-baseweb="tab-border"]{display:none}
/* 탭은 맨 위에 붙어 따라옴 — 어디까지 내려가도 한 번에 이동 (12/23 사장님: 탭을 찾으려고 스크롤했음) */
[data-testid="stTabs"] [role="tablist"]{position:sticky;top:60px;z-index:50;background:light-dark(#EDECEC,#09090B);flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}
[data-testid="stTabs"] [role="tablist"]::after,[data-testid="stTabs"] .react-aria-SelectionIndicator{display:none}
[data-testid="stTabs"] [role="tab"]{flex:none}
/* 한눈에 보는 줄: 제목은 한 줄로 자르고, 숫자는 오른쪽 */
.dash-h{padding-bottom:6px;display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}.dash-h b{font-size:1.25rem;font-weight:800;letter-spacing:-.02em}.dash-h span{opacity:.7;font-size:.88rem}
.rows{margin:0;padding:0;list-style:none}.rows li{display:flex;gap:10px;align-items:center;min-height:36px;margin:0;border-top:1px solid rgba(128,128,128,.18);font-size:.92rem}
.rows li:first-child{border-top:0}.rows .t{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.rows .n{font-weight:700;white-space:nowrap}
.rows .ic{flex:none;width:1.4em;text-align:center}.rows a{color:inherit;text-decoration:none}.rows a:hover{text-decoration:underline}
/* 세그먼트(사이트 선택 등) */
[data-testid="stButtonGroup"] button{border-radius:999px !important;min-height:40px}
[data-testid="stButtonGroup"] button[aria-checked="true"],[data-testid="stButtonGroup"] button[kind*="Active"]{background:#18181B !important;color:#fff !important}
/* 알림·표·입력 */
[data-testid="stAlert"]{border-radius:16px}
[data-testid="stAlert"] p{font-size:.92rem}
[data-testid="stDataFrame"]{border-radius:16px;overflow:hidden;box-shadow:var(--clay)}
[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="textarea"]{border-radius:14px !important}
[data-testid="stProgress"] [role="progressbar"]>div>div{background:var(--accent) !important}
/* 할 일 줄 */
.todo-row{display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-top:1px solid rgba(128,128,128,.18)}
.todo-row:first-of-type{border-top:none}
.todo-row>span{font:600 11px/1.9 var(--mono);padding:0 8px;border-radius:999px;background:rgba(253,58,37,.1);color:var(--accent);white-space:nowrap}
.todo-row .ttl{font-weight:700}.todo-row small{opacity:.7;display:block;margin-top:2px}
.glance{opacity:.7;font-size:.9rem;margin:-.4rem 0 1rem}
.status-dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;vertical-align:middle}
.hdr-links a{margin-right:14px;text-decoration:none}
/* 사이드바: 떠 있는 패널 */
section[data-testid="stSidebar"]{background:transparent}
section[data-testid="stSidebar"]>div{background:var(--panel);margin:10px;border-radius:24px;box-shadow:var(--clay)}
section[data-testid="stSidebar"] h3{font-size:15px;margin-top:6px}
@media (max-width: 640px){
  .block-container{padding:3.2rem .75rem 2rem !important}
  h1{font-size:1.45rem !important}
  [data-testid="stMetricValue"]{font-size:1.35rem}
  [data-testid="stMetric"]{padding:12px 14px;border-radius:16px}
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]){flex-wrap:wrap !important;gap:8px !important}
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"]{
    flex:1 1 calc(50% - 8px) !important;min-width:calc(50% - 8px) !important;width:auto !important}
  [class*="st-key-kpi"] [data-testid="stMetricDelta"]{font-size:.75rem}
  [data-testid="stTabs"] [role="tab"]{padding:0 12px}
  [data-testid="stTabs"] [role="tab"] p{font-size:.88rem}
}
@media (prefers-reduced-motion: reduce){*{transition:none !important;animation:none !important}}
</style>""").replace("__CLAY__", _CLAY).replace("__PANEL__", _PANEL), unsafe_allow_html=True)

cfg = core.load_config()


# ─────────────────────────── 데이터 ───────────────────────────
@st.cache_data(ttl=300)
def load_rows() -> pd.DataFrame:
    return pd.DataFrame(core.fetch_dashboard_rows())


@st.cache_data(ttl=60)
def load_runs() -> list[dict]:
    """GitHub Actions 실행 기록. 로그인 없이 API 를 부르면 시간당 60회 제한에 자주 걸리므로
    GH_PAT 가 있으면 인증(시간당 5,000회), 실패하면 Actions 웹페이지의 상태 표시를 읽어 대체."""
    headers = {"Authorization": f"Bearer {GH_PAT}"} if GH_PAT else {}
    try:
        r = requests.get(f"https://api.github.com/repos/{GH_REPO}/actions/runs?per_page=20", headers=headers, timeout=10)
        runs = r.json().get("workflow_runs", [])
        if runs:
            return runs
    except Exception:
        pass
    try:  # 대체: 웹페이지 aria-label "completed successfully: Run 384 of 3dflowhub auto curation."
        import html as _html
        import re as _re
        t = requests.get(f"https://github.com/{GH_REPO}/actions", timeout=10).text
        out = []
        for state, name in _re.findall(r'aria-label="([^":]+): Run \d+ of ([^."]+)', t):
            concl = {"completed successfully": "success", "failed": "failure", "cancelled": "cancelled"}.get(state)
            out.append({"name": _html.unescape(name).strip(), "conclusion": concl, "created_at": ""})
        return out
    except Exception:
        return []



@st.cache_data(ttl=60)
def load_remote_memory() -> dict:
    """GitHub 의 최신 memory.json (클라우드 실행 결과). 실패 시 로컬 파일."""
    try:
        r = requests.get(f"https://raw.githubusercontent.com/{GH_REPO}/main/memory/memory.json", timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception:
        return core.load_memory()


def kst(ts: str) -> str:
    """UTC ISO 시각 → 한국 시간 'YYYY-MM-DD HH:MM'."""
    try:
        t = pd.Timestamp(ts)
        t = t.tz_localize("UTC") if t.tzinfo is None else t
        return t.tz_convert("Asia/Seoul").strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(ts)[:16]


def ago(ts: str) -> str:
    """ISO 시각 → '3분 전' 같은 사람이 읽기 쉬운 표현."""
    try:
        t = pd.Timestamp(ts)
        t = t.tz_localize("UTC") if t.tzinfo is None else t
        mins = int((pd.Timestamp.now(tz="UTC") - t).total_seconds() // 60)
    except Exception:
        return "-"
    return "방금" if mins < 1 else f"{mins}분 전" if mins < 60 else f"{mins // 60}시간 전" if mins < 1440 else f"{mins // 1440}일 전"


# ─────────────────────────── 사이드바: 실시간 상태 + 빠른 실행 ───────────────────────────
if "job" not in st.session_state:
    st.session_state.job = {"running": False, "result": None, "error": None}
job = st.session_state.job


def _run_local(job: dict, params: dict) -> None:
    try:
        job["result"] = core.run_pipeline(**params)
    except Exception as e:
        job["error"] = str(e)
    finally:
        job["running"] = False


@st.fragment(run_every="60s")  # 사이드바 상태만 1분마다 갱신 (전체 페이지 재실행 없음)
def status_panel() -> None:
    runs = load_runs()
    mem = load_remote_memory()
    last = (mem.get("runs") or [{}])[-1]
    cur = [r for r in runs if r["name"].startswith("3dflowhub auto")]
    ok = cur and cur[0]["conclusion"] in ("success", None)
    color = "#8e8e93" if not runs else "#30d158" if ok else "#ff453a"
    label = "상태 조회 불가 (GitHub 조회 제한·네트워크)" if not runs else "정상" if ok else "확인 필요"
    st.markdown(f'<span class="status-dot" style="background:{color}"></span>**자동 수집 {label}**',
                unsafe_allow_html=True)
    st.caption(f"주기 {cfg['interval']} · 마지막 수집 {ago(last.get('at', ''))} "
               f"(수집 {last.get('collected', 0)} → 저장 {last.get('saved', 0)})")
    used, budget = core.llm_usage_today(), int(cfg.get("llm_daily_budget", 500))
    q = core.llm_quota_status()
    fb = core.llm_fallback_usage()
    cap = core.llm_capacity_left()  # 현황판 전체에서 같은 기준: '남은 여력' = 주 공급자 잔여 + 예비(비상용 제외)
    st.progress(1.0 if not cap else min(1.0, used / (used + cap)),
                text=f"AI 남은 여력 {cap}회 · 오늘 {used + sum(fb.values())}회 사용"
                + (" · 주 한도 소진(16~17시 리셋)" if q["exhausted"] else ""))
    fcap = int(cfg.get("llm_fallback_daily", core.FALLBACK_DAILY))
    names = list(dict.fromkeys(core.fallback_seen() + list(fb)))  # 오늘 아직 0회여도 최근 쓰인 예비 키는 보여 줌
    st.caption(f"기본 Gemini {used}/{budget}회"
               + "".join(f" · {core.FALLBACK_LABEL.get(k, k)} {fb.get(k, 0)}/{fcap}회" for k in names)
               + f" · 예비 중 {core.FALLBACK_RESERVE}회는 비상용 (한도는 매일 16~17시 리셋)")
    if q["learned_limit"] and q["learned_limit"] < budget * 0.85:
        st.caption(f"⚠️ 실제 Gemini 한도 약 {q['learned_limit']}회 — 설정값을 낮추세요")
    ai_purpose_panel()
    pages = [r for r in runs if r["name"].endswith("pages")]
    if pages:
        st.caption(f"사이트 배포 {ago(pages[0]['created_at']) if pages[0].get('created_at') else '최근'} · {'✅' if pages[0]['conclusion'] == 'success' else '⏳' if pages[0]['conclusion'] is None else '❌'}")

# AI 를 부른 모듈 → 사람이 읽는 이름 (memory/llm_purpose.json)
PURPOSE_LABEL = {"core": "소식 요약·번역", "evolve": "자율 진화", "guides": "기초 가이드", "agents": "코딩 에이전트(Pix2Poly)",
                 "staff": "AI 팀", "site_manager": "사이트별 관리자", "manager": "AI 관리자", "qa": "품질 검사",
                 "showcase": "작품 소개", "weekly_mail": "주간 메일", "roundups": "도구별 정리", "fixes": "오류 해결",
                 "enrich": "글 보강", "recipes": "레시피", "events": "공모전", "radar": "AI 3D 레이더", "selfheal": "자동 복구",
                 "gsc": "검색 유입", "alerts": "알림", "monetize": "수익",
                 "manual": "상세 설명서", "refs": "오류 해결·변경점", "refresh": "옛 글 갱신", "aisetup": "AI 작업 환경", "projects": "프로젝트",
                 # '기초 가이드 143회' 중 130회가 영상 검사였음 — 하는 일별로 나눠 보여 줌 (12/23)
                 "guides._ask_fit": "영상이 글과 맞는지 확인", "guides.improve": "가이드 보강", "guides.make_guide": "새 가이드 쓰기",
                 "guides.title_ok": "가이드 제목 검수"}


def ai_purpose_panel() -> None:
    """오늘 AI 를 어디에 썼나 — 많이 쓴 순서, 결과물이 없는데 많이 쓰면 경고 (2026-11-24 가이드 0개에 266회 사건)."""
    data = core._load_json(core.ROOT / "memory" / "llm_purpose.json", {}).get(core.llm_day()) or {}
    if not data:
        st.caption("작업별 AI 사용: 다음 수집부터 기록됩니다")
        return
    by_mod: dict[str, int] = {}
    for who, n in data.items():
        mod = who if who in PURPOSE_LABEL else who.split(".")[0]
        by_mod[mod] = by_mod.get(mod, 0) + int(n)
    total = sum(by_mod.values()) or 1
    top = sorted(by_mod.items(), key=lambda kv: -kv[1])
    with st.expander(f"🔎 오늘 AI 어디에 썼나 · 1위 {PURPOSE_LABEL.get(top[0][0], top[0][0])} {top[0][1]}회"):
        for mod, n in top[:8]:
            st.progress(n / total, text=f"{PURPOSE_LABEL.get(mod, mod)} · {n}회 ({n * 100 // total}%)")
        made = {}
        try:
            import manager
            made = manager.done_today()
        except Exception:  # noqa: BLE001
            pass
        if by_mod.get("guides.make_guide", 0) >= 30 and not made.get("guides"):
            st.warning(f"새 가이드에 {by_mod['guides.make_guide']}회 썼는데 오늘 만든 가이드 0개 — 주제가 품질 기준에서 계속 떨어지는지 확인")
        st.caption("AI 하루 기준(16~17시 리셋) · 함수별 자세히: memory/llm_purpose.json")


@st.fragment(run_every="3s")  # 수집 중엔 3초마다 진행 상태 자동 갱신 (새로고침 불필요)
def job_panel() -> None:
    if job["running"]:
        st.info("⏳ 수집 중… 피드 확인과 요약에 몇 분 걸립니다")
    elif job["result"]:
        r = job["result"]
        st.success(f"완료: 수집 {r.get('collected', 0)} → 저장 {r.get('saved', 0)}건")
        for e in r.get("errors", [])[:3]:
            st.caption(f"· {e[:120]}")
    elif job["error"]:
        st.error(job["error"])


# ─────────────────────────── 사이트 전환 (HQ: 여러 사이트를 한 현황판에서) ───────────────────────────

# ─────────────────────────── 차트 (Altair) ───────────────────────────
# st.bar_chart 는 휠 스크롤이 차트 확대로 잡혀 페이지가 안 내려가고, 글자 축이 세로로 눕는다 → 고정형 차트로 통일
import altair as alt  # noqa: E402

DOMAIN_COLORS = {"3D DCC": "#1f5fbf", "AI 3D": "#7cc4fa", "Game Engine": "#e8423f", "VFX": "#f6a5a5",
                 "기초 가이드": "#7C7C87"}  # 검정은 다크 모드에서 안 보임


def vbars(wide: pd.DataFrame, y_title: str, height: int = 220, line: pd.Series | None = None,
          line_title: str = "") -> None:
    """세로 누적 막대 (행 = 가로축 글자, 열 = 색 구분). 확대·이동 없음, 마우스를 올리면 숫자.
    line 을 주면 같은 가로축에 꺾은선(오른쪽 축)을 겹쳐 그림 — 예: 수집 글(막대) + 방문(선)."""
    order = list(wide.index)
    long = wide.rename_axis("x").reset_index().melt("x", var_name="구분", value_name="값")
    cols = [c for c in wide.columns]
    color = alt.Color("구분:N", legend=alt.Legend(orient="bottom", title=None),
                      scale=alt.Scale(domain=cols, range=[DOMAIN_COLORS.get(c, "#9aa4b2") for c in cols])
                      if all(c in DOMAIN_COLORS for c in cols) else alt.Undefined)
    chart = alt.Chart(long).mark_bar(cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
        x=alt.X("x:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("sum(값):Q", title=None), color=color,  # 세로 제목은 한글이 한 글자씩 쌓여 보여 생략 (툴팁·캡션에 표시)
        tooltip=[alt.Tooltip("x:N", title="날짜"), "구분:N", alt.Tooltip("값:Q", title=y_title)])
    if line is not None:
        ld = pd.DataFrame({"x": order, "v": [None if pd.isna(line.get(x)) else line.get(x) for x in order]})
        ld = ld.dropna()  # 값이 없는 날은 점·선을 그리지 않음
        base = alt.Chart(ld).encode(x=alt.X("x:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
                                    y=alt.Y("v:Q", title=None, axis=alt.Axis(orient="right", titleColor="#f59e0b")),
                                    tooltip=[alt.Tooltip("x:N", title="날짜"), alt.Tooltip("v:Q", title=line_title)])
        trend = base.mark_line(color="#f59e0b", strokeWidth=2.5) + base.mark_point(color="#f59e0b", filled=True, size=40)
        chart = alt.layer(chart, trend).resolve_scale(y="independent")
    st.altair_chart(chart.properties(height=height), width="stretch")


def hbars(series: pd.Series, x_title: str = "", height: int = 300) -> None:
    """가로 막대 (긴 이름도 잘리지 않게 왼쪽 글자 폭 확보), 큰 값이 위."""
    d = series.rename("값").rename_axis("이름").reset_index()
    base = alt.Chart(d).encode(y=alt.Y("이름:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260, labelOverlap=False)),
                               x=alt.X("값:Q", title=x_title or None, scale=alt.Scale(domainMax=float(d["값"].max() or 1) * 1.15, nice=False)),
                               tooltip=["이름:N", alt.Tooltip("값:Q", title=x_title or "값")])
    chart = base.mark_bar(color="#4f8cff", cornerRadiusEnd=3) + base.mark_text(align="left", dx=4, color="#85858F").encode(text="값:Q")
    st.altair_chart(chart.properties(height=height), width="stretch")

import sites as _sites  # noqa: E402

VIEW_LABELS = {"hq": "🏢 전체 요약", **{k: v["name"] for k, v in _sites.SITES.items()}}
# 휴대폰에서는 사이드바가 접혀 있으므로 본문 맨 위에 둠
SHORT = {"hq": "🏢 전체", "3dflowhub": "🧊 3dflowhub", "life-after-60": "💰 은퇴계산기", "pix2poly": "🧱 Pix2Poly"}  # 휴대폰 한 줄에 들어가게
view = st.segmented_control("사이트", list(VIEW_LABELS), default="3dflowhub",
                            format_func=lambda k: SHORT.get(k, VIEW_LABELS[k]),
                            key="site_view", label_visibility="collapsed") or "3dflowhub"
if view != "3dflowhub":
    import dash_sites
    with st.sidebar:
        st.caption("🔔 각 사이트의 결정·홍보·팀은 여기서, 수집·가이드·배포 설정은 🧊 3dflowhub 화면에서")
        if st.button("🔄 데이터 새로고침", width="stretch", key="hq_refresh"):
            st.cache_data.clear()
            core.git_sync()
            st.rerun()
        st.divider()
        for _sid, _s in _sites.SITES.items():  # 모든 사이트 바로가기
            st.link_button(f"{_s['name']} 열기", _s["url"], width="stretch")
    if view == "hq":
        dash_sites.render_hq()
    else:
        dash_sites.render_site(view)
    st.stop()

with st.sidebar:
    st.markdown("### 🧊 3dflowhub")
    status_panel()
    st.divider()
    left = core.llm_budget_left()
    if core.CLOUD:
        st.caption("인터넷 현황판에서는 아래 '☁️ GitHub에서 실행'으로 바로 수집합니다")
    elif st.button("🚀 지금 바로 수집", type="primary", disabled=job["running"] or left <= 0,
                 width="stretch",
                 help="이 PC에서 현재 설정으로 즉시 수집합니다 (GitHub 자동 수집과 별개)"):
        job.update(running=True, result=None, error=None)
        threading.Thread(target=_run_local, daemon=True,
                         args=(job, {"max_items": cfg["max_items"], "domains": cfg["domains"],
                                     "publish": cfg["publish"]})).start()
        st.rerun()
    if left <= 0 and not job["running"]:
        st.caption(f"⏸ AI 일일 한도 소진 — {core.llm_reset_kst()}(한국시간)에 다시 켜집니다")
    job_panel()
    if GH_PAT and st.button("☁️ GitHub에서 실행", width="stretch"):
        r = requests.post(f"https://api.github.com/repos/{GH_REPO}/actions/workflows/auto_curation.yml/dispatches",
                          headers={"Authorization": f"Bearer {GH_PAT}", "Accept": "application/vnd.github+json"},
                          json={"ref": "main", "inputs": {}}, timeout=20)
        st.toast("GitHub 실행 요청 완료" if r.status_code == 204 else f"요청 실패 {r.status_code}")
    if st.button("🔄 데이터 새로고침", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    st.divider()
    st.link_button("🌐 게시판 사이트", SITE_URL, width="stretch")
    st.link_button("🧱 Pix2Poly 웹", _sites.SITES["pix2poly"]["url"], width="stretch")
    st.link_button("📝 티스토리", "https://hjh1014.tistory.com/", width="stretch")
    st.link_button("⚙️ GitHub Actions", f"https://github.com/{GH_REPO}/actions", width="stretch")

# ─────────────────────────── 알림 ───────────────────────────
@st.cache_data(ttl=6 * 3600)
def cached_token_expiry() -> str:
    """GH_PAT 만료일 (6시간마다 확인). 클라우드에서 알아내면 config 에 기록 → 이 PC 현황판에도 보임."""
    import alerts
    exp = alerts.token_expiry()
    if exp and core.CLOUD and core.load_config().get("gh_pat_expires") != str(exp):
        core.save_config({"gh_pat_expires": str(exp)})
        core.git_sync(["config.json"], "chore(config): GitHub 토큰 만료일 기록 [skip ci]")
    return str(exp) if exp else ""


def get_alerts() -> list[dict]:
    import alerts
    from datetime import date as _date
    exp = cached_token_expiry()
    return alerts.collect(core.load_config(), load_runs(), (load_remote_memory().get("runs") or [{}])[-1],
                          _date.fromisoformat(exp) if exp else None)


def show_alerts(items: list[dict]) -> None:
    import alerts
    urgent = [a for a in items if a["level"] in ("error", "warning")]
    for a in urgent[:4]:
        (st.error if a["level"] == "error" else st.warning)(f"**{a['title']}** — {a['detail']}", icon=alerts.ICON[a["level"]])
    rest = [a for a in items if a not in urgent[:4]]
    if rest:
        with st.expander((f"🔔 그 밖의 알림 {len(rest)}개" if urgent[:4] else f"🔔 알림 {len(rest)}개 · 급한 일 없음")):
            for a in rest:
                st.markdown(f"{alerts.ICON[a['level']]} **{a['title']}**  \n<span style='opacity:.7'>{a['detail']}</span>",
                            unsafe_allow_html=True)


@st.cache_data(ttl=300)
def remote_strategy() -> dict:
    """GitHub 의 최신 strategy.json (5분 캐시 — 탭을 열 때마다 받지 않게)."""
    return requests.get(f"https://raw.githubusercontent.com/{GH_REPO}/main/memory/strategy.json", timeout=10).json()


def _first_line(t: str, n: int = 110) -> str:
    """긴 안내문(번호 목록·줄바꿈 섞임)에서 첫 문장만 — 한 줄 요약."""
    import re as _re
    t = _re.sub(r"\s+", " ", _re.sub(r"(^|\s)\d+\.\s*", " ", str(t or ""))).strip()
    return t if len(t) <= n else t[:n].rstrip() + "…"


def _kst_day(ts: str):
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=KST)).astimezone(KST).date()
    except ValueError:
        return None


def my_todo() -> tuple[list[dict], int]:
    """사람만 할 수 있는 일, 홍보 쉬는 중이라 숨긴 수."""
    try:
        import manager
        todo = manager.manual_todo()
    except Exception:
        return [], 0
    if not cfg.get("promo_paused"):
        return todo, 0
    keep = [p for p in todo if not re.search(r"홍보|게시|포스팅", p.get("title", ""))]  # 홍보 쉬는 중엔 재촉하지 않음
    return keep, len(todo) - len(keep)


def do_now_box(todo: list[dict], hidden: int) -> None:
    """'지금 내가 할 일' — 사람만 할 수 있는 일만, 한 줄씩 (없으면 한 줄)."""
    if not todo:
        st.success("✅ 지금 직접 할 일이 없습니다 — AI 관리자가 처리 중"
                   + (f" (홍보 쉬는 중이라 홍보 게시 {hidden}건은 숨김)" if hidden else ""))
        return

    def rows(items):
        out = ""
        for p in items:
            how = _first_line(str(p.get("applied") or "").removeprefix("사람 할 일 — ") or p.get("proposal", ""))
            site = _sites.SITES.get(p.get("site") or "3dflowhub", {}).get("name", "")
            out += (f'<div class="todo-row"><span>{site.split(" ")[0]}</span><div><span class="ttl">{p["title"]}</span>'
                    + (f"<small>{how}</small>" if how else "") + "</div></div>")
        return out
    with st.container(border=True):
        st.markdown(f"**🙋 지금 내가 할 일 {len(todo)}건**")
        st.markdown(rows(todo[:3]), unsafe_allow_html=True)
        if len(todo) > 3:
            with st.expander(f"나머지 {len(todo) - 3}건 보기"):
                st.markdown(rows(todo[3:]), unsafe_allow_html=True)


def claude_items() -> list[dict]:
    try:
        import manager
        return manager.claude_todo()
    except Exception:
        return []


def claude_box(items: list[dict]) -> None:
    """'💬 Claude에게 부탁할 일' — Claude 가 남긴 다음 할 일. 부탁 문구 오른쪽 위 복사 버튼 → 대화창에 붙여 넣기."""
    if not items:
        return

    def show(p):
        due = f" · {p['due'][5:].replace('-', '/')}" if p.get("due") else ""
        st.markdown(f"**{p['title']}**{due}  \n<small>{p.get('evidence', '')}</small>", unsafe_allow_html=True)
        st.code(p.get("proposal") or p["title"], language=None)
    with st.container(border=True):
        st.markdown(f"**💬 Claude에게 부탁할 일 {len(items)}건** <small>— 문구 복사해서 대화창에 붙여 넣기</small>",
                    unsafe_allow_html=True)
        for p in items[:3]:
            show(p)
        if len(items) > 3:
            with st.expander(f"나머지 {len(items) - 3}건 보기"):
                for p in items[3:]:
                    show(p)


# ─────────────────────────── 본문 ───────────────────────────
def rows_html(items: list[tuple]) -> str:
    """(아이콘, 제목, 오른쪽 값[, 주소]) → 한 줄씩. 긴 제목은 잘리고 마우스를 올리면 전부 보임."""
    from html import escape as h
    out = ""
    for ic, t, n, *url in items:
        name = f'<a href="{h(url[0])}" target="_blank" rel="noopener">{h(t)}</a>' if url and url[0] else h(t)
        out += f'<li title="{h(t)}"><span class="ic" aria-hidden="true">{ic}</span><span class="t">{name}</span><span class="n">{h(str(n))}</span></li>'
    return f'<ul class="rows">{out}</ul>'


st.markdown(f'<div class="dash-h"><b>큐레이션 현황판</b><span>{datetime.now(KST):%m월 %d일 %H:%M} 기준</span></div>', unsafe_allow_html=True)
todo_items, todo_hidden = my_todo()
ask_items = claude_items()
alert_items = get_alerts()
with st.sidebar:
    n_urgent = sum(a["level"] != "info" for a in alert_items)
    st.caption(f"🔔 알림 {len(alert_items)}개" + (f" · 확인 필요 {n_urgent}개" if n_urgent else ""))
df = load_rows()
today = datetime.now(KST).strftime("%Y-%m-%d")
if not df.empty:
    df["수집일"] = pd.to_datetime(df["수집일"], errors="coerce", utc=True).dt.tz_convert("Asia/Seoul")

# 2026-12-23 개편(사장님): 탭을 맨 위에 고정, 할 일·알림은 전용 탭으로, 홈은 한 화면 대시보드. 같은 숫자는 한 곳에만
t_home, t_do, t_seo, t_ai, t_cfg = st.tabs(["🏠 한눈에", "✅ 할 일", "🔎 검색·수익", "🤖 AI 관리자", "🛠 설정·기록"])
PROMO_ON = not cfg.get("promo_paused")
with t_do:
    do_now_box(todo_items, todo_hidden)
    show_alerts(alert_items)
    claude_box(ask_items)
with t_home:  # 숫자 → 추이 + 지금 볼 것 → 읽힌 것 + 순위 + 유입
    h_kpi = st.container(key="kpi")
    h_now, h_trend = (c.container() for c in st.columns([1, 2]))  # 휴대폰에선 위아래로 쌓이므로 급한 것이 먼저
    h_read, h_top, h_ref = (c.container() for c in st.columns(3))
    h_more = st.expander("🗂 자세히 — 날짜별 유입 경로·오늘 올린 것")
    with st.expander("🛰 관제 화면 — 허브·게이지로 전체 상태 한눈에"):
        try:
            import control_center as _cc
            import streamlit.components.v1 as _components
            _components.html(_cc.html(_cc.data()), height=860, scrolling=True)
        except Exception as _e:  # noqa: BLE001
            st.caption(f"관제 화면을 그리지 못했어요: {_e}")
with t_seo:
    # 숫자 → 검색어·기회·페이지 → 가끔 쓰는 것은 접기 (12/23 대시보드화)
    s_kpi = st.container(key="kpi_seo")
    s_q, s_opp, s_pages = (c.container() for c in st.columns(3))
    s_rev = st.expander("💰 광고 수익 기록")
    s_set = st.expander("⚙️ 사이트 연결·수익화 준비")
    h_dist = st.expander("📊 도구 분포·최근 글")
with t_ai:
    h_dec = st.container()
    h_show = st.container()
    t_auto = st.container()
    t_list = st.expander("📰 글 목록·기초 가이드 검토·실무 팁")
with t_cfg:
    t_set = st.container()
    t_dev = st.expander("🧰 개발자용 기록 — 수집 결과·실행 기록·추천 오픈소스·진화 현황·교훈")
    t_promo = st.expander("📣 홍보 · 티스토리 · 카페" + ("" if PROMO_ON else " (쉬는 중)"))

def render_niche_performance_dashboard() -> None:
    """Streamlit 현황판에 고단가 실무 3D 콘텐츠의 도메인별 성과 요약과 오프토픽 차단 현황을 시각화하는 렌더링 함수."""
    try:
        import evolve
        cpc_metrics = evolve.summarize_cpc_optimization_metrics()
        dist_report = evolve.analyze_3d_content_distribution()
        error_trends = evolve.summarize_error_trends()
        cpc_scores = evolve.calculate_cpc_score_distribution()
    except Exception:
        cpc_metrics = {"total_practical_posts": 0, "cpc_score_avg": 0.0, "domains_breakdown": {}, "top_practical_posts": []}
        dist_report = {"counts": {}, "percentages": {}, "total": 0}
        error_trends = {}
        cpc_scores = {"high_cpc_keywords": []}

    with st.container(border=True):
        st.markdown("### 🎯 고단가 실무 3D 콘텐츠 도메인별 성과 및 오프토픽 차단 현황")
        st.caption("Maya, 3ds Max, Blender 등 고단가 실무 튜토리얼 및 스크립트 콘텐츠의 도메인별 집중도와 오프토픽 차단 현황을 시각화합니다.")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("실무 고단가 콘텐츠 수", f"{cpc_metrics.get('total_practical_posts', 0):,}건")
        col2.metric("평균 CPC 최적화 점수", f"{cpc_metrics.get('cpc_score_avg', 0.0):.2f}점")
        col3.metric("전체 분석 콘텐츠", f"{dist_report.get('total', 0):,}건")
        offtopic_total = sum(d.get("주제 무관/필터링됨", 0) for d in error_trends.values())
        col4.metric("오프토픽 차단 건수", f"{offtopic_total:,}건")

        tabs_sub = st.tabs(["📊 도메인별 성과 요약", "💰 고단가 핵심 키워드 점수", "🚫 오프토픽 차단 현황"])

        with tabs_sub[0]:
            st.markdown("**도메인별 3D 콘텐츠 분포 비율 (%) 및 성과 요약**")
            percentages = dist_report.get("percentages", {})
            if percentages:
                s_pct = pd.Series(percentages)
                hbars(s_pct, "비율 (%)", height=200)
            else:
                st.info("분포 데이터가 아직 없습니다.")
            domains_bd = cpc_metrics.get("domains_breakdown", {})
            if domains_bd:
                for dom, cnt in domains_bd.items():
                    st.caption(f"· {dom}: 실무 고단가 콘텐츠 {cnt}건")

        with tabs_sub[1]:
            st.markdown("**고단가 실무 키워드 가중치 Top 10**")
            kw_list = cpc_scores.get("high_cpc_keywords", [])
            if kw_list:
                df_kw = pd.DataFrame(kw_list).set_index("keyword")["score"]
                hbars(df_kw, "가중치 점수", height=250)
            else:
                st.info("고단가 키워드 집계 데이터가 없습니다.")

        with tabs_sub[2]:
            st.markdown("**오프토픽 및 품질 미달 차단 추이**")
            if error_trends:
                df_err = pd.DataFrame(error_trends).fillna(0)
                st.dataframe(df_err, width="stretch")
            else:
                st.info("오류 및 차단 집계 기록이 없습니다.")


def render_cpc_optimization_dashboard() -> None:
    """Streamlit 현황판에 고CPC 실무 3D 콘텐츠 집중도와 오프토픽 차단 현황을 시각화하는 렌더링 함수."""
    return render_niche_performance_dashboard()


def render_cpc_optimization_status() -> None:
    """Streamlit 현황판 사이드바 또는 대시보드에 실무 3D 콘텐츠의 도메인별 CPC 최적화 상태와 오류 태그 현황을 시각적으로 렌더링합니다."""
    try:
        import evolve
        cpc_metrics = evolve.summarize_cpc_optimization_metrics()
        error_trends = evolve.summarize_error_trends()
        dist_report = evolve.analyze_3d_content_distribution()
    except Exception as e:
        log.warning("CPC 최적화 상태 렌더링 중 오류 발생: %s", e)
        cpc_metrics = {"total_practical_posts": 0, "cpc_score_avg": 0.0, "domains_breakdown": {}}
        error_trends = {}
        dist_report = {"counts": {}}

    with st.container(border=True):
        st.markdown("**🧊 도메인별 CPC 최적화 및 오류 태그 현황**")
        col1, col2 = st.columns(2)
        col1.metric("실무 고CPC 콘텐츠", f"{cpc_metrics.get('total_practical_posts', 0):,}건")
        col2.metric("평균 CPC 점수", f"{cpc_metrics.get('cpc_score_avg', 0.0):.2f}점")

        st.caption("도메인별 3D 콘텐츠 집중도 및 오프토픽·품질 오류 태그 차단 현황입니다.")
        domains_bd = cpc_metrics.get("domains_breakdown", {})
        if domains_bd:
            for dom, cnt in domains_bd.items():
                st.caption(f"· {dom}: 실무 고CPC {cnt}건")
        else:
            st.caption("· 도메인별 집계 데이터가 아직 없습니다.")

        st.markdown("**🚨 오류 태그 현황 (오프토픽·품질 미달)**")
        if error_trends:
            total_errors = sum(sum(err_dict.values()) for err_dict in error_trends.values())
            st.caption(f"· 누적 차단 및 오류 감지: 총 {total_errors:,}건")
            for dom, err_dict in error_trends.items():
                err_summary = ", ".join(f"{k} {v}건" for k, v in err_dict.items())
                st.caption(f"  - [{dom}] {err_summary}")
        else:
            st.caption("· 현재 기록된 오류 태그가 없습니다.")


def render_practical_content_metrics() -> None:
    """실무 3D 튜토리얼 및 스크립트 콘텐츠의 수집/발행 성공률 통계를 사이드바 또는 개요 영역에 시각적으로 요약 렌더링합니다."""
    runs = load_runs()
    mem = load_remote_memory()
    total_collected = sum(int(r.get("collected", 0) or 0) for r in (mem.get("runs") or []))
    total_saved = sum(int(r.get("saved", 0) or 0) for r in (mem.get("runs") or []))
    total_published = sum(int(r.get("published", 0) or 0) for r in (mem.get("runs") or []))
    success_rate = (total_saved / total_collected * 100) if total_collected > 0 else 0.0

    with st.container(border=True):
        st.markdown("**🎯 실무 3D 튜토리얼 및 스크립트 콘텐츠 성과 요약**")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("누적 수집", f"{total_collected:,}건")
        c2.metric("저장 완료", f"{total_saved:,}건")
        c3.metric("발행 성공률", f"{success_rate:.1f}%")
        c4.metric("티스토리 발행", f"{total_published:,}건")
        st.caption("실무 Maya, 3ds Max, Blender 튜토리얼 및 스크립트 활용법 중심의 고CPC 콘텐츠 수집/발행 성공 통계입니다.")
        render_cpc_optimization_status()


# ─────────────────────────── 개요 ───────────────────────────
with h_trend:
    if df.empty:
        st.warning("아직 수집된 글이 없습니다.")
    else:
        day = df["수집일"].dt.strftime("%Y-%m-%d")
        yday = (datetime.now(KST) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        n_today, n_yday = int((day == today).sum()), int((day == yday).sum())
        perf = core._load_json(core.ROOT / "memory" / "performance.json", {})

        with st.container(border=True):
            _trend_h = st.empty()
            # 날짜 단위 막대: 시간축(03 AM …)은 의미 없음 → 14일을 빠짐없이 '10/19 (월)' 글자 축으로, 수집 없는 날은 0
            days = pd.date_range(end=pd.Timestamp.now(tz="Asia/Seoul").normalize(), periods=14, freq="D").date
            daily = (df.assign(날짜=df["수집일"].dt.date).groupby(["날짜", "도메인"]).size().unstack(fill_value=0)
                     .reindex(days, fill_value=0))
            # 기초 가이드도 같은 날짜로 쌓음 — 소식만 세면 '오늘 올린 콘텐츠'(가이드 포함)와 숫자가 안 맞았음 (2026-11-29)
            try:
                import guides as _g
                gd = pd.Series([pd.Timestamp(x["at"]).tz_convert("Asia/Seoul").date() for x in _g.load_all() if x.get("at")])
                daily["기초 가이드"] = gd.value_counts().reindex(days, fill_value=0).values
            except Exception:  # noqa: BLE001
                pass
            daily.index = [f"{d:%m/%d}({'월화수목금토일'[d.weekday()]})" for d in days]
            visits_by_day = (perf.get("pages") or {}).get("daily") or {}
            # 사이트 열기 전 날짜는 0 이 아니라 '없음'(선 끊김) — 첫 방문이 있던 날부터 그림
            first = min((k for k, v in visits_by_day.items() if v), default="")
            visits = pd.Series({lbl: (visits_by_day.get(str(d), 0) if str(d) >= first else None)
                                for lbl, d in zip(daily.index, days)}, dtype="float") if visits_by_day else None
            vbars(daily, "올린 콘텐츠", line=visits, line_title="방문", height=200)
            _ng = int(daily["기초 가이드"].sum()) if "기초 가이드" in daily else 0
            _trend_h.markdown("**14일 콘텐츠·방문 추이** <span style='color:#f59e0b'>━ 방문(오른쪽 축)</span>", unsafe_allow_html=True,
                              help=f"14일 합계 {int(daily.values.sum())}건 (소식 {int(daily.values.sum()) - _ng} · 기초 가이드 {_ng}) · 하루 평균 {daily.values.sum() / 14:.1f}건"
                              + (f" · 방문 {int(visits.sum(skipna=True))}회" if visits is not None else ""))
        with h_dist:
            a, b = st.columns(2)
            with a, st.container(border=True):
                st.markdown("**많이 다룬 도구 Top 10**")
                top = (df["도메인"] + " › " + df["카테고리"].fillna("기타")).value_counts().head(10).sort_values()
                hbars(top, "글 수")
            with b, st.container(border=True):
                st.markdown("**콘텐츠 유형 분포**")
                if "유형" in df.columns:
                    hbars(df["유형"].replace("", "미분류").value_counts(), "글 수")
            st.markdown("**최근 글**")
            cols = st.columns(3)
            for i, (_, r) in enumerate(df.head(6).iterrows()):
                with cols[i % 3], st.container(border=True):
                    if isinstance(r.get("이미지"), str) and r["이미지"]:
                        st.image(r["이미지"], width="stretch")
                    link = r.get("사이트") if isinstance(r.get("사이트"), str) else r["원문"]
                    st.markdown(f"**[{r['제목']}]({link})**")
                    st.caption(f"{r['도메인']} › {r['카테고리']}" + (f" · {r['유형']}" if r.get("유형") else ""))


# ─────────────────────────── 글 목록 ───────────────────────────
with t_list:
    if df.empty:
        st.info("수집된 글이 없습니다.")
    else:
        c1, c4, c5, c2, c3 = st.columns([2, 2, 2, 2, 3])
        dom = c1.multiselect("도메인", sorted(df["도메인"].dropna().unique()))
        cat = c4.multiselect("도구·제품", sorted(df["카테고리"].replace("", pd.NA).dropna().unique()))
        topic = c5.multiselect("유형", core.TOPICS) if "유형" in df.columns else []
        stat = c2.multiselect("상태", sorted(df["상태"].dropna().unique()))
        q = c3.text_input("검색 (제목·태그)")
        view = df
        if dom:
            view = view[view["도메인"].isin(dom)]
        if cat:
            view = view[view["카테고리"].isin(cat)]
        if topic:
            view = view[view["유형"].isin(topic)]
        if stat:
            view = view[view["상태"].isin(stat)]
        if q:
            view = view[view["제목"].str.contains(q, case=False) | view["태그"].str.contains(q, case=False)]
        st.caption(f"{len(view)}건")
        st.caption("✅ **추천**한 글은 사이트 홈 '에디터 추천'에 올라가고, 🚫 **숨김**한 글은 사이트에서 빠집니다. "
                   "숨길 때 **숨김 사유**(예: 주제와 무관, 번역 이상, 광고성)를 적으면 AI 관리자가 같은 유형을 덜 모으도록 학습합니다.")
        edited = st.data_editor(
            view, width="stretch", hide_index=True, key="curate",
            disabled=[c for c in view.columns if c not in ("추천", "숨김", "숨김 사유")],
            column_order=["추천", "숨김", "숨김 사유"] + [c for c in view.columns
                                                     if c not in ("추천", "숨김", "숨김 사유", "ID")],
            column_config={"추천": st.column_config.CheckboxColumn("✅ 추천", width="small"),
                           "숨김": st.column_config.CheckboxColumn("🚫 숨김", width="small"),
                           "숨김 사유": st.column_config.SelectboxColumn(
                               "숨김 사유", width="medium",
                               options=["", "주제와 무관", "번역·용어 이상", "광고·홍보성", "중복 기사", "내용 부실", "기타"]),
                           "이미지": st.column_config.ImageColumn(width="small"),
                           "원문": st.column_config.LinkColumn(),
                           "사이트": st.column_config.LinkColumn(display_text="게시판 보기"),
                           "티스토리": st.column_config.LinkColumn(),
                           "수집일": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")})
        if "ID" in view.columns:
            changes, reasons = {}, {}
            for (_, a), (_, b) in zip(view.iterrows(), edited.iterrows()):
                if (a["추천"], a["숨김"], a.get("숨김 사유", "")) != (b["추천"], b["숨김"], b.get("숨김 사유", "")):
                    changes[b["ID"]] = "hide" if b["숨김"] or b.get("숨김 사유") else "pick" if b["추천"] else ""
                    if b.get("숨김 사유"):
                        reasons[b["ID"]] = b["숨김 사유"]
            if changes and st.button(f"💾 선택 {len(changes)}건 저장 · 사이트에 반영", type="primary"):
                core.set_curation(changes, reasons)
                err = core.git_sync(["memory/curation.json"], "chore(curation): 에디터 추천/숨김")
                if err:
                    st.error(f"로컬 저장됨, GitHub 반영 실패: {err}")
                else:
                    st.toast("✅ 저장됨 — 다음 사이트 배포부터 반영됩니다")
                st.cache_data.clear()

    # 기초 가이드 검토: AI 가 만든 가이드를 사람이 확인 → '검토 완료' 표시 또는 사이트에서 숨김
    import guides as _guides
    all_g = _guides.load_all()
    gstate = core.curation_state()
    unreviewed = [g for g in all_g if not gstate.get("learn:" + g["id"])]
    with st.expander(f"📚 기초 가이드 검토 — 검토 대기 {len(unreviewed)}개 / 전체 {len(all_g)}개"):
        st.caption("사이트에서 내용을 확인한 뒤 '검토 완료'를 누르면 가이드에 ✔ 검토됨 표시가 붙고, "
                   "틀린 내용이 있으면 '숨김'으로 사이트에서 뺍니다.")
        for g in unreviewed[:15]:
            c1, c2, c3 = st.columns([5, 1, 1])
            c1.markdown(f"[{g['tool']} · {g['title']}]({SITE_URL}learn/{g['id']}/)")
            if c2.button("✔ 검토 완료", key=f"rev_{g['id']}"):
                core.set_curation({"learn:" + g["id"]: "ok"})
                core.git_sync(["memory/curation.json"], "chore(curation): 기초 가이드 검토")
                st.rerun()
            if c3.button("숨김", key=f"ghide_{g['id']}"):
                core.set_curation({"learn:" + g["id"]: "hide"}, {"learn:" + g["id"]: "가이드 내용 오류"})
                core.git_sync(["memory/curation.json"], "chore(curation): 기초 가이드 숨김")
                st.rerun()
        if not unreviewed:
            st.success("모든 가이드를 검토했습니다")

    # 운영자 실무 팁: AI 가 흉내 낼 수 없는 '직접 해 본 경험' — 사이트 차별성·신뢰의 핵심
    with st.expander("✍️ 운영자 실무 팁 쓰기 — 사이트에 '운영자 실무 팁'으로 표시됩니다"):
        st.caption("직접 써 보며 얻은 요령, 자주 막히는 지점, 회사에서 쓰는 방법 등 한두 줄이면 충분합니다. "
                   "비우고 저장하면 삭제됩니다. 팁을 단 가이드는 검토 완료로도 표시돼요.")
        tip_map = core.tips()
        kind = st.radio("대상", ["📚 기초 가이드", "📰 소식 글"], horizontal=True, key="tip_kind")
        if kind == "📚 기초 가이드":
            opts = {f"learn:{g['id']}": f"{g['tool']} · {g['title']}" + (" ✍️" if tip_map.get(f"learn:{g['id']}") else "")
                    for g in all_g}
        else:
            recent = df.head(60) if not df.empty and "ID" in df.columns else df
            opts = {f"p:{r['ID']}": f"{r['카테고리']} · {r['제목']}" + (" ✍️" if tip_map.get(f"p:{r['ID']}") else "")
                    for _, r in recent.iterrows()} if "ID" in recent.columns else {}
        if opts:
            target = st.selectbox("어느 글에", list(opts), format_func=lambda k: opts[k], key="tip_target")
            text = st.text_area("실무 팁", tip_map.get(target, ""), height=120, key=f"tip_text_{target}",
                                placeholder="예: Bend 는 Segments 를 축 방향으로 최소 20 이상 주고, Limits 로 끝만 휘게 하면 파이프 이음새가 깔끔해요.")
            if st.button("💾 팁 저장 · 사이트 반영", type="primary", key="tip_save"):
                core.set_tip(target, text)
                paths = ["memory/tips.json"]
                if target.startswith("learn:") and text.strip():
                    core.set_curation({target: "ok"})
                    paths.append("memory/curation.json")
                err = core.git_sync(paths, "content(tips): 운영자 실무 팁")
                if err:
                    st.error(f"이 PC에는 저장됐지만 GitHub 반영 실패: {err}")
                else:
                    st.toast("✅ 저장 — 몇 분 뒤 사이트에 표시됩니다")
                st.rerun()

# ─────────────────────────── 자동화 상태 ───────────────────────────
@st.cache_data(ttl=300)
def pull_latest() -> str:
    """GitHub 에서 AI 관리자 제안 등 최신 memory 를 내려받음 (5분에 한 번)."""
    return core.git_sync() or ""


def save_manager(msg: str) -> None:
    err = core.git_sync(["memory/proposals.json"], f"chore(manager): {msg} [skip ci]")
    if err:
        st.error(f"이 PC에는 저장됐지만 GitHub 반영 실패: {err}")


CAT_ICON = {"콘텐츠": "📝", "수집": "📥", "사이트·UX": "🎨", "검색(SEO)": "🔎", "운영·비용": "⚙️", "수익": "💰", "현황판": "🧭"}

with t_auto:
    import manager
    pull_latest()
    mb = manager.board()
    rep = mb["report"]
    st.subheader("🧭 AI 관리자")
    st.caption("AI가 하루 한 번 사이트·수집·검색·독자 지표를 분석해 개선안을 올립니다. "
               "수락·보류·거절과 그 이유를 남기면 다음 분석에서 취향을 배웁니다.")
    opened = [x for x in mb["proposals"] if x["status"] == "new" and (x.get("site") or "3dflowhub") == "3dflowhub"]
    rate = manager.acceptance_rate()
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("검토 대기", len(opened))
    k2.metric("수락률", f"{int(rate * 100)}%" if rate is not None else "-")
    k3.metric("직접 작업 필요", len(manager.manual_todo("3dflowhub")),
              help="수락했지만 자동으로 처리할 수 없어 직접(또는 Claude 에게 맡겨) 해야 하는 일 — 아래 '🛠 직접 작업' 보기")
    k4.metric("마지막 분석", ago(rep.get("at", "")) if rep else "없음", help="AI 관리자가 마지막으로 사이트를 분석한 시각")
    if rep:
        with st.container(border=True):
            st.markdown(f"**오늘의 진단** · {kst(rep.get('at', ''))}")
            st.write(rep.get("text", ""))
    with st.container(border=True):
        t1, t2 = st.columns([3, 1.2])
        t1.markdown("**🤖 자동 모드**  \n켜면 AI 관리자가 오늘 남은 AI 사용량을 뉴스 요약·기초 가이드·도구별 정리에 "
                    "알아서 나눠 올리고, 위험도 '낮음' 제안(키워드·가이드 주제)만 스스로 수락합니다. "
                    "편집 지침·피드(중간)와 설정·직원(높음) 제안은 계속 여기서 결정합니다.")
        on = t2.toggle("자동 모드", value=bool(cfg.get("auto_mode")), key="auto_mode_toggle")
        if on != bool(cfg.get("auto_mode")):
            core.save_config({"auto_mode": on})
            err = core.git_sync(["config.json"], f"chore(config): 자동 모드 {'켜기' if on else '끄기'}")
            if err:
                st.error(f"이 PC에는 저장됐지만 GitHub 반영 실패: {err}")
            else:
                st.toast("🤖 자동 모드를 켰습니다 — 다음 수집부터 적용" if on else "자동 모드를 껐습니다")
            st.rerun()
        plan = core._load_json(manager.PLAN_PATH, {})
        if plan.get("day") != core.llm_day():
            plan = manager.plan_today()
        if on or plan:
            tg, dn = plan.get("today_target", {}), plan.get("done", {})
            st.caption(f"오늘 남은 AI 여력 **{plan.get('capacity_left', 0)}회** · 리셋(한국 {core.llm_reset_kst()})까지 "
                       f"수집 약 {plan.get('runs_left', 0)}회 · 배분 근거: {plan.get('reason', '')}")
            c1, c2, c3 = st.columns(3)
            for col, key, label, now_key in ((c1, "news", "📰 뉴스 요약", "news_per_run"),
                                             (c2, "guides", "📚 기초 가이드", "guides_now"),
                                             (c3, "roundups", "🧭 도구별 정리", "roundups_now")):
                share = int((plan.get("alloc") or {}).get(key, 0) * 100)
                done, target = dn.get(key, 0), tg.get(key, 0)
                col.metric(f"{label} · 배분 {share}%", f"{done}건", help="오늘(태평양 자정 기준) 올린 수")
                col.caption((f"남은 목표 약 {target}건" if target else "지금은 만들 거리 없음")
                            + f" · 이번 실행 {plan.get(now_key, 0)}건" + ("" if on else " (자동 모드에서)"))
    a1, a2 = st.columns([1.4, 3])
    if a1.button("🔍 지금 분석 요청", help="AI 1회 사용 — 지금 지표로 바로 분석합니다", width="stretch"):
        with st.spinner("AI 관리자가 지표를 분석하는 중…"):
            try:
                if manager.review(force=True):
                    save_manager("AI 관리자 분석")
                    st.toast("✅ 새 분석이 올라왔습니다")
                else:
                    st.warning("AI 한도가 부족해 분석하지 못했습니다")
            except Exception as e:
                st.error(f"분석 실패: {e}")
        st.rerun()
    a2.caption("자동 분석: GitHub 수집 실행 때 하루 1회 · 의견을 보내면 다음 실행 때 답변")

    view = st.segmented_control(
        "보기", ["새 제안", "🛠 직접 작업", "수락", "보류", "거절", "완료"], default="새 제안",
        label_visibility="collapsed", key="mgr_view")
    if view == "🛠 직접 작업":
        todo = manager.manual_todo("3dflowhub")
        st.caption("수락한 일은 코딩 에이전트가 3시간마다 코드로 처리합니다(성공하면 자동 완료). 에이전트가 보류한 것만 직접 하시거나 '요청문'을 복사해 Claude 에게 맡겨 주세요.")
        if not todo:
            st.success("남은 직접 작업이 없습니다")
        for x in todo:
            with st.container(border=True):
                st.markdown(f"**{x['title']}** · 제안: {x.get('by') or '🧭 AI 관리자'} · 수락 {kst(x.get('decided_at', x['at']))}")
                st.code(manager.claude_request(x), language=None, wrap_lines=True)
                if st.button("✔ 완료", key=f"done_{x['id']}", type="primary"):
                    manager.decide(x["id"], "done")
                    save_manager("직접 작업 완료")
                    st.rerun()
    want = {"새 제안": "new", "수락": "accepted", "보류": "held", "거절": "rejected", "완료": "done",
            "🛠 직접 작업": "_none"}.get(view or "새 제안", "new")
    items = [x for x in mb["proposals"] if x["status"] == want and (x.get("site") or "3dflowhub") == "3dflowhub"]
    if not items and want != "_none":  # '🛠 직접 작업' 보기는 위에서 따로 그림
        st.info({"new": "검토할 새 제안이 없습니다. '지금 분석 요청'을 누르거나 다음 자동 분석을 기다려 주세요.",
                 "accepted": "수락한 제안이 없습니다.", "held": "보류한 제안이 없습니다.",
                 "rejected": "거절한 제안이 없습니다.", "done": "완료한 제안이 없습니다."}.get(want, "제안이 없습니다."))
    for x in items[:10]:
        with st.container(border=True):
            act = x.get("action") or {}
            st.caption(f"{CAT_ICON.get(x.get('category'), '•')} {x.get('category')} · 제안: {x.get('by') or '🧭 AI 관리자'} · "
                       f"노력 {x.get('effort')} · 위험 {RISK_KO.get(x.get('risk'), '-')} · "
                       f"{kst(x['at'])[:10]}" + (f" · 기대 효과: {x['expected']}" if x.get("expected") else ""))
            st.markdown(f"#### {x['title']}")
            st.markdown(f"**근거** — {x.get('evidence', '')}")
            st.markdown(f"**제안** — {x.get('proposal', '')}")
            st.caption(("⚡ " if act.get("type") else "🛠 ") + "수락하면: " + manager.describe(act))
            if x["status"] != "new":
                st.caption(f"결정: {manager.STATUS_KO[x['status']]}"
                           + (f" · 사유: {x['note']}" if x.get("note") else "")
                           + (f" · 반영 결과: {x['applied']}" if x.get("applied") else ""))
            if x["status"] in ("new", "held"):
                note = st.text_input("사유·메모 (선택)", key=f"note_{x['id']}", placeholder="예: 좋아요 / 비용이 커서 보류 / 방향이 달라요",
                                     label_visibility="collapsed")
                b1, b2, b3, _ = st.columns([1, 1, 1, 3])
                if b1.button("✅ 수락", key=f"acc_{x['id']}", type="primary", width="stretch"):
                    res = manager.decide(x["id"], "accepted", note)
                    save_manager("제안 수락")
                    st.toast("수락했습니다" + (f" — {res}" if res else ""))
                    st.rerun()
                if x["status"] == "new" and b2.button("⏸ 보류", key=f"hold_{x['id']}", width="stretch"):
                    manager.decide(x["id"], "held", note)
                    save_manager("제안 보류")
                    st.rerun()
                if b3.button("✕ 거절", key=f"rej_{x['id']}", width="stretch"):
                    manager.decide(x["id"], "rejected", note)
                    save_manager("제안 거절")
                    st.rerun()

    with st.expander(f"💬 관리자에게 의견·질문 보내기 ({len(mb['messages'])})"):
        with st.form("mgr_msg", clear_on_submit=True, border=False):
            txt = st.text_area("의견", placeholder="예: 3ds Max 플러그인 글을 더 모아줘 / 사이트 첫 화면이 복잡한 것 같아",
                               label_visibility="collapsed")
            if st.form_submit_button("보내기", type="primary") and txt.strip():
                manager.send_message(txt)
                save_manager("관리자에게 의견")
                st.toast("보냈습니다 — 다음 분석 때 답변합니다")
        for m in mb["messages"][:10]:
            st.markdown(f"**나** · {kst(m['at'])}  \n{m['text']}")
            st.markdown(f"> 🧭 {m['reply']}" if m["reply"] else "> ⏳ 다음 분석 때 답변 예정")

    # ── 👥 AI 팀: AI 관리자가 업무에 따라 '채용'한 직원들 ──
    import staff
    st.subheader("👥 AI 팀")
    st.caption("업무가 생기면 AI 관리자가 '채용'을 제안하고, 수락하면 새 직원이 정해진 주기마다 일합니다. "
               "직원의 결과물(홍보 글·제안)에 대한 반응을 보고 스스로 배웁니다.")
    team = staff.roles()
    box_all = staff.outbox()
    for r in [r for r in team.values() if r.get("site", "3dflowhub") == "3dflowhub"]:
        with st.container(border=True):
            mine = [x for x in box_all if x.get("role") == r["id"]]
            h1, h2 = st.columns([4, 1.4])
            h1.markdown(f"**{r['name']}** · {'🟢 근무 중' if r['status'] == 'active' else '⏸ 휴식'} · "
                        f"{r.get('every_hours')}시간마다 · 하루 AI 최대 {r.get('daily_calls')}회")
            h1.caption(r.get("mission", "")[:220])
            h1.caption(f"채용: {r.get('hired_by')}{' · ' + kst(r['hired_at']) if r.get('hired_at') else ''} · "
                       f"마지막 업무: {ago(r['last_run']) if r.get('last_run') else '아직 없음'}"
                       + (f" — {r['last_summary']}" if r.get("last_summary") else "")
                       + (f" · 홍보 글 {len(mine)}개 (게시 {sum(x['status'] == 'posted' for x in mine)}, "
                          f"건너뜀 {sum(x['status'] == 'skipped' for x in mine)})" if mine else ""))
            if h2.button("▶ 지금 일 시키기", key=f"run_{r['id']}", width="stretch", help="AI 1~2회 사용",
                         disabled=r["status"] != "active"):
                with st.spinner(f"{r['name']} 업무 중…"):
                    try:
                        res = staff.run_role(r)
                        core.git_sync(["memory/outbox.json", "memory/roles.json", "memory/proposals.json", "drafts/promo"],
                                      f"chore(staff): {r['name']} 업무 [skip ci]")
                        st.toast(f"완료 — 홍보 글 {res.get('promo', 0)}개, 제안 {res.get('proposal', 0)}개")
                    except Exception as e:
                        st.error(f"업무 실패: {e}")
                st.rerun()
            if h2.button("⏸ 쉬게 하기" if r["status"] == "active" else "▶ 다시 일하게", key=f"pause_{r['id']}",
                         width="stretch"):
                staff.set_status(r["id"], r["status"] != "active")
                core.git_sync(["memory/roles.json"], "chore(staff): 직원 상태 변경 [skip ci]")
                st.rerun()
    with st.expander("📖 업무 교본 — 에이전트들이 일하기 전에 읽는 매뉴얼 (직접 고칠 수 있음)"):
        names = {"common": "공통 (모두)", "manager": "🧭 AI 관리자", "marketer": "📣 마케터", "editor": "✍️ 에디터(요약·정리)",
                 "guide_writer": "📚 기초 가이드 작가", "dev_team": "🛠 개발팀 4대 에이전트", "new_staff": "👋 새 직원 온보딩"}
        pick = st.selectbox("교본", list(names), format_func=lambda k: names[k], key="pb_pick")
        pb_file = core.KNOWLEDGE_DIR / f"{pick}.md"
        pb_text = pb_file.read_text(encoding="utf-8") if pb_file.exists() else ""
        new_text = st.text_area("내용 (마크다운)", pb_text, height=360, key=f"pb_{pick}")
        if new_text != pb_text and st.button("💾 교본 저장", type="primary"):
            pb_file.write_text(new_text, encoding="utf-8")
            err = core.git_sync([f"knowledge/{pick}.md"], f"docs(knowledge): {names[pick]} 교본 수정 [skip ci]")
            if err:
                st.error(err)
            else:
                st.toast("저장했습니다 — 다음 업무부터 이 교본대로 일합니다")
        for r in team.values():
            if r.get("playbook"):
                st.markdown(f"**{r['name']} 직무 교본** (채용 때 AI 관리자가 작성)")
                st.markdown(r["playbook"])
with t_promo:
    with st.expander("📣 홍보 채널 설정"):
        chans = st.text_area("마케터가 글을 써 줄 채널 (한 줄에 하나)",
                             "\n".join(cfg.get("promo_channels") or staff.DEFAULT_CHANNELS), height=120,
                             help="예: 네이버 카페 '3D 그래픽 모임', 디스코드 '블렌더 코리아', 인스타그램")
        if st.button("채널 저장"):
            core.save_config({"promo_channels": [c.strip() for c in chans.splitlines() if c.strip()][:10]})
            core.git_sync(["config.json"], "chore(config): 홍보 채널 [skip ci]")
            st.toast("저장했습니다 — 다음 업무부터 적용")

    st.divider()
    mem = load_remote_memory()
with t_dev:
    st.subheader("마지막 수집 결과")
    if mem.get("runs"):
        last = mem["runs"][-1]
        k = st.columns(4)
        k[0].metric("수집", last.get("collected", 0))
        k[1].metric("저장", last.get("saved", 0))
        k[2].metric("발행", last.get("published", 0))
        k[3].metric("초안", last.get("drafts", 0))
        st.caption(f"실행 시각(UTC): {last.get('at', '')[:19]}  ·  GitHub 최신 기록")
        errs = [x for x in last.get("errors", []) if "news.google.com" not in x]  # 구글 뉴스 0건은 정상
        skips = {"short body": "본문이 너무 짧아 건너뜀", "off-topic": "주제와 무관해 건너뜀",
                 "prefiltered": "3D 관련 어휘가 없어 AI 요약 전에 제외", "question thread": "커뮤니티 질문 글이라 제외"}
        counts = {"short body": last.get("short"), "off-topic": last.get("offtopic"), "prefiltered": last.get("prefiltered"),
                  "question thread": None}
        info = {k: counts[k] or errs.count(k) for k in skips if counts[k] or k in errs}  # 실제 건수(실행 통계) 우선
        if info:
            st.info("정상 필터링 · " + " · ".join(f"{skips[k]} {n}건" for k, n in info.items()))
        quality = {"short post": "요약이 짧음(1,500자 미만)", "low depth": "3D 전문 용어가 적음",
                   "low 3d depth": "실무 툴 이름이 없음"}
        q = [quality[x] for x in dict.fromkeys(errs) if x in quality]
        if q:  # 고장이 아니라 글 품질 경고 — 이런 글은 사이트에는 두되 검색 노출(noindex)·사이트맵에서 자동 제외
            st.warning("📝 품질 경고 (오류 아님) · " + " · ".join(q) + " — 짧고 얕은 글은 검색 노출에서 자동 제외됩니다.")
        for e in dict.fromkeys(x for x in errs if x not in skips and x not in quality):
            if "429" in e or "한도" in e:
                st.warning(f"⏸ AI 일일 한도 소진 — 태평양 자정(한국 오후 4~5시)에 리셋되면 자동 재개됩니다.\n\n`{e[:160]}`")
            elif "delimiter" in e or "Expecting" in e:
                st.warning(f"AI 응답 JSON 형식 오류 (해당 1건만 건너뜀, 이제 자동 복구 시도) · `{e[:120]}`")
            else:
                st.error(e)
    else:
        st.info("기록이 없습니다.")

    st.subheader("GitHub Actions 실행 기록")
    runs = load_runs()
    if runs:
        icon = {"success": "✅", "failure": "❌", "cancelled": "⏹️", None: "⏳"}
        rows = [{"": icon.get(r["conclusion"], "❔"),
                 "워크플로": r["name"],
                 "방식": {"schedule": "자동", "workflow_dispatch": "수동", "push": "푸시"}.get(r.get("event"), r.get("event") or "-"),
                 "시작(KST)": pd.Timestamp(r["created_at"]).tz_convert("Asia/Seoul").strftime("%m-%d %H:%M")
                 if r.get("created_at") else "-",
                 "링크": r.get("html_url") or f"https://github.com/{GH_REPO}/actions"} for r in runs]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True,
                     column_config={"링크": st.column_config.LinkColumn(display_text="열기")})
        # 자동 실행은 크론(schedule) 또는 heartbeat 가 부르는 수동 실행(workflow_dispatch) 둘 다 정상
        if not any(str(r.get("name", "")).startswith("3dflowhub auto") for r in runs):
            st.warning("최근 자동 수집 실행 기록이 없습니다 — heartbeat 워크플로가 멈췄는지 확인해 주세요.")
    else:
        st.info("실행 기록을 불러오지 못했습니다.")

    st.subheader("🔭 이번 주 추천 오픈소스 (GitHub)")
    _sc = core._load_json(core.ROOT / "memory" / "scout.json", {})
    if _sc.get("picks"):
        st.caption(f"AI 관리자가 매주 한 번 고름 · {ago(_sc.get('at', ''))} · 별 150개 이상·최근 3개월 관리·MIT/Apache 등만 · "
                   "설치가 필요한 것은 사장님이 직접 (규칙만 옮겨 쓸 수 있는 건 AI 관리자가 반영)")
        _how = {"adopt-rules": "규칙 옮겨 쓰기", "install": "설치해서 쓰기", "reference": "참고"}
        for _p in _sc["picks"]:
            st.markdown(f"**[{_p['repo']}]({_p['url']})** · ★{_p['stars']:,} · {_p['license']} · {_p['area']}"
                        + (f" · `{_how.get(_p.get('how'), _p.get('how'))}`" if _p.get("how") else "")
                        + f"  \n{_p.get('why') or _p.get('desc', '')}")
    else:
        st.caption("다음 자동 실행 때 첫 추천이 만들어집니다 (주 1회).")
    import showcase as _show
    _ideas = [i for i in _show.auto_items() if i.get("idea")]
    if _ideas:  # 'AI로 만든 3D 웹·툴' 수집 중 AI 관리자가 찾은 우리 사이트 적용 아이디어 — 적용 판단은 '직접 작업' 때
        st.markdown("**💡 다른 사람 작업에서 찾은 적용 아이디어**")
        for _i in _ideas[:8]:
            st.markdown(f"- [{_i['title']}]({_i.get('repo') or _i['url']}) — {_i['idea']}")

    st.subheader("🧬 자율 진화 현황 (strategy.json)")
    try:
        strat = remote_strategy()
    except Exception:
        strat = core.load_strategy()
    s1, s2 = st.columns(2)
    with s1:
        st.markdown("**AI가 스스로 만든 편집 가이드**")
        for n in strat.get("prompt_notes", []):
            st.markdown(f"- {n}")
        st.markdown("**독자 관심 도구 (조회수·추천 학습)**")
        ti = strat.get("tool_interest") or {}
        if ti:
            for d, tools in ti.items():
                st.markdown(f"- {d}: {', '.join(tools)}")
        else:
            st.caption("조회수가 더 쌓이면 자동으로 학습됩니다 (사이트 전체 20회 이상)")
        st.markdown("**자동 추가된 피드**")
        for d, urls in strat.get("extra_feeds", {}).items():
            for u in urls:
                st.markdown(f"- {d}: {u}")
        if strat.get("blocked_feeds"):
            st.caption("차단된 피드: " + ", ".join(strat["blocked_feeds"]))
    with s2:
        st.markdown("**변경 이력**")
        for h in reversed(strat.get("history", [])[-8:]):
            st.markdown(f"- `{h.get('at', '')[:16]}` {h.get('lesson', '')} "
                        f"{'; '.join(h.get('changes', []) + h.get('taxonomy_merges', []))}")
    st.markdown("**현재 세부 카테고리**")
    st.json(core.load_categories(), expanded=False)

    st.subheader("에이전트 교훈 (memory.json)")
    for l in reversed(mem.get("lessons", [])[-10:]):
        st.markdown(f"- {l}")
    with st.expander("TODO.md"):
        st.markdown((core.ROOT / "TODO.md").read_text(encoding="utf-8"))

# ─────────────────────────── 보관함·이력 (홍보 '나중에'·건너뜀·게시 기록) ───────────────────────────
with t_promo:
    import staff as _staff
    import dash_sites as _ds
    st.subheader("🗂 홍보 보관함")
    paused = bool(cfg.get("promo_paused"))
    new_paused = st.toggle("홍보 쉬기 — AI 직원이 새 홍보 글을 만들지 않음 (AI 사용량 절약)", value=paused,
                           help="아직 홍보할 준비가 안 됐을 때. 끄면 다시 만듭니다. 기존 글은 그대로 남습니다.")
    if new_paused != paused:
        core.save_config({**core.load_config(), "promo_paused": new_paused})
        err = core.git_sync(["config.json"], "chore(config): 홍보 쉬기 " + ("켬" if new_paused else "끔"))
        st.toast("저장됨" if not err else err)
        st.rerun()
    box = _staff.outbox()
    later = [x for x in box if x["status"] == "later"]
    site_name = lambda x: _sites.SITES.get(_ds._site_of(x), {}).get("name", "")  # noqa: E731
    st.caption(f"'나중에'로 옮긴 글 {len(later)}개 — 준비되면 꺼내서 올리세요. 대기함에 쌓이지 않아 AI 직원도 홍보를 덜 만듭니다.")
    for x in later[:20]:
        with st.container(border=True):
            st.caption(f"{site_name(x)} · {x.get('channel')} · {_ds._kst(x['at'])}")
            if x.get("title"):
                st.markdown(f"**{x['title']}**")
            st.code(f"{x['body']}\n\n{x['url']}", language=None, wrap_lines=True)
            c1, c2, c3, _ = st.columns([1, 1, 1, 2])
            if c1.button("✅ 게시함", key=f"ar_p_{x['id']}", type="primary", width="stretch"):
                _staff.set_outbox(x["id"], "posted"); _ds._sync(["memory/outbox.json"], "홍보 게시"); st.rerun()
            if c2.button("↩ 대기함으로", key=f"ar_n_{x['id']}", width="stretch"):
                _staff.set_outbox(x["id"], "new"); _ds._sync(["memory/outbox.json"], "홍보 다시 대기"); st.rerun()
            if c3.button("건너뛰기", key=f"ar_s_{x['id']}", width="stretch"):
                _staff.set_outbox(x["id"], "skipped"); _ds._sync(["memory/outbox.json"], "홍보 건너뜀"); st.rerun()
    if len(later) > 20:
        st.caption(f"외 {len(later) - 20}개")

    st.subheader("🧾 홍보 이력")
    done = [x for x in box if x["status"] in ("posted", "skipped")]
    if not done:
        st.info("아직 게시하거나 건너뛴 홍보가 없습니다.")
    else:
        hist = pd.DataFrame([{"상태": "✅ 게시" if x["status"] == "posted" else "건너뜀", "사이트": site_name(x),
                              "채널": x.get("channel", ""), "제목": x.get("title", ""), "만든 날": _ds._kst(x["at"])}
                             for x in done[:200]])
        st.dataframe(hist, hide_index=True, width="stretch")
        skipped = [x for x in done if x["status"] == "skipped"]
        if skipped:
            pick = st.selectbox("건너뛴 글 다시 꺼내기", ["선택…"] + [f"{site_name(x)} · {x.get('title') or x['body'][:30]}" for x in skipped[:50]])
            if pick != "선택…" and st.button("↩ 보관함으로 옮기기"):
                x = skipped[[f"{site_name(y)} · {y.get('title') or y['body'][:30]}" for y in skipped[:50]].index(pick)]
                _staff.set_outbox(x["id"], "later"); _ds._sync(["memory/outbox.json"], "홍보 다시 꺼냄"); st.rerun()

    with st.expander("📝 예전 티스토리 초안 (사용 안 함)"):
        st.caption("티스토리 Open API 종료로 자동 발행 대신 HTML 초안을 만듭니다. "
                   "티스토리 글쓰기 → 우측 상단 '기본모드' → **HTML** 로 바꾼 뒤 붙여넣으세요.")
        drafts = sorted(core.DRAFT_DIR.glob("*.html"), reverse=True) if core.DRAFT_DIR.exists() else []
        st.link_button("GitHub Actions 초안(Artifacts) 받기", f"https://github.com/{GH_REPO}/actions")

        st.markdown("**브라우저 자동 발행** (이 PC 전용 · 최초 1회 `python tistory_publisher.py --login` 필요)")
        n_drafts = len(list(core.DRAFT_DIR.glob("*.html"))) if core.DRAFT_DIR.exists() else 0
        if n_drafts == 0:
            st.info("발행 대기 중인 초안이 없습니다. 위의 '🚀 지금 바로 자료 수집' 을 실행하면 새 초안이 생깁니다.")
        else:
            st.success(f"발행 대기 초안 {n_drafts}개 · 하루 최대 3개까지 발행됩니다.")
        b1, b2, b3 = st.columns(3)
        pub_public = b3.toggle("공개 발행", value=False, help="끄면 비공개로 발행됩니다")

        def _publisher(*args: str) -> None:
            import subprocess, sys
            with st.spinner("티스토리 작업 중… (글 사이 60초 간격)"):
                r = subprocess.run([sys.executable, "tistory_publisher.py", *args], cwd=core.ROOT,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            st.code(((r.stdout or "") + (r.stderr or ""))[-3000:] or "출력 없음")

        if core.CLOUD:
            st.info("브라우저 자동 발행은 로그인된 크롬이 있는 PC 에서만 됩니다. 아래 초안은 복사해서 직접 붙여넣을 수 있어요.")
        if b1.button("🧪 테스트 (발행 안 함)", disabled=core.CLOUD):
            _publisher("--dry-run")
        if b2.button("🚀 초안 발행 (최대 5개)", type="primary", disabled=core.CLOUD):
            _publisher("--publish", "--limit", "5", *(["--public"] if pub_public else []))
        if not drafts:
            st.info("이 PC에 저장된 초안이 없습니다. (클라우드 실행 초안은 위 버튼 → 실행 → Artifacts 에서 받기)")
        for f in drafts[:30]:
            raw = f.read_text(encoding="utf-8")
            title = raw.split("TITLE: ", 1)[-1].split(" |", 1)[0] if raw.startswith("<!-- TITLE") else f.stem
            with st.expander(title):
                body = raw.split("-->\n", 1)[-1]
                st.code(body, language="html")
                st.download_button("HTML 다운로드", body, file_name=f.name, key=f.name)

# ─────────────────────────── 광고 수익 ───────────────────────────
perf = core._load_json(core.ROOT / "memory" / "performance.json", {})
pages_perf = perf.get("pages") or {}
latest = perf.get("latest", {})
with s_set:
    # 휴먼 인터페이스: 끝난 일은 접고 남은 일만 앞에 (진행률로 한눈에)
    _base = (core.load_config().get("site_base_url") or __import__("build_site").BASE_URL)
    checks = [
        ("Google Search Console 등록·사이트맵 제출", True),
        ("광고·제휴 문의 페이지 (/contact/)", True),
        ("개인정보처리방침 페이지 (/privacy/) — 애드센스 필수", True),
        ("방문 통계 연결 (GoatCounter)", bool(cfg.get("goatcounter_code"))),
        ("본인 도메인 연결 (애드센스 승인 조건)", "github.io" not in _base),
        ("애드센스 게시자 ID 등록", bool(cfg.get("adsense_client"))),
        ("네이버 서치어드바이저 등록", bool(cfg.get("naver_site_verification"))),
        ("뉴스레터 구독 칸 (Buttondown)", bool(cfg.get("newsletter_buttondown"))),
    ]
    _done = [l for l, ok in checks if ok]
    _left = [l for l, ok in checks if not ok]
    st.markdown(f"**✅ 수익화 준비 {len(_done)}/{len(checks)}**" + (" — 모두 끝났어요" if not _left else f" — 남은 일 {len(_left)}개"))
    st.progress(len(_done) / len(checks))
    for label in _left:
        st.markdown(f"⬜ {label}")
    with st.expander(f"끝난 항목 {len(_done)}개 보기"):
        for label in _done:
            st.markdown(f"✅ {label}")

    st.divider()
    # 먼저 '지금 상태'를 보여 주고, 아직 안 된 것만 방법을 안내 (이미 끝난 일을 처음부터 다시 하지 않게)
    snaps = core._load_json(core.ROOT / "memory" / "performance.json", {}).get("pages_snapshots") or []
    gc_ok, gc_token_ok = bool(cfg.get("goatcounter_code")), bool(snaps)
    steps = [
        ("방문 통계 (GoatCounter)", gc_ok and gc_token_ok,
         f"연결됨 — 통계 화면: https://{cfg.get('goatcounter_code')}.goatcounter.com (로그인해서 보기만 하면 됩니다)",
         "goatcounter.com 가입 → 아래 칸에 사이트 코드 → 저장. 그다음 GoatCounter Settings → API 에서 토큰(Read statistics) "
         "→ GitHub Secrets `GOATCOUNTER_TOKEN` 등록" if not gc_ok else
         "사이트 코드는 연결됨 — GoatCounter Settings → API 토큰(Read statistics)을 GitHub Secrets `GOATCOUNTER_TOKEN` 에 등록하면 조회수가 들어옵니다"),
        ("애드센스", bool(cfg.get("adsense_client")),
         "광고 코드·ads.txt 연결됨 — 승인 여부는 adsense.google.com → 사이트에서 확인 (승인 전엔 광고가 비어 보임)",
         "애드센스 가입 후 게시자 ID(pub-… 또는 ca-pub-…)를 아래 칸에 넣고 저장"),
        ("뉴스레터 (Buttondown)", bool(cfg.get("newsletter_buttondown")),
         "사용자 이름 연결됨 — Buttondown 계정이 승인돼야 구독 칸이 동작합니다 (승인 전엔 칸을 비우면 사이트에서 숨김)",
         "buttondown.com 가입 → 사용자 이름(Settings → General → Username)을 아래 칸에 넣고 저장"),
        ("검색엔진 등록", bool(cfg.get("naver_site_verification") or cfg.get("google_site_verification")),
         "구글 서치콘솔(HTML 파일)·네이버 서치어드바이저 연결됨 — 각 서비스에서 사이트맵 제출만 확인",
         "서치콘솔·서치어드바이저의 HTML 태그를 아래 ④ 칸에 붙여넣고 저장"),
    ]
    for name, ok, done_txt, todo_txt in steps:
        st.markdown(f"{'✅' if ok else '⬜'} **{name}** — {done_txt if ok else todo_txt}")
    st.caption("값을 바꿀 때만 아래 칸을 고치고 저장하세요. 이미 ✅ 인 항목은 할 일이 없습니다.")
    sc1, sc2, sc3 = st.columns(3)
    gc_code = sc1.text_input("GoatCounter 사이트 코드", cfg.get("goatcounter_code", ""), placeholder="3dflowhub")
    ad_client = sc2.text_input("AdSense 게시자 ID", cfg.get("adsense_client", ""), placeholder="ca-pub-0000000000000000")
    nl_user = sc3.text_input("Buttondown 사용자 이름", cfg.get("newsletter_buttondown", ""), placeholder="3dflowhub")
    st.markdown("**④ 검색엔진 등록** — 구글 서치콘솔·네이버 서치어드바이저에서 받은 **HTML 태그**(`<meta …>` 통째로 붙여넣어도 됨)")
    sv1, sv2 = st.columns(2)
    g_ver = sv1.text_input("구글 소유 확인 태그", cfg.get("google_site_verification", ""),
                           placeholder='<meta name="google-site-verification" content="…">')
    n_ver = sv2.text_input("네이버 소유 확인 태그", cfg.get("naver_site_verification", ""),
                           placeholder='<meta name="naver-site-verification" content="…">')
    if st.button("💾 사이트 설정 저장 (GitHub 반영 → 사이트 재배포)"):
        core.save_config({**core.load_config(), "goatcounter_code": gc_code.strip(), "adsense_client": ad_client.strip(),
                          "newsletter_buttondown": nl_user.strip(),
                          "google_site_verification": g_ver.strip(), "naver_site_verification": n_ver.strip()})
        err = core.git_sync(["config.json"], "chore(config): 사이트 통계·광고 설정")
        if err:
            st.error(err)
        else:
            st.success("저장됨 — 다음 사이트 배포부터 적용됩니다.")

    # ── 2) 보조 채널: 티스토리 ─────────────────────────────────
with t_promo:
    with st.expander("📝 티스토리 (보조 채널 · 하루 3개 발행)"):
        t1, t2, t3 = st.columns(3)
        t1.metric("누적 조회수", latest.get("pv_total", 0))
        t2.metric("최근 30일 글 조회수", latest.get("pv_30d_posts", 0))
        t3.metric("유입(검색)", (latest.get("inflow") or {}).get("searchEngine", {}).get("total", 0)
                  if isinstance(latest.get("inflow"), dict) else 0)
        if st.button("📊 티스토리 + Pages 성과 수집 (이 PC · 티스토리 로그인 필요)"):
            import subprocess, sys
            with st.spinner("통계 수집 중…"):
                r = subprocess.run([sys.executable, "monetize.py"], cwd=core.ROOT, capture_output=True,
                                   text=True, encoding="utf-8", errors="replace",
                                   env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            st.code(((r.stdout or "") + (r.stderr or ""))[-1500:] or "출력 없음")
        if latest.get("posts"):
            st.dataframe(pd.DataFrame([{"글": v["title"], "조회수": v["views"], "주소": k}
                                       for k, v in latest["posts"].items()]).sort_values("조회수", ascending=False),
                         width="stretch", hide_index=True,
                         column_config={"주소": st.column_config.LinkColumn()})
        st.caption(f"수집: {latest.get('at', '-')}")

import gsc
sc = core._load_json(gsc.GSC_PATH, {})
_qs, _ps = sc.get("queries") or [], sc.get("pages") or []


_gname = {f"/learn/{g['id']}/": f"{g.get('tool', '')} · {g.get('name', '')}" for g in __import__("guides").load_all()} if _ps else {}
_gname.update({"/": "홈", "/learn/": "기초 가이드 목록", "/fix/": "오류 해결 목록"})


def _rank_rows(items: list[dict], page: bool = False) -> str:
    def label(u: str) -> str:
        path = u.replace("https://3dflowhub.kr", "")
        return _gname.get(path, path)
    return rows_html([(i, label(x["key"]) if page else x["key"],
                       f"{x['impressions']}회 · {x.get('position') or 0:.0f}위", *([x["key"]] if page else []))
                      for i, x in enumerate(items, 1)])


with s_kpi:
    _imp, _clk = sum(x["impressions"] for x in _ps), sum(x["clicks"] for x in _ps)
    _first = sum(1 for x in _qs if (x.get("position") or 99) <= 10)
    _sum = pd.read_csv(REVENUE_CSV)["revenue"].sum() if REVENUE_CSV.exists() else 0
    c1, c2, c3, c4, c5 = st.columns(5)
    _d = {"delta_color": "off", "delta_arrow": "off"}
    c1.metric("구글 노출 (28일)", f"{_imp:,}회" if _ps else "집계 전", f"갱신 {ago(sc.get('at', ''))}" if _ps else None, **_d,
              help="검색 결과에 우리 페이지가 보인 횟수. 하루 한 번 수집")
    c2.metric("구글 클릭 (28일)", f"{_clk}회" if _ps else "집계 전", f"클릭률 {_clk / _imp * 100:.1f}%" if _imp else None, **_d)
    c3.metric("첫 페이지 검색어", f"{_first}개", f"검색어 {len(_qs)}개 중", **_d, help="평균 순위 10위 안에 든 검색어")
    c4.metric("30일 방문", f"{pages_perf.get('pv_30d', '-')}회", f"하루 평균 {(pages_perf.get('pv_30d') or 0) / 30:.0f}회", **_d)
    c5.metric("누적 수익", f"{_sum:,.0f}원", "직접 입력한 값", **_d, help="애드센스 승인 뒤 아래 '광고 수익 기록'에 넣으면 더해집니다")
    if not _qs:
        st.info("아직 연결되지 않았습니다. GitHub Secret `GSC_SERVICE_ACCOUNT` 를 등록하면 하루 한 번 자동 수집됩니다 (설정 방법은 gsc.py 맨 위 안내).")
    elif sc.get("site") and not sc["site"].startswith("sc-domain:"):
        st.warning(f"예전 주소({sc['site']})에서 읽는 중 — 새 속성 권한 확인 필요: {sc.get('error', '')}")

with s_q, st.container(border=True):
    st.markdown("**많이 보인 검색어** <small>— 노출 · 순위</small>", unsafe_allow_html=True, help="AI가 이 검색어를 키워드·전략에 반영합니다")
    _sorted = sorted(_qs, key=lambda x: (-x["impressions"], -x["clicks"]))
    st.markdown(_rank_rows(_sorted[:8]), unsafe_allow_html=True)
with s_opp, st.container(border=True):
    st.markdown("**순위를 올릴 만한 검색어** <small>— 8~20위</small>", unsafe_allow_html=True,
                help="많이 보이는데 순위가 8~20위인 검색어. 글을 보강하면 클릭이 늘 여지가 큽니다")
    _opp = gsc.opportunities(8)
    if _opp:
        st.markdown(_rank_rows(_opp), unsafe_allow_html=True)
    else:
        st.caption("아직 없음")
with s_pages, st.container(border=True):
    st.markdown("**검색에 많이 보인 페이지** <small>— 누르면 열림</small>", unsafe_allow_html=True)
    st.markdown(_rank_rows(sorted(_ps, key=lambda x: -x["impressions"])[:8], page=True), unsafe_allow_html=True)
if _qs:
    with t_seo, st.expander(f"🔎 검색어 전체 {len(_qs)}개 — 클릭률까지"):
        _q = pd.DataFrame(_sorted)
        _q["ctr"] = _q["ctr"] * 100
        st.dataframe(_q.rename(columns={"key": "검색어", "clicks": "클릭", "impressions": "노출", "ctr": "클릭률", "position": "평균 순위"}),
                     hide_index=True, width="stretch",
                     column_config={"클릭률": st.column_config.NumberColumn(format="%.0f%%", help="클릭 ÷ 노출"),
                                    "평균 순위": st.column_config.NumberColumn(format="%.1f", help="1~10위가 첫 페이지")})

with s_rev:
    st.caption("애드센스 API 는 OAuth 앱 승인이 필요해 일별 수익을 직접 입력/CSV 업로드합니다. 채널별로 기록하면 RPM 을 따로 계산합니다.")
    rev = pd.read_csv(REVENUE_CSV, parse_dates=["date"]) if REVENUE_CSV.exists() else pd.DataFrame(
        {"date": pd.to_datetime([]), "revenue": [], "channel": []})
    if "channel" not in rev.columns:
        rev["channel"] = "티스토리"  # 이전 기록은 티스토리 수익
    with st.expander("수익 입력"):
        a, b, ch, c = st.columns([2, 2, 2, 1])
        d = a.date_input("날짜")
        v = b.number_input("수익(원)", min_value=0.0, step=100.0)
        channel = ch.selectbox("채널", ["GitHub Pages", "티스토리", "기타(제휴 등)"])
        if c.button("추가"):
            rev = pd.concat([rev[~((rev["date"] == pd.Timestamp(d)) & (rev["channel"] == channel))],
                             pd.DataFrame({"date": [pd.Timestamp(d)], "revenue": [v], "channel": [channel]})]
                            ).sort_values("date")
            REVENUE_CSV.parent.mkdir(parents=True, exist_ok=True)
            rev.to_csv(REVENUE_CSV, index=False)
            st.rerun()
        up = st.file_uploader("CSV 업로드 (date,revenue[,channel])", type="csv")
        if up is not None:
            new = pd.read_csv(up, parse_dates=["date"])
            new["channel"] = new["channel"] if "channel" in new.columns else "GitHub Pages"
            rev = pd.concat([rev, new[["date", "revenue", "channel"]]]).drop_duplicates(
                ["date", "channel"], keep="last").sort_values("date")
            rev.to_csv(REVENUE_CSV, index=False)

    period = st.radio("집계 단위", ["일별", "월별", "분기별", "연도별"], horizontal=True)
    if rev.empty:
        st.info("입력된 수익 데이터가 없습니다. 애드센스 승인 후 입력하세요.")
    else:
        freq = {"일별": "D", "월별": "M", "분기별": "Q", "연도별": "Y"}[period]
        rule = {"M": "ME", "Q": "QE", "Y": "YE"}.get(freq, freq)
        agg = rev.pivot_table(index="date", columns="channel", values="revenue", aggfunc="sum").fillna(0)             .resample(rule).sum()
        agg.index = agg.index.to_period(freq).astype(str)
        last30 = rev[rev["date"] >= pd.Timestamp(datetime.now(KST).date()) - pd.Timedelta(days=30)]
        k = st.columns(4)
        k[0].metric("오늘 수익", f"{rev.loc[rev['date'] == pd.Timestamp(today), 'revenue'].sum():,.0f}원")
        k[1].metric(f"최근 {period[:-1]}", f"{agg.iloc[-1].sum():,.0f}원")
        k[2].metric("누적", f"{rev['revenue'].sum():,.0f}원")
        pv = (pages_perf.get("pv_30d") or 0)
        pages_rev = last30.loc[last30["channel"] == "GitHub Pages", "revenue"].sum()
        k[3].metric("Pages RPM (30일)", f"{pages_rev / pv * 1000:,.0f}원" if pv else "-")
        vbars(agg, "수익(원)")

# ─────────────────────────── 설정 (한 번에 저장하는 폼) ───────────────────────────
with t_set:
    st.caption("변경 후 각 영역의 **저장** 버튼을 누르면 이 PC와 GitHub 자동 수집에 함께 반영됩니다.")

    def save(changes: dict, msg: str) -> None:
        core.save_config({**core.load_config(), **changes})
        with st.spinner("GitHub 에 반영 중…"):
            err = core.git_sync(["config.json"], f"chore(config): {msg} [skip ci]")
        if err:
            st.error(f"로컬 저장됨, GitHub 반영 실패: {err}")
        else:
            st.toast(f"✅ 저장됨 — {msg}")

    left, right = st.columns([3, 2])
    with left, st.form("collect"):
        st.subheader("📥 수집")
        c1, c2 = st.columns(2)
        interval = c1.selectbox("수집 주기", list(core.INTERVALS), index=list(core.INTERVALS).index(cfg["interval"]))
        max_items = c2.slider("1시간 이상 주기: 1회 수집 글 수", 5, 30, int(cfg["max_items"]))
        burst = c2.slider("'계속'·10분 주기: 1회 처리 글 수", 1, 10, int(cfg.get("burst_items", 3)))
        domains = c1.multiselect("수집 분야", list(core.DOMAINS), default=[d for d in cfg["domains"] if d in core.DOMAINS],
                                 format_func=lambda d: f"{core.DOMAIN_META.get(d, {}).get('icon', '📁')} {d}")
        c3, c4 = st.columns(2)
        save_notion = False  # 노션 저장은 종료 (GitHub 만 사용)
        publish = c4.toggle("티스토리 초안 생성", value=bool(cfg["publish"]))
        llm_budget = st.number_input("AI 하루 최대 호출 수", 50, 5000, int(cfg.get("llm_daily_budget", 500)), step=50,
                                     help="Gemini 무료 한도 보호 — AI Studio 에서 내 한도를 확인해 맞추세요.")
        if st.form_submit_button("💾 수집 설정 저장", type="primary", width="stretch"):
            if not domains:
                st.error("수집 분야를 하나 이상 선택하세요.")
            else:
                save({"interval": interval, "max_items": max_items, "burst_items": burst, "domains": domains,
                      "save_notion": save_notion, "publish": publish, "llm_daily_budget": llm_budget},
                     f"수집 설정 (주기 {interval})")

    with right, st.container(border=True):
        st.subheader("🧠 AI 사용량 예측")
        iv = INTERVAL_MIN.get(cfg["interval"], 60)
        items = cfg.get("burst_items", 3) if iv < 60 else cfg["max_items"]
        # 키워드는 AI 를 쓰지 않음 → 1회 = 글 요약(+주제 밖 여유) + 가이드·정리(3시간마다 약 2~3회)
        per_run = items * 1.3 + 4 * iv / 180
        need_day = per_run * max(1, 1440 // iv)
        budget, used = int(cfg.get("llm_daily_budget", 500)), core.llm_usage_today()
        fb, cap = core.llm_fallback_usage(), core.llm_capacity_left()
        st.progress(min(1.0, used / budget) if budget else 1.0,
                    text=f"Gemini {used} / {budget}회" + "".join(f" · 예비 {k} {v}회" for k, v in fb.items()))
        k1, k2, k3 = st.columns(3)
        k1.metric("AI 남은 여력", f"{cap}회", help=f"Gemini 잔여 + 예비 AI(Groq 등) 잔여 · 예비 {core.FALLBACK_RESERVE}회는 비상용")
        k2.metric("1회 실행", f"≈{per_run:.0f}회")
        k3.metric("하루 필요", f"≈{need_day:,.0f}회")
        if cfg.get("auto_mode"):
            st.success("🤖 자동 모드: AI 관리자가 남은 여력에 맞춰 수집량을 조절하므로 한도로 멈추지 않습니다")
        elif cap >= need_day * (1 - (datetime.now(KST).hour / 24)):
            st.success("남은 여력 안에서 오늘 계속 수집 가능")
        else:
            mins = int(cap // max(per_run, 1)) * iv
            eta = (datetime.now(KST) + pd.Timedelta(minutes=mins)).strftime("%H:%M")
            st.warning(f"약 {mins // 60}시간 {mins % 60}분 뒤(≈{eta}) 여력 소진 → {core.llm_reset_kst()} 리셋 후 재개")
        st.caption(f"리셋: 매일 미국 태평양 자정 = 한국 {core.llm_reset_kst()[-5:]} · 사용량은 이 PC + GitHub 합산")

    a, b = st.columns(2)
    with a, st.form("mail"):
        st.subheader("✉️ 메일 알림")
        email_to = st.text_input("받는 주소", cfg["email_to"])
        email_per_day = int(st.toggle("아침 브리핑 메일 (8시 이후 하루 한 통)", int(cfg["email_per_day"]) > 0))
        if st.form_submit_button("💾 메일 설정 저장", width="stretch"):
            save({"email_to": email_to, "email_per_day": email_per_day}, "메일 설정")
    with b, st.form("add_domain", clear_on_submit=True):
        st.subheader("➕ 수집 분야 추가")
        new_name = st.text_input("분야 이름", placeholder="예: 3D 프린팅, 모션캡처, XR·메타버스")
        n1, n2 = st.columns([1, 3])
        new_icon = n1.text_input("아이콘", value="📁", max_chars=4)
        new_about = n2.text_input("설명 (AI 분류 기준)", placeholder="3D printing hardware, slicers, materials")
        new_seeds = st.text_input("검색 키워드 (쉼표, 비우면 AI 추천)", placeholder="Bambu Lab, Prusa, resin printer")
        new_feeds = st.text_area("RSS 주소 (줄마다 하나, 선택)", height=68)
        if st.form_submit_button("➕ 분야 추가", width="stretch"):
            name = new_name.strip()[:30]
            if not name:
                st.error("분야 이름을 입력하세요.")
            elif name in core.DOMAINS or name in core.BUILTIN_DOMAINS:
                st.error("이미 있는 분야입니다.")
            else:
                seeds = [x.strip() for x in new_seeds.split(",") if x.strip()]
                if not seeds:
                    try:
                        seeds = core._parse_json(core.llm(
                            f'Field: {name} ({new_about}). Return JSON {{"keywords": [5 short English news search terms]}}',
                            max_tokens=120, json_mode=True)).get("keywords", [])[:6]
                    except Exception as ex:
                        st.warning(f"키워드 추천 실패 — 분야 이름으로 검색합니다: {ex}")
                ok_feeds = []
                for u in [x.strip() for x in new_feeds.splitlines() if x.strip()]:
                    try:
                        if core.fetch_feed(u).entries:
                            ok_feeds.append(u)
                    except Exception:
                        st.warning(f"읽을 수 없는 RSS 제외: {u}")
                custom = dict(cfg.get("custom_domains") or {})
                custom[name] = {"seeds": seeds or [name], "feeds": ok_feeds, "icon": new_icon.strip() or "📁",
                                "about": new_about.strip() or name}
                save({"custom_domains": custom, "domains": list(dict.fromkeys(cfg["domains"] + [name]))}, f"분야 추가 — {name}")

    custom_names = [k for k, v in (cfg.get("custom_domains") or {}).items() if not v.get("archived")]
    if custom_names:
        with st.expander("🗑️ 추가한 분야 보관(수집 중단, 게시판·글은 유지)"):
            del_name = st.selectbox("분야 선택", custom_names)
            if st.button(f"'{del_name}' 보관 처리"):
                custom = dict(cfg["custom_domains"])
                custom[del_name] = {**custom[del_name], "archived": True}
                save({"custom_domains": custom, "domains": [d for d in cfg["domains"] if d != del_name]}, f"분야 보관 — {del_name}")

    st.divider()
    st.subheader("⏰ 기한·알림 관리")
    st.caption("등록한 날짜가 다가오면 현황판 맨 위에 D-day 로 알려 줍니다 (14일 전부터 주황, 3일 전부터 빨강).")
    rems = list(cfg.get("reminders") or [])
    for i, r in enumerate(rems):
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"**{r.get('title')}** · {r.get('date')}" + (f" · {r['note']}" if r.get("note") else ""))
        if c2.button("삭제", key=f"rem_del_{i}"):
            save({"reminders": rems[:i] + rems[i + 1:]}, f"기한 삭제 — {r.get('title')}")
            st.rerun()
    with st.form("reminder_add", clear_on_submit=True):
        r1, r2, r3 = st.columns([2, 1, 2])
        rt = r1.text_input("항목", placeholder="예: 도메인 갱신, 애드센스 심사, 토큰 재발급")
        rd = r2.date_input("날짜")
        rn = r3.text_input("메모 (선택)")
        if st.form_submit_button("➕ 기한 추가") and rt.strip():
            save({"reminders": rems + [{"title": rt.strip()[:40], "date": str(rd), "note": rn.strip()[:100]}]},
                 f"기한 추가 — {rt.strip()[:20]}")
            st.rerun()
    with st.form("token_exp"):
        cur_exp = cfg.get("gh_pat_expires") or ""
        st.markdown("**GitHub 토큰(GH_PAT) 만료일** — 인터넷 현황판에서는 자동으로 알아내 기록합니다. "
                    "이 PC 에서 직접 입력해도 됩니다.")
        te = st.date_input("만료일", value=datetime.fromisoformat(cur_exp).date() if cur_exp else None)
        if st.form_submit_button("저장") and te:
            save({"gh_pat_expires": str(te)}, "GitHub 토큰 만료일")
            st.rerun()

# ─────────────────────────── 오늘 (한눈에: 할 일 · 오늘 성과 · 무엇이 읽히나) ───────────────────────────
with h_dec:
    import manager as _mgr
    plan_t = core._load_json(_mgr.PLAN_PATH, {})
    done_t = _mgr.done_today()
    st.subheader("✅ 결정할 일")
    pend = [x for x in _mgr.board()["proposals"] if x["status"] == "new" and (x.get("site") or "3dflowhub") == "3dflowhub"]
    if not pend:
        st.success("결정할 일이 없습니다 — AI 관리자가 운영 방향에 맞춰 스스로 결정합니다")
    auto_log = [e for e in _mgr._events() if e.get("kind") == "decision" and e.get("auto")
                and e.get("at", "") >= (datetime.now(timezone.utc) - pd.Timedelta(days=2)).isoformat()]
    if auto_log:
        titles = {x["id"]: x["title"] for x in _mgr.board()["proposals"]}
        with st.expander(f"🤖 AI 가 최근 2일 스스로 결정한 것 {len(auto_log)}건 — 틀렸으면 되돌리기"):
            for e in reversed(auto_log[-20:]):
                c1, c2 = st.columns([5, 1])
                c1.markdown(f"{'✅' if e['v'] == 'accepted' else '✕'} **{titles.get(e['id'], e['id'])}**<br>"
                            f"<small>{e.get('note', '')}</small>", unsafe_allow_html=True)
                if c2.button("되돌리기", key=f"undo_{e['id']}_{e['at']}", width="stretch"):
                    _mgr.decide(e["id"], "rejected" if e["v"] == "accepted" else "accepted", "운영자가 AI 결정을 되돌림")
                    save_manager("AI 결정 되돌림")
                    st.rerun()
    for x in pend[:5]:
        with st.container(border=True):
            st.markdown(f"**{x['title']}** · {x.get('category')} · 노력 {x.get('effort')} · 위험 {RISK_KO.get(x.get('risk'), '-')}")
            st.caption("수락하면: " + _mgr.describe(x.get("action")))
            c1, c2, c3, _ = st.columns([1, 1, 1, 3])
            if c1.button("✅ 수락", key=f"t_acc_{x['id']}", type="primary", width="stretch"):
                _mgr.decide(x["id"], "accepted")
                save_manager("제안 수락")
                st.rerun()
            if c2.button("⏸ 보류", key=f"t_hold_{x['id']}", width="stretch"):
                _mgr.decide(x["id"], "held")
                save_manager("제안 보류")
                st.rerun()
            if c3.button("✕ 거절", key=f"t_rej_{x['id']}", width="stretch"):
                _mgr.decide(x["id"], "rejected")
                save_manager("제안 거절")
                st.rerun()

    todo_t = _mgr.manual_todo("3dflowhub")
    if todo_t:
        with st.expander(f"🛠 직접 작업 {len(todo_t)}건 — 코딩 에이전트가 먼저 처리, 보류된 것만 직접"):
            for x in todo_t:
                st.markdown(f"**{x['title']}**")
                st.code(_mgr.claude_request(x), language=None, wrap_lines=True)
                if st.button("✔ 완료", key=f"t_done_{x['id']}"):
                    _mgr.decide(x["id"], "done")
                    save_manager("직접 작업 완료")
                    st.rerun()

with t_promo:
    # 네이버 카페(3dmaxs) 자동 게시 — 승인 모드에선 여기서 승인한 초안만 정해진 요일(월·수·금 20시)에 올라감
    import naver_cafe as _nc
    _cq = _nc.state()["queue"]
    _cw = [x for x in _cq if x["status"] in ("draft", "approved", "failed", "held")]
    _cp = [x for x in _cq if x["status"] == "posted"]
    st.subheader(f"☕ 네이버 카페 3dmaxs ({len(_cw)} 대기 · {len(_cp)} 게시)")
    _cc = _nc._cfg()
    st.caption(("🔌 연결됨" if _nc.enabled() else "⚪ 연결 전 — GitHub Secrets 에 NAVER_CLIENT_ID·NAVER_CLIENT_SECRET·NAVER_REFRESH_TOKEN 등록 필요")
               + f" · {'자동 게시' if _cc['auto'] else '승인한 것만 게시'} · "
               + "·".join("월화수목금토일"[d] for d in _cc["days"]) + f" {_cc['hour']}시 · 게시판 '초보 3DS MAX'")
    for x in _cw[:4]:
        with st.container(border=True):
            st.markdown(f"**{x['subject']}** — `{ {'draft': '승인 대기', 'approved': '승인됨 · 다음 게시 차례', 'failed': '실패', 'held': '보류 · 카페에서 안 보이는 글자 있음'}[x['status']] }`")
            if x.get("error"):
                st.caption(f"실패 이유: {x['error'][:160]}")
            with st.expander("본문 미리보기"):
                st.markdown(x["content"], unsafe_allow_html=True)
            b1, b2 = st.columns(2)
            if x["status"] != "approved" and b1.button("✅ 승인", key=f"cafe_ok_{x['id']}", width="stretch"):
                _nc.set_status(x["id"], "approved"); core.git_sync(["memory/cafe.json"], "chore(cafe): 승인 [skip ci]"); st.rerun()
            if b2.button("건너뛰기", key=f"cafe_skip_{x['id']}", width="stretch"):
                _nc.set_status(x["id"], "skipped"); core.git_sync(["memory/cafe.json"], "chore(cafe): 건너뜀 [skip ci]"); st.rerun()
    if _cp:
        st.caption("최근 게시: " + " · ".join(f"[{p['subject'][:24]}]({p.get('article', '')})" for p in _cp[-3:]))
    st.divider()
    import staff as _staff
    waiting =[x for x in _staff.outbox() if x["status"] == "new" and (x.get("site") or "3dflowhub") == "3dflowhub"]
    st.subheader(f"📣 홍보 대기함 ({len(waiting)})")
    st.caption("마케터가 쓴 초안입니다. 오른쪽 위 복사 아이콘으로 복사해 해당 채널에 올린 뒤 '게시함'을 눌러 주세요. "
               "링크에는 채널 표시가 붙어 있어 어디서 방문이 왔는지 집계됩니다. (자동 게시는 하지 않습니다)")
    if not waiting:
        st.info("대기 중인 홍보 글이 없습니다. 마케터는 하루 한 번 새 초안을 씁니다.")
    for x in waiting[:6]:
        with st.container(border=True):
            st.caption(f"{x.get('channel')} · {kst(x['at'])}")
            if x.get("title"):
                st.markdown(f"**{x['title']}**")
            img_path = core.ROOT / x["image"] if x.get("image") else None
            if img_path and img_path.exists():  # 디자이너가 만든 홍보 이미지
                i1, i2 = st.columns([1, 2])
                i1.image(str(img_path), width="stretch")
                i1.download_button("⬇ 이미지 받기", img_path.read_bytes(), file_name=img_path.name, mime="image/png",
                                   key=f"dl_{x['id']}")
                with i2:
                    st.code(f"{x['body']}\n\n{x['url']}", language=None, wrap_lines=True)
            else:
                st.code(f"{x['body']}\n\n{x['url']}", language=None, wrap_lines=True)
            b1, b2, _ = st.columns([1, 1, 3])
            if b1.button("✅ 게시함", key=f"post_{x['id']}", type="primary", width="stretch"):
                _staff.set_outbox(x["id"], "posted")
                core.git_sync(["memory/outbox.json"], "chore(staff): 홍보 게시 [skip ci]")
                st.rerun()
            if b2.button("건너뛰기", key=f"skip_{x['id']}", width="stretch"):
                _staff.set_outbox(x["id"], "skipped")
                core.git_sync(["memory/outbox.json"], "chore(staff): 홍보 건너뜀 [skip ci]")
                st.rerun()

    import showcase as _sc
    sc_items = _sc.load()
    sc_open = [i for i in sc_items if i["status"] in ("candidate", "asked")]
with h_show:
    st.subheader(f"🎨 이번 주 작품 소개 (진행 중 {len(sc_open)} · 게시 {sum(i['status'] == 'approved' for i in sc_items)})")
    st.caption("커뮤니티에서 좋은 포트폴리오를 찾으면 후보로 등록 → 요청문을 복사해 **작가에게 직접 1:1로** 보내고 → "
               "허락을 받으면 '허락 받음'을 눌러 사이트에 게시합니다. 연락처는 저장하지 않고, 대량 발송은 하지 않습니다.")
    with st.expander("➕ 후보 등록"):
        with st.form("sc_add", clear_on_submit=True):
            c1, c2 = st.columns(2)
            sa, stt = c1.text_input("작가 이름(닉네임)"), c2.text_input("작품 제목")
            su = st.text_input("작품 링크 (ArtStation·Behance·카페 글 등)")
            sn = st.text_input("소개 한 줄 (선택)")
            if st.form_submit_button("후보로 등록") and sa and stt and su.startswith("http"):
                if _sc.add(sa, stt, su, sn):
                    core.git_sync(["content/showcase.json"], "content(showcase): 작품 후보 등록 [skip ci]")
                    st.rerun()
                st.warning("이미 등록된 작품입니다.")
    for it in sc_items:
        if it["status"] == "declined":
            continue
        with st.container(border=True):
            st.markdown(f"**{it['title']}** — {it['artist']} · `{_sc.STATUS[it['status']]}` · [작품 보기]({it['url']})"
                        + (f"  \n{it['note']}" if it.get("note") else ""))
            if it["status"] in ("candidate", "asked"):
                lang = st.radio("요청문 언어", ["한국어", "English"], horizontal=True, key=f"sclang_{it['id']}")
                st.code(_sc.request_message(it, "en" if lang == "English" else "ko"), language=None, wrap_lines=True)
                consent = st.text_input("허락 받은 내용 (예: 10/20 ArtStation 메시지로 동의, 대표 이미지 사용 허락)",
                                        key=f"scc_{it['id']}")
                img = st.text_input("사용 허락 받은 이미지 주소 (선택)", it.get("image", ""), key=f"sci_{it['id']}")
                b1, b2, b3 = st.columns(3)
                if it["status"] == "candidate" and b1.button("요청 보냄", key=f"sca_{it['id']}", width="stretch"):
                    _sc.set_status(it["id"], "asked")
                    core.git_sync(["content/showcase.json"], "content(showcase): 허락 요청함 [skip ci]")
                    st.rerun()
                if b2.button("허락 받음 → 게시", key=f"scok_{it['id']}", type="primary", width="stretch"):
                    try:
                        if img != it.get("image", ""):
                            items = _sc.load()
                            for x in items:
                                if x["id"] == it["id"]:
                                    x["image"] = img.strip()
                            _sc.save(items)
                        _sc.set_status(it["id"], "approved", consent)
                    except ValueError as ex:
                        st.error(str(ex))
                    else:
                        core.git_sync(["content/showcase.json"], "content(showcase): 작품 소개 게시")
                        st.rerun()
                if b3.button("거절·삭제", key=f"scno_{it['id']}", width="stretch"):
                    _sc.set_status(it["id"], "declined")
                    core.git_sync(["content/showcase.json"], "content(showcase): 거절 [skip ci]")
                    st.rerun()
            elif it["status"] == "approved":
                st.caption(f"허락: {it.get('consent', '')}")
                if st.button("게시 내리기 (작가 요청 등)", key=f"scdown_{it['id']}"):
                    _sc.set_status(it["id"], "declined")
                    core.git_sync(["content/showcase.json"], "content(showcase): 게시 내림")
                    st.rerun()

with h_kpi:
    from zoneinfo import ZoneInfo as _ZI
    _today = datetime.now(_ZI("Asia/Seoul")).date()
    done_k = _mgr.done_today(kst=True)  # 한국 날짜 0시 기준
    _pg = (core._load_json(core.ROOT / "memory" / "performance.json", {}).get("pages") or {})
    _daily = _pg.get("daily") or {}
    _v_today = _daily.get(str(_today))
    _v_yday = _daily.get(str(_today - pd.Timedelta(days=1)))
    try:
        import refs as _refs
        _fx = sum(1 for x in _refs.load("fix") + _refs.load("change") if _kst_day(x.get("at", "")) == _today)
    except Exception:
        _fx = 0
    _made = done_k["news"] + done_k["guides"] + done_k["roundups"] + done_k["recipes"] + _fx
    v1, v2, v3, v4, v5 = st.columns(5)
    v1.metric("오늘 방문", f"{_v_today}회" if _v_today is not None else "집계 전",
              (f"{_v_today - _v_yday:+d} 어제보다" if (_v_today is not None and _v_yday is not None) else None),
              help=f"GoatCounter 30분마다 갱신 (마지막 {str(_pg.get('at', ''))[11:16] or '-'}) · 하루 중간 값")
    v2.metric("오늘 올린 콘텐츠", f"{_made}개", f"소식 {done_k['news']} · 가이드 {done_k['guides']}", delta_color="off", delta_arrow="off", help="소식 + 기초 가이드 + 도구별 정리 + 오류 해결·바뀐 점")
    _sc = core._load_json(core.ROOT / "memory" / "search_console.json", {}).get("pages") or []
    v3.metric("구글 검색 (28일)", f"노출 {sum(r['impressions'] for r in _sc):,}" if _sc else "집계 전",
              f"클릭 {sum(r['clicks'] for r in _sc)}" if _sc else None, delta_color="off", delta_arrow="off",
              help="Search Console 하루 1번 수집 · 자세한 검색어는 🔎 검색·수익 탭")
    v4.metric("AI 남은 여력", f"{core.llm_capacity_left()}회", f"오늘 {core.llm_usage_today() + sum(core.llm_fallback_usage().values())}회 사용",
              delta_color="off", delta_arrow="off", help=f"매일 {core.llm_reset_kst()[-5:]} 리셋 (한국 시간)")
    _n_warn = sum(a["level"] in ("error", "warning") for a in alert_items)
    v5.metric("확인할 것", f"{len(todo_items) + _n_warn}건", f"할 일 {len(todo_items)} · 알림 {_n_warn}", delta_color="off", delta_arrow="off", help="내가 할 일 + 주의 알림 · 자세한 내용은 ✅ 할 일 탭")

with h_now, st.container(border=True):
    st.markdown("**지금 볼 것** <small>— 자세히는 ✅ 할 일 탭</small>", unsafe_allow_html=True)
    import alerts as _al
    _soon = (datetime.now(KST) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    _now = ([(_al.ICON[a["level"]], a["title"], "") for a in alert_items if a["level"] in ("error", "warning")]
            + [("🙋", p["title"], "내 할 일") for p in todo_items]
            + [("💬", p["title"], p["due"][5:].replace("-", "/")) for p in ask_items if p.get("due") and p["due"] <= _soon])
    if _now:
        st.markdown(rows_html(_now[:6]), unsafe_allow_html=True)
        if len(_now) > 6:
            st.caption(f"외 {len(_now) - 6}건")
    else:
        st.success("지금 볼 것이 없습니다 — AI 관리자가 처리 중")

with h_more:
    import monetize as _mon
    _rd = core._load_json(core.ROOT / "memory" / "performance.json", {}).get("refs_daily") or {}
    if _rd:
        _rows = [{"날짜": d[5:], "검색·AI": sum((x.get("groups") or {}).get(g, 0) for g in _mon.SEARCH_GROUPS), **(x.get("groups") or {}),
                  "어느 사이트": ", ".join(f"{k} {v}" for k, v in sorted((x.get("sites") or {}).items(), key=lambda kv: -kv[1])[:4])}
                 for d, x in sorted(_rd.items(), reverse=True)[:14]]
        _df = pd.DataFrame(_rows)
        _num = [c for c in _df.columns if c not in ("날짜", "어느 사이트")]
        _df[_num] = _df[_num].fillna(0).astype(int)
        st.dataframe(_df[["날짜", *_num, "어느 사이트"]], width="stretch", hide_index=True)
        st.caption("'직접 접속'은 주소 입력·즐겨찾기·카톡처럼 출처를 알 수 없는 방문입니다. 사장님 방문을 빼려면 쓰는 기기마다 "
                   "https://3dflowhub.kr/#toggle-goatcounter 를 한 번만 여세요.")
    st.caption(f"오늘 올린 것 — 소식 {done_k['news']} · 기초 가이드 {done_k['guides']} · 오류 해결·바뀐 점 {_fx} · "
               f"도구별 정리 {done_k['roundups']} · 품질 보강 {done_k['enriched']}")
    st.caption(f"한국 시간 {_today:%m/%d} 0시부터 · 최근 30일 방문 {_pg.get('pv_30d', '-')}회")
    st.caption(("🤖 자동 모드 켜짐 — AI 관리자가 배분 중" if cfg.get("auto_mode") else "자동 모드 꺼짐 (🤖 AI 관리자 탭에서 켜기)")
               + (f" · 배분 뉴스 {int(plan_t['alloc'].get('news', 0) * 100)}% · 가이드 {int(plan_t['alloc'].get('guides', 0) * 100)}%"
                  f" · 정리 {int(plan_t['alloc'].get('roundups', 0) * 100)}%" if plan_t.get("alloc") else ""))


pg = core._load_json(core.ROOT / "memory" / "performance.json", {}).get("pages") or {}
with h_read, st.container(border=True):
    st.markdown("**무엇이 읽히나** <small>— 30일</small>", unsafe_allow_html=True,
                help="'글'은 본문을 연 횟수, '목록'은 고르는 화면을 연 횟수. 사장님이 둘러본 것도 섞일 수 있어요.")
    _rg = _mon.read_groups(pg)
    if _rg:
        hbars(pd.Series(_rg), height=280)
    else:
        st.caption("다음 방문 통계 수집(30분마다) 후 표시됩니다")

with h_top, st.container(border=True):
    st.markdown("**많이 본 페이지** <small>— 30일</small>", unsafe_allow_html=True)
    _kind = st.segmented_control("종류", ["AI 3D", "가이드", "소식"], default="AI 3D", key="top_kind", label_visibility="collapsed") or "AI 3D"
    if _kind == "AI 3D":
        _top = [(x["title"], x["views"], x["path"].strip("/") + "/") for x in pg.get("other_top") or []
                if x["path"].strip("/").split("/")[0] in _mon.READ_GROUPS["🧊 AI 3D"]]
    else:
        _top = [(v["title"], v["views"], f"learn/{k}/" if _kind == "가이드" else f"p/{k}.html")
                for k, v in (pg.get("learn" if _kind == "가이드" else "posts") or {}).items()]
    _top = sorted(_top, key=lambda x: -x[1])[:6]
    if _top:
        st.markdown(rows_html([(i, t.replace(" - 3dflowhub", ""), f"{n}회", SITE_URL + u) for i, (t, n, u) in enumerate(_top, 1)]),
                    unsafe_allow_html=True)
    else:
        st.caption("아직 데이터 없음")

with h_ref, st.container(border=True):
    _rt = (_rd.get(str(_today)) or {}).get("groups") or {}
    st.markdown(f"**어디에서 왔나** <small>— {'오늘' if _rt else '30일 상위 경로'}</small>", unsafe_allow_html=True,
                help="'직접 접속'은 주소 입력·즐겨찾기·카톡처럼 출처를 알 수 없는 방문")
    if not _rt:  # 오늘 값이 없으면 30일 상위 10개 경로를 같은 이름으로 묶음
        for _n, _c in pg.get("refs") or []:
            _rt[_mon.ref_group(_n)] = _rt.get(_mon.ref_group(_n), 0) + _c
    if _rt:
        hbars(pd.Series(_rt), height=280)
    else:
        st.caption("아직 데이터 없음")
