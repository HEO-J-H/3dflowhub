"""현황판 관제 화면 — 여러 패널(게이지·막대·추이·상태 불빛)이 가운데 허브 그림을 둘러싼 '관제실' 배치 (2026-12-06 사장님 요청).
톤은 지금 현황판 그대로(밝은 징크 + 빨강 포인트). 데이터는 전부 실제 값, AI 사용 없음. ECharts 로 그림."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import core

KST = timezone(timedelta(hours=9))


def data() -> dict:
    import manager
    out: dict = {}
    d = manager.done_today(kst=True)
    out["made"] = [["소식", d.get("news", 0)], ["기초 가이드", d.get("guides", 0)], ["보강", d.get("enriched", 0)],
                   ["도구별 정리", d.get("roundups", 0)]]
    try:
        import guides
        today = datetime.now(KST).strftime("%Y-%m-%d")
        out["made"][2][1] = sum(1 for g in guides.load_all() if str(g.get("improved_at", ""))[:10] >= today) or out["made"][2][1]
    except Exception:  # noqa: BLE001
        pass
    cfg = core.load_config()
    budget = int(cfg.get("llm_daily_budget", 280))
    used = core.llm_usage_today()
    out["ai"] = {"used": used, "budget": budget, "left": core.llm_capacity_left(), "fallback": sum(core.llm_fallback_usage().values())}
    perf = core._load_json(core.ROOT / "memory" / "performance.json", {})
    daily = (perf.get("pages") or {}).get("daily") or {}
    days = [(datetime.now(KST) - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(13, -1, -1)]
    out["visits"] = {"days": [x[5:] for x in days], "v": [int(daily.get(x, 0) or 0) for x in days]}
    pv7 = sum(out["visits"]["v"][-7:]) / 7
    # 최종 보스(하루 1만 원) 단계 — 수익 기록이 아직 없어 방문으로 단계 판정 (Lv1 하루 100명 … 보스 2,000명+수익)
    stages = [(0, "튜토리얼"), (100, "Lv.1"), (500, "Lv.2"), (1000, "Lv.3"), (2000, "최종 보스")]
    cur = max(i for i, (n, _) in enumerate(stages) if pv7 >= n)
    nxt = stages[min(cur + 1, len(stages) - 1)][0] or 1
    out["boss"] = {"stage": stages[cur][1], "pct": min(100, round(pv7 / 2000 * 100, 1)), "next": nxt, "pv7": round(pv7, 1)}
    import sites
    st = []
    for sid, s in sites.SITES.items():
        h = sites.last_health(sid)
        ok = h.get("status") == 200 if h else None
        paused = core.site_paused(sid)
        st.append({"name": s["name"], "ok": ok, "paused": paused})
    out["sites"] = st
    try:
        import naver_cafe
        q = naver_cafe.state().get("queue", [])
        wk = (datetime.now(KST) - timedelta(days=7)).isoformat()
        out["cafe"] = {"posted": sum(1 for x in q if x.get("status") == "posted" and x.get("posted_at", "") >= wk),
                       "failed": sum(1 for x in q if x.get("status") == "failed"),
                       "waiting": sum(1 for x in q if x.get("status") in ("approved", "draft")),
                       "paused": bool(cfg.get("cafe_paused"))}
    except Exception:  # noqa: BLE001
        out["cafe"] = {"posted": 0, "failed": 0, "waiting": 0, "paused": False}
    try:
        import alerts
        out["alerts"] = [a["title"] for a in alerts.collect(cfg) if a["level"] in ("error", "warning")][:6]
    except Exception:  # noqa: BLE001
        out["alerts"] = []
    out["todo"] = len(manager.manual_todo())
    return out


def html(d: dict) -> str:
    j = json.dumps(d, ensure_ascii=False)
    return """<!doctype html><html><head><meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"></script>
<style>
:root{--node:#3F3F46;--bg:#EDECEC;--panel:#F7F7F7;--ink:#09090B;--muted:#5E5E66;--line:#D4D4D8;--accent:#C8260F;--ok:#1f8a3a;--warn:#C8260F}
@media (prefers-color-scheme:dark){:root{--node:#D4D4D8;--bg:#09090B;--panel:#18181B;--ink:#FAFAFA;--muted:#A1A1AA;--line:#27272A;--accent:#FF3B26;--ok:#32D74B}}
*{box-sizing:border-box}body{margin:0;background:transparent;color:var(--ink);font-family:Urbanist,"Pretendard Variable",Pretendard,-apple-system,"Malgun Gothic",sans-serif}
.cc{display:grid;grid-template-columns:1fr 1.5fr 1fr;grid-template-rows:auto auto auto;gap:12px}
.p{background:var(--panel);border-radius:20px;padding:14px 16px;box-shadow:0 6px 14px rgba(0,0,0,.07),0 2px 3px rgba(0,0,0,.08),inset 0 -4px 0 rgba(0,0,0,.06);position:relative;min-height:170px}
.p h3{margin:0 0 6px;font-size:13px;font-weight:700;color:var(--muted);letter-spacing:.02em;display:flex;align-items:center;gap:8px}
.p h3::before{content:"";width:7px;height:7px;border-radius:50%;background:var(--accent)}
.hub{grid-column:2;grid-row:1/3;min-height:360px}
.ch{width:100%;height:150px}.hub .ch{height:330px}
.sites{display:grid;gap:8px;margin-top:6px}.s{display:flex;align-items:center;justify-content:space-between;font-size:14px;font-weight:600}
.dot{width:10px;height:10px;border-radius:50%;display:inline-block;margin-right:8px;background:var(--ok);box-shadow:0 0 0 4px color-mix(in srgb,var(--ok) 18%,transparent)}
.dot.bad{background:var(--warn);box-shadow:0 0 0 4px color-mix(in srgb,var(--warn) 18%,transparent)}.dot.off{background:var(--muted);box-shadow:none}
.big{font-size:34px;font-weight:800;letter-spacing:-.03em}.sub{font-size:12px;color:var(--muted)}
.kv{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;text-align:center;margin-top:10px}.kv b{display:block;font-size:24px}
.tick{grid-column:1/-1;min-height:auto;padding:10px 16px;display:flex;gap:18px;align-items:center;overflow:hidden;white-space:nowrap}
.tick .t{font-size:13px;font-weight:700;color:var(--accent);flex:none}.tick span{font-size:14px}
@media (max-width:900px){.cc{grid-template-columns:1fr 1fr}.hub{grid-column:1/-1;grid-row:auto}}
@media (max-width:520px){.cc{grid-template-columns:1fr}}
</style></head><body><div class="cc">
<div class="p"><h3>오늘 만든 콘텐츠</h3><div id="made" class="ch"></div></div>
<div class="p hub"><h3>3dflowhub 허브 — 연결 상태</h3><div id="hub" class="ch"></div></div>
<div class="p"><h3>최종 보스까지 (하루 1만 원)</h3><div id="boss" class="ch"></div></div>
<div class="p"><h3>AI 여력 (오늘)</h3><div id="ai" class="ch"></div></div>
<div class="p"><h3>사이트 상태</h3><div class="sites" id="sites"></div></div>
<div class="p"><h3>14일 방문 추이</h3><div id="vis" class="ch"></div></div>
<div class="p"><h3>네이버 카페 (이번 주)</h3><div class="kv" id="cafe"></div></div>
<div class="p"><h3>지금 내가 할 일</h3><div class="big" id="todo"></div><div class="sub">AI 관리자가 처리 못 한 일</div></div>
<div class="p tick"><span class="t">알림</span><span id="alerts"></span></div>
</div><script>
const D=""" + j + """;
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function draw(){  // 색은 그릴 때마다 다시 읽음 — 현황판 다크 모드가 늦게 적용되면 글자가 배경색과 같아지던 문제(12/20)
const ink=css('--ink'),mut=css('--muted'),acc=css('--accent'),line=css('--line'),ok=css('--ok');
const base={textStyle:{fontFamily:'Urbanist, Pretendard, sans-serif',color:ink},animationDuration:900};
const c=id=>{const el=document.getElementById(id);echarts.getInstanceByDom(el)?.dispose();return echarts.init(el,null,{renderer:'svg'})};
c('made').setOption({...base,grid:{left:78,right:28,top:6,bottom:6},xAxis:{show:false},yAxis:{type:'category',inverse:true,data:D.made.map(x=>x[0]),axisLine:{show:false},axisTick:{show:false},axisLabel:{color:mut,fontWeight:600}},
 series:[{type:'bar',data:D.made.map(x=>x[1]),barWidth:14,itemStyle:{color:acc,borderRadius:7},label:{show:true,position:'right',color:ink,fontWeight:800}}]});
const pct=Math.min(100,Math.round(D.ai.used/D.ai.budget*100));
c('ai').setOption({...base,series:[{type:'gauge',startAngle:210,endAngle:-30,radius:'92%',center:['50%','58%'],progress:{show:true,width:14,itemStyle:{color:acc}},
 axisLine:{lineStyle:{width:14,color:[[1,line]]}},pointer:{show:false},axisTick:{show:false},splitLine:{show:false},axisLabel:{show:false},
 detail:{offsetCenter:[0,'-6%'],fontSize:24,fontWeight:800,color:ink,formatter:()=>D.ai.used+' / '+D.ai.budget},
 title:{offsetCenter:[0,'48%'],fontSize:11,color:mut},data:[{value:pct,name:'남은 여력 '+D.ai.left+'회 · 예비 사용 '+D.ai.fallback}]}]});
c('boss').setOption({...base,series:[{type:'gauge',startAngle:90,endAngle:-270,radius:'86%',center:['50%','52%'],progress:{show:true,width:12,roundCap:true,itemStyle:{color:acc}},
 axisLine:{lineStyle:{width:12,color:[[1,line]]}},pointer:{show:false},axisTick:{show:false},splitLine:{show:false},axisLabel:{show:false},
 detail:{offsetCenter:[0,'-8%'],fontSize:24,fontWeight:800,color:ink,formatter:()=>D.boss.stage},
 title:{offsetCenter:[0,'26%'],fontSize:12,color:mut},data:[{value:D.boss.pct,name:'최근 7일 하루 방문 '+D.boss.pv7+'명'}]}]});
c('vis').setOption({...base,grid:{left:30,right:10,top:10,bottom:22},xAxis:{type:'category',data:D.visits.days,axisLabel:{color:mut,fontSize:10},axisLine:{lineStyle:{color:line}}},
 yAxis:{type:'value',splitLine:{lineStyle:{color:line}},axisLabel:{color:mut,fontSize:10}},
 series:[{type:'line',smooth:true,data:D.visits.v,symbol:'circle',symbolSize:6,lineStyle:{width:3,color:acc},itemStyle:{color:acc},areaStyle:{color:acc,opacity:.12}}]});
const nodes=[{name:'3dflowhub',x:0,y:0,symbolSize:70},{name:'AI 관리자',x:-170,y:-90},{name:'기초 가이드',x:170,y:-90},{name:'소식',x:-200,y:60},
 {name:'오류 해결',x:200,y:60},{name:'네이버 카페',x:-90,y:150},{name:'은퇴계산기',x:90,y:150},{name:'Pix2Poly',x:0,y:-170}];
const bad=new Set(); if(D.cafe.failed||D.cafe.paused)bad.add('네이버 카페'); D.sites.forEach(s=>{if(s.ok===false)bad.add((s.name.includes('은퇴')||s.name.includes('life'))?'은퇴계산기':s.name.includes('Pix')?'Pix2Poly':s.name)}); if(D.ai.left<=0)bad.add('AI 관리자');
const pausedN=new Set(D.sites.filter(s=>s.paused).map(s=>s.name.includes('Pix')?'Pix2Poly':s.name));
c('hub').setOption({...base,series:[{type:'graph',layout:'none',roam:false,symbolSize:46,
 data:nodes.map(n=>({...n,itemStyle:{color:bad.has(n.name)?css('--warn'):pausedN.has(n.name)?line:(n.name==='3dflowhub'?ink:css('--node')),shadowBlur:18,shadowColor:'rgba(0,0,0,.18)'},
   label:{show:true,position:n.name==='3dflowhub'?'inside':'bottom',color:n.name==='3dflowhub'?css('--panel'):ink,fontWeight:700,fontSize:13}})),
 links:nodes.slice(1).map(n=>({source:'3dflowhub',target:n.name,lineStyle:{color:bad.has(n.name)?css('--warn'):line,width:3,curveness:.15}})),
 lineStyle:{opacity:1},effect:{show:true}}],
 animationDurationUpdate:1200});
document.getElementById('sites').innerHTML=D.sites.map(s=>`<div class="s"><span><i class="dot ${s.paused?'off':(s.ok===false?'bad':'')}"></i>${s.name}</span><span class="sub">${s.paused?'유지 모드':(s.ok===false?'문제':'정상')}</span></div>`).join('');
document.getElementById('cafe').innerHTML=`<div><b>${D.cafe.posted}</b><span class="sub">게시</span></div><div><b>${D.cafe.waiting}</b><span class="sub">대기</span></div><div><b style="color:${D.cafe.failed?acc:ink}">${D.cafe.failed}</b><span class="sub">${D.cafe.paused?'멈춤':'실패'}</span></div>`;
document.getElementById('todo').textContent=D.todo+'건';
document.getElementById('alerts').textContent=D.alerts.length?D.alerts.join('  ·  '):'급한 알림 없음';
}
draw();matchMedia('(prefers-color-scheme: dark)').addEventListener('change',draw);
addEventListener('resize',()=>document.querySelectorAll('.ch').forEach(e=>echarts.getInstanceByDom(e)?.resize()));
</script></body></html>"""
