import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config

DJ = json.load(open(str(config.BASE_DIR / "_jobs_pool_13d.json"), encoding="utf-8"))
DW = json.load(open(str(config.BASE_DIR / "_week13d.json"), encoding="utf-8"))

ND = len(DJ["days"])
NH = len(DJ["hours"])
NB = ND * NH

pools = {}
for name, p in DW["pools"].items():
    v = [0.0] * NB
    frames = p["frames"]
    for m in p["machines"]:
        for k in range(NB):
            v[k] += m["h"][k]
    pools[name] = {"cards": sum(m["cards"] for m in p["machines"]),
                   "machines": len(p["machines"]),
                   "v": [int(round(x * 10)) for x in v],
                   "av": [int(round(min(1.0, frames[k] / 12.0) * 100)) for k in range(NB)]}

snap_total = sum(sum(x["v"]) / 10 for x in pools.values())
MAXJ = config.MAX_JOBS
jobs = DJ["jobs"][:MAXJ]
for jb in jobs:
    jb.pop("pt", None)
pod_total = DJ["pod_total"]
order = ["gy-001", "gy003", "gy-004", "gy-005", "gy006", "wlcb-001", "hk-001", "sz-lab",
         "sh-001", "sh-002", "cn12-001", "verl-hb3", "aiframework-hb3"]

NOW = datetime.now()
nowtxt = NOW.strftime("%Y-%m-%d %H:%M")
TODAY = NOW.strftime("%Y-%m-%d")

# 每天的有效采样时长（用于说明部分天/缺帧）
day_eff = []
for d in range(ND):
    eff = sum(pools[order[0]]["av"][d * NH:(d + 1) * NH]) / 100.0
    day_eff.append(round(eff, 2))

data = {"days": DJ["days"], "hours": DJ["hours"], "nh": NH, "nb": NB, "order": order,
        "pools": pools, "jobs": jobs, "today": TODAY,
        "podTotal": round(pod_total, 1), "snapTotal": round(snap_total, 1),
        "shown": round(sum(j["total"] for j in jobs), 1),
        "queue": DJ.get("queue") or {}, "rejected": DJ.get("rejected") or {},
        "qsec": DJ.get("qsec") or {}, "mach": DJ.get("mach") or []}
payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))

doc = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Job 卡时排行 · 按池 / 按天 / 按时段（全部 9:00–22:00）</title>
<style>
:root{--bg:#eef2f8;--card:#fff;--line:#e2e8f0;--line2:#edf1f7;--ink:#0f172a;--ink2:#475569;--ink3:#94a3b8;--brand:#2563eb;--brand-soft:#e0ebff;--shadow:0 1px 2px rgba(15,23,42,.05),0 10px 26px -20px rgba(15,23,42,.3)}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(165deg,#f9fbfe 0%,#e9eff9 48%,#f2f6fb 100%) fixed;color:var(--ink);font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1320px;margin:0 auto;padding:26px 20px 60px}
h1{font-size:25px;font-weight:700;letter-spacing:.2px;margin:0 0 8px;padding-left:14px;position:relative;color:#0f172a}
h1::before{content:"";position:absolute;left:0;top:3px;bottom:3px;width:5px;border-radius:3px;background:linear-gradient(180deg,#2563eb,#0ea5e9)}
.sub{color:var(--ink3);font-size:12.5px;margin:0}
.filters{position:sticky;top:0;z-index:30;background:rgba(238,242,248,.9);backdrop-filter:blur(8px);
  padding:12px 0 10px;margin:14px 0 4px;border-bottom:1px solid var(--line);display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.filters select,.filters input[type=search]{height:34px;padding:0 10px;border:1px solid var(--line);border-radius:8px;background:#fff;font-size:13px;color:var(--ink);outline:none}
.filters input[type=search]{width:200px}
.filters select:focus,.filters input:focus{border-color:var(--brand);box-shadow:0 0 0 3px var(--brand-soft)}
.filters button{height:34px;padding:0 14px;border:1px solid var(--line);background:#fff;border-radius:8px;color:var(--ink2);cursor:pointer;font-size:13px}
.filters button:hover{border-color:#cfd4dc;color:var(--ink)}
.grow{flex:1}
#dr{position:relative}
#dr>button{height:34px;padding:0 12px;border:1px solid var(--line);background:#fff;border-radius:8px;color:var(--ink);cursor:pointer;font-size:13px;display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
#dr>button:hover{border-color:#cfd4dc}
#dr .drcal{display:none;position:absolute;top:38px;left:0;z-index:60;background:#fff;border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 28px rgba(17,24,39,.12);padding:10px;min-width:264px;max-width:calc(100vw - 40px)}
#dr .drcal.show{display:block}
#dr .drhead{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--ink2);margin-bottom:8px}
#dr .drclose{margin-left:auto;cursor:pointer;color:var(--ink3);font-size:15px;line-height:1;padding:2px 5px;border-radius:5px}
#dr .drwrap{display:flex;gap:18px;align-items:flex-start}
#dr .dcol{flex:0 0 auto}
#dr .dgm{font-size:11.5px;color:var(--ink2);margin-bottom:6px;font-weight:600;text-align:center}
#dr .drclose:hover{color:var(--ink);background:#f1f5fb}
#dr .dgw{display:grid;grid-template-columns:repeat(7,34px);gap:2px;margin-bottom:4px}
#dr .dgw i{font-style:normal;text-align:center;font-size:11px;color:var(--ink3);line-height:22px}
#dr .dgg{display:grid;grid-template-columns:repeat(7,34px);gap:2px}
#dr .dgg button{position:relative;border:0;background:none;height:34px;border-radius:7px;cursor:pointer;font-size:13px;color:var(--ink);display:flex;flex-direction:column;align-items:center;justify-content:center;line-height:1.15;padding:0}
#dr .dgg button .dw{font-size:9.5px;color:var(--ink3)}
#dr .dgg button.off{color:#d3d8df;cursor:default}
#dr .dgg button.today::after{content:"";position:absolute;bottom:3px;left:50%;width:4px;height:4px;margin-left:-2px;border-radius:50%;background:var(--brand)}
#dr .dgg button.in{background:var(--brand-soft)}
#dr .dgg button.a,#dr .dgg button.b{background:var(--brand);color:#fff;font-weight:700}
#dr .dgg button.a .dw,#dr .dgg button.b .dw{color:rgba(255,255,255,.85)}
#dr .dgg button:hover:not(.off):not(.in){background:#f1f5fb}
#dr .drfoot{display:flex;align-items:center;margin-top:8px;min-height:18px}
#drmsg{font-size:11.5px;color:var(--ink3)}
#drmsg.err{color:#dc2626}
.ms{position:relative}
.ms>button{height:34px;padding:0 12px;border:1px solid var(--line);background:#fff;border-radius:8px;color:var(--ink);cursor:pointer;font-size:13px;display:inline-flex;align-items:center;gap:6px}
.ms>button.on{border-color:var(--brand);background:var(--brand-soft);color:#0b4fb3}
.ms>button .cnt{background:var(--brand);color:#fff;border-radius:9px;font-size:11px;padding:0 6px;line-height:16px}
.msmenu{display:none;position:absolute;top:38px;left:0;z-index:40;background:#fff;border:1px solid var(--line);border-radius:10px;box-shadow:0 10px 28px rgba(17,24,39,.12);padding:6px;min-width:210px;max-height:340px;overflow:auto}
.msmenu.show{display:block}
.msmenu label{display:flex;align-items:center;gap:8px;padding:6px 10px;border-radius:6px;font-size:13px;cursor:pointer;color:var(--ink2);white-space:nowrap}
.msmenu label:hover{background:#f5f7fa}
.msmenu input{accent-color:var(--brand)}
.msmenu .sep{height:1px;background:var(--line2);margin:5px 6px}
.msmenu .acts{display:flex;gap:8px;padding:4px 8px 2px}
.msmenu .acts a{font-size:12px;color:var(--brand);cursor:pointer;text-decoration:none}
.kpis{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0 8px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 15px;min-width:106px;box-shadow:var(--shadow)}
.kpi b{display:block;font-size:19px;line-height:1.25;font-variant-numeric:tabular-nums}
.kpi span{color:var(--ink3);font-size:12px}
.kpi.hl{border-color:#d7e3f8;background:#f7faff}
.kpi.hl b{color:#0b4fb3}
.win{background:#fff;border:1px solid #d7e3f8;border-radius:9px;padding:9px 14px;margin:0 0 12px;font-size:13px;color:var(--ink2);display:flex;gap:8px;flex-wrap:wrap;align-items:baseline}
.win b{color:#0b4fb3;font-size:14px}
.win .w2{color:var(--ink3);font-size:12px}
h2{font-size:15px;margin:22px 0 10px}
h2 .h2s{font-weight:400;color:var(--ink3);font-size:12px;margin-left:8px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;box-shadow:var(--shadow)}
table{width:100%;border-collapse:collapse;font-size:13px}
th{background:#f8fafc;border-bottom:1px solid var(--line);padding:9px 12px;text-align:left;font-weight:600;font-size:12px;color:var(--ink2);white-space:nowrap}
th.s{cursor:pointer;user-select:none}th.s:hover{color:var(--brand)}
th .arw{color:#c3c9d2;font-size:9px;margin-left:3px}
td{padding:7px 12px;border-bottom:1px solid var(--line2);vertical-align:middle}
tbody tr:last-child td{border-bottom:none}
tbody tr:hover{background:#f7f9fc}
#jb tr:hover{cursor:pointer}
tbody tr.sel{background:#eef6ff}
tr.dim td{opacity:.45}
tr.selp{background:#f4f8ff}
tr.tot td{font-weight:600;background:#fbfcfd;border-top:2px solid var(--line)}
td.rk{color:var(--ink3);font-variant-numeric:tabular-nums;width:38px}
td.rk.top{color:var(--ink);font-weight:700}
td.jname{max-width:370px}
td.jname .nm{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
td.jname .rp{color:var(--ink3);font-size:11px}
td.n,td.v,td.avg,td.pool{font-variant-numeric:tabular-nums;white-space:nowrap}
td.v{font-weight:600}
.bar{display:inline-block;width:52px;height:6px;background:#eef0f3;border-radius:4px;overflow:hidden;vertical-align:middle}
.bar i{display:block;height:100%;border-radius:4px;background:var(--brand)}
.util{white-space:nowrap;font-variant-numeric:tabular-nums}
.util span{margin-left:7px;font-size:12px;color:var(--ink2)}
.strip{display:inline-flex;gap:2px;align-items:flex-end;height:20px}
.strip i{display:block;width:5px;border-radius:1px;background:#c7dcff}
.strip.d i.on,.strip.h i.on{background:#1f6feb}
.strip.h i{width:4px}
.notes{margin-top:18px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 18px;color:var(--ink2);font-size:12.5px}
.notes ol{margin:8px 0 0;padding-left:20px}.notes li{margin:4px 0}
.empty{padding:28px;text-align:center;color:var(--ink3);font-size:13px}
.chart{padding:12px 16px 16px}
.crow{display:flex;align-items:center;gap:10px;padding:3px 4px;cursor:pointer;border-radius:6px}
.crow:hover{background:#f7f9fc}
.crow.sel{background:#eef6ff}
.crow .cl{width:300px;flex:none;font-size:12px;font-family:ui-monospace,Consolas,monospace;color:var(--ink2);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.crow.sel .cl{color:#0b4fb3;font-weight:600}
.crow .track{flex:1;height:15px;background:#f1f3f6;border-radius:4px;overflow:hidden}
.crow .track i{display:block;height:100%;border-radius:4px;background:var(--brand)}
.crow .cv{width:118px;flex:none;text-align:right;font-size:12px;font-variant-numeric:tabular-nums;color:var(--ink2)}
.chart-cap{font-size:12px;color:var(--ink3);padding:0 0 8px}
.detail{padding:14px 16px 18px;display:none}
.detail.show{display:block}
.dhead{display:flex;flex-wrap:wrap;gap:12px;align-items:baseline;margin-bottom:12px}
.dhead .dn{font-family:ui-monospace,Consolas,monospace;font-size:13px;font-weight:600;word-break:break-all}
.dhead .dr{font-size:12px;color:var(--ink3)}
.hm{border-collapse:separate;border-spacing:3px;font-size:11px}
.hm th{background:none;border:none;padding:0 4px;font-weight:500;color:var(--ink3);font-size:10.5px;text-align:center}
.hm th.dy{text-align:right;padding-right:8px;color:var(--ink2);white-space:nowrap}
.hm td.c{width:52px;height:26px;border:none;padding:0;border-radius:4px;text-align:center;font-variant-numeric:tabular-nums;color:#0f172a}
.hm td.c.hi{color:#fff}
.hm tr.on th.dy{color:#0b4fb3;font-weight:700}
body.embed .wrap{padding-top:14px}body.embed h1,body.embed .sub{display:none}
</style></head><body><div class="wrap">
<script>if(location.search.indexOf('embed')>=0)document.body.classList.add('embed');</script>
<h1>Job 卡时排行 · 按池 / 按天 / 按时段（全部 9:00–22:00）</h1>
<p class="sub">__RANGE__，每日 09:00–22:00 · 数据源 <span style="font-family:ui-monospace,Consolas,monospace">/api/v1/envs/history</span> Pod 生命周期 + <span style="font-family:ui-monospace,Consolas,monospace">/clusters/capacity</span> 快照 · 生成于 __NOW__</p>

<div class="filters">
  <div id="dr">
    <button id="drbtn" type="button"><span id="drbtxt">请选择日期</span><i style="font-style:normal">▾</i></button>
    <div class="drcal" id="drcal">
      <div class="drhead">
        <span id="drlabel"></span>
        <span class="drclose" id="drclose">✕</span>
      </div>
      <div class="drwrap" id="dgg"></div>
      <div class="drfoot"><span id="drmsg"></span></div>
    </div>
  </div>
  <select id="fhour"><option value="all">全部时段 09–22 点</option>__HOUROPTS__</select>
  <div class="ms" id="ms">
    <button id="msbtn">全部资源池 ▾</button>
    <div class="msmenu" id="msmenu">
      <div class="acts"><a data-act="all">全选</a><a data-act="none">清空</a></div>
      <div class="sep"></div>
      __POOLCHK__
    </div>
  </div>
  <input id="fq" type="search" placeholder="搜索 Job 名 / 仓库">
  <button id="fclear">清空选中</button>
  <button id="freset">重置</button>
  <span class="grow"></span>
  <span id="hint" style="color:var(--ink3);font-size:12px"></span>
</div>

<div class="win" id="win"></div>

<h2>筛选口径汇总<span class="h2s">选中时段 + 选中资源池的卡时与利用率（快照口径）</span></h2>
<div class="kpis" id="kpis1"></div>

<h2>资源池卡时<span class="h2s">快照 = 机器真实占用；归因 = Job 明细汇总，未勾选的池置灰</span></h2>
<div class="card"><table>
<thead><tr><th>资源池</th><th>机器</th><th>卡数</th><th>快照卡时</th><th>归因卡时</th><th>可用卡时</th><th>利用率</th><th>归因覆盖</th></tr></thead>
<tbody id="ptb"></tbody></table></div>

<h2>Job 归因<span class="h2s">仅统计选中池内的占用，可直接与上面的快照卡时对比；个别池因快照缺帧会略超 100%</span></h2>
<div class="kpis" id="kpis2"></div>

<h2>Top 15（当前窗口，点击展开该 Job 的天 × 小时分布）</h2>
<div class="card"><div class="chart-cap" id="ccap"></div><div class="chart" id="chart"></div></div>

<h2>Job 排行</h2>
<div class="card"><table id="jt">
<thead><tr><th>#</th><th class="s" data-k="j">Job（仓库）<span class="arw">▲▼</span></th><th>池（当前窗口）</th>
<th class="s" data-k="pods">Pod<span class="arw">▲▼</span></th><th class="s" data-k="v">卡时<span class="arw">▲▼</span></th>
<th class="s" data-k="avg">平均占用卡<span class="arw">▲▼</span></th><th>占归因</th><th>逐日趋势</th><th>时段趋势</th></tr></thead>
<tbody id="jb"></tbody></table></div>

<div class="card detail" id="detail"></div>

<h2>排队与被拒<span class="h2s">窗口内按小时统计：新进入排队的任务数与被拒任务数，可定位到具体机器</span></h2>
<div class="kpis" id="kpis3"></div>
<div class="card"><div class="chart-cap" id="qcap"></div><div class="chart" id="qchart"></div></div>
<div class="card" style="margin-top:12px"><table>
<thead><tr><th>#</th><th>主机</th><th>资源池</th><th>排队次数</th><th>被拒次数</th><th>占窗口合计</th></tr></thead>
<tbody id="qtb"></tbody></table></div>

<div class="notes">
<b>口径说明</b>
<ol>
<li>快照卡时 = Σ(5 分钟快照已用卡数) ÷ 12，是机器真实占用；可用卡时 = Σ(卡数 × 该小时有效采样时长)，完整小时计 1 h。__PARTIALNOTE__利用率 = 快照卡时 ÷ 可用卡时。</li>
<li>Job 归因卡时 = Pod 卡数 × 运行时长，且<b>只累计发生在当前选中资源池内的部分</b>，可直接与「筛选口径汇总」的快照卡时对比，不再混入该 Job 在其他池的占用。未结束的 Pod 只计到生成时刻。</li>
<li>「归因覆盖」= 归因卡时 ÷ 快照卡时，整体约 95%；低于 100% 是未匹配到 Pod 记录的已占卡（系统/监控等），个别池（如 hk-001）因快照采集缺帧会略高于 100%。</li>
<li>窗口 = 选中天数 × 选中小时数：全部时段 = __NB__ h；单日 = 13 h；单日单小时 = 1 h。</li>
<li>Job 名取 <span style="font-family:ui-monospace,Consolas,monospace">job_display_name</span>（含提交版本/分片参数）；「池」列按当前窗口内该 Job 在各选中池的卡时由高到低排列。</li>
<li>排行表收录全窗口合计 ≥ 1 卡时的 Job（共 __SHOWN__ 个），页面最多渲染 500 行，超出请用搜索缩小范围。</li>
<li>排队数 = 该小时新进入排队状态的任务数（排队起点取 fed_queue_since，缺失时按 created_at − pending_duration 推算）；被拒数 = 该小时被拒绝的任务数；机器榜按选中窗口内「排队 + 被拒」合计排序，主机号为脱敏标识。</li>
</ol>
</div>
</div>
<script>
var DATA = __PAYLOAD__;
var state = {d0: Math.max(0, DATA.days.length - 14), d1: DATA.days.length - 1, hour:'all', pools:DATA.order.slice(), q:'', job:null};
var sortKey = 'v', sortDir = -1;
var MAXROWS = 500;
var WD = ['周日','周一','周二','周三','周四','周五','周六'];
var AGG = new Map();
var CACHE = {};

function pad(n){ return (n < 10 ? '0' : '') + n; }
function hourLabel(j){ return pad(DATA.hours[j]) + ':00–' + pad(DATA.hours[j] + 1) + ':00'; }
function dayLabel(d){ var x = new Date(DATA.days[d] + 'T00:00:00'); return DATA.days[d].slice(5) + ' ' + WD[x.getDay()]; }
function dayIdxs(){
  var a = [], i;
  if (state.d1 === null) { if (state.d0 !== null) a.push(state.d0); return a; }
  for (i = state.d0; i <= state.d1; i++) a.push(i);
  return a;
}
function rangeTxt(){
  if (state.d1 === null) return DATA.days[state.d0] + ' ' + WD[new Date(DATA.days[state.d0] + 'T00:00:00').getDay()];
  return DATA.days[state.d0].slice(5) + ' ~ ' + DATA.days[state.d1].slice(5) + '（' + (state.d1 - state.d0 + 1) + ' 天）';
}
function inSel(i){ return state.d0 <= i && i <= (state.d1 === null ? state.d0 : state.d1); }
function hourIdxs(){ return state.hour === 'all' ? DATA.hours.map(function(_, j){ return j; }) : [+state.hour]; }
function selBuckets(){
  if (CACHE.bs) return CACHE.bs;
  var out = [];
  dayIdxs().forEach(function(d){ hourIdxs().forEach(function(j){ out.push(d * DATA.nh + j); }); });
  CACHE.bs = out; return out;
}
function selMask(){
  if (CACHE.mask) return CACHE.mask;
  var m = new Uint8Array(DATA.nb);
  selBuckets().forEach(function(k){ m[k] = 1; });
  CACHE.mask = m; return m;
}
function sparseWin(src){
  if (!src) return 0;
  var s = 0, m = selMask();
  for (var t = 0; t < src.length; t += 2) if (m[src[t]]) s += src[t + 1];
  return s / 10;
}
// 计数类稀疏数组（排队数 / 被拒数 / 排队秒数），不做 0.1 卡时换算
function sparseSum(src){
  if (!src) return 0;
  var s = 0, m = selMask();
  for (var t = 0; t < src.length; t += 2) if (m[src[t]]) s += src[t + 1];
  return s;
}
function fmtDur(sec){
  if (!sec || sec < 1) return '0 分';
  return sec < 3600 ? Math.round(sec / 60) + ' 分' : (sec / 3600).toFixed(1) + ' 小时';
}
function podWin(jb){
  if (!jb.pd || !jb.pd.length) return jb.pods || 0;
  var s = 0, m = selMask();
  for (var t = 0; t < jb.pd.length; t += 2) if (m[jb.pd[t]]) s += jb.pd[t + 1];
  return s;
}
function winHours(){ return dayIdxs().length * hourIdxs().length; }
function inPool(name){ return state.pools.indexOf(name) >= 0; }
function fmt(v, d){ return v >= 1000 ? v.toFixed(0) : v.toFixed(d === undefined ? 1 : d); }
function esc(s){ return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); }
function colorOf(u){ return u >= 80 ? '#b91c1c' : (u >= 50 ? '#1d4ed8' : (u >= 20 ? '#0e7490' : '#8b93a1')); }

// 每 Job 的 130 桶在该窗口内按选中池合并（单位：0.1 卡时）
function buildAgg(){
  AGG = new Map();
  DATA.jobs.forEach(function(jb){
    var a = new Float64Array(DATA.nb);
    state.pools.forEach(function(p){
      var src = jb.p[p]; if (!src) return;
      for (var t = 0; t < src.length; t += 2) a[src[t]] += src[t + 1];
    });
    AGG.set(jb.j, a);
  });
}
function ag(jb){ return AGG.get(jb.j); }
function sumWindow(a){
  var s = 0, bs = selBuckets();
  for (var i = 0; i < bs.length; i++) s += a[bs[i]];
  return s / 10;
}
function valOf(jb){ return sumWindow(ag(jb)); }
function dayVals(jb){
  var a = ag(jb), hs = hourIdxs();
  return DATA.days.map(function(_, d){ var s = 0; hs.forEach(function(j){ s += a[d * DATA.nh + j]; }); return s / 10; });
}
function hourVals(jb){
  var a = ag(jb), ds = dayIdxs();
  return DATA.hours.map(function(_, j){ var s = 0; ds.forEach(function(d){ s += a[d * DATA.nh + j]; }); return s / 10; });
}
function poolWin(jb, p){ return sparseWin(jb.p[p]); }
function snapUsed(name){
  var p = DATA.pools[name], s = 0, bs = selBuckets();
  for (var i = 0; i < bs.length; i++) s += p.v[bs[i]] / 10;
  return s;
}
// 有效采样时长（小时）：完整小时 = 1，缺帧/进行中的小时按 frames/12 折算
function effHours(name){
  var p = DATA.pools[name], s = 0, bs = selBuckets();
  for (var i = 0; i < bs.length; i++) s += p.av[bs[i]] / 100;
  return s;
}
function availOf(name){ return DATA.pools[name].cards * effHours(name); }

function match(jb){
  if (!state.pools.length) return false;
  var v = valOf(jb);
  if (v <= 0.05) return false;
  if (state.q) {
    var t = (jb.j + ' ' + jb.repo).toLowerCase();
    if (t.indexOf(state.q.toLowerCase()) < 0) return false;
  }
  return true;
}
function rows(){
  var hn = winHours();
  var out = DATA.jobs.filter(match).map(function(jb){
    var v = valOf(jb);
    return {jb:jb, v:v, avg: v / hn, pw: podWin(jb)};
  });
  out.sort(function(a, b){
    if (sortKey === 'j') return sortDir * (a.jb.j < b.jb.j ? -1 : 1);
    if (sortKey === 'pods') return sortDir * (a.pw - b.pw);
    if (sortKey === 'avg') return sortDir * (a.avg - b.avg);
    return sortDir * (a.v - b.v);
  });
  return out;
}

function renderWin(){
  var d = rangeTxt();
  var h = state.hour === 'all' ? '每日 09:00–22:00' : hourLabel(+state.hour);
  var ps = state.pools.length === DATA.order.length ? '全部 ' + DATA.order.length + ' 个资源池' :
    (state.pools.length === 0 ? '未选资源池' :
      (state.pools.length <= 3 ? state.pools.join('、') : state.pools.length + ' 个资源池'));
  var eff = 0, cards = 0;
  state.pools.forEach(function(p){ eff += effHours(p) * DATA.pools[p].cards; cards += DATA.pools[p].cards; });
  var effH = cards ? eff / cards : 0;
  var tail = '';
  if (Math.abs(effH - winHours()) > 0.05) {
    tail = '<span class="w2">· 有效采样 ' + effH.toFixed(1) + ' h（含缺帧/未采满折算）</span>';
  }
  document.getElementById('win').innerHTML =
    '<span>统计窗口：</span><b>' + d + '</b><span>· ' + h + '</span><b>' + winHours() + ' h</b>' + tail +
    '<span>·</span><b>' + esc(ps) + '</b>' +
    (state.q ? '<span class="w2">· 搜索「' + esc(state.q) + '」</span>' : '');
}

function poolAttr(){
  var m = {};
  DATA.order.forEach(function(p){ m[p] = 0; });
  DATA.jobs.forEach(function(jb){
    Object.keys(jb.p).forEach(function(p){
      if (!inPool(p)) return;
      m[p] += sparseWin(jb.p[p]);
    });
  });
  return m;
}

function renderKpis(rs, attrMap){
  var cards = 0, snap = 0, attr = 0, pods = 0, cap = 0;
  state.pools.forEach(function(p){ cards += DATA.pools[p].cards; snap += snapUsed(p); attr += (attrMap[p] || 0); cap += availOf(p); });
  rs.forEach(function(r){ pods += r.pw; });
  var effH = cards ? cap / cards : 0;
  var util = cap ? snap / cap * 100 : 0;
  var top10 = 0;
  rs.slice().sort(function(a,b){ return b.v - a.v; }).slice(0,10).forEach(function(r){ top10 += r.v; });
  document.getElementById('kpis1').innerHTML =
    '<div class="kpi hl"><b>' + cards + '</b><span>卡数</span></div>' +
    '<div class="kpi hl"><b>' + Math.round(cap).toLocaleString() + '</b><span>可用卡时</span></div>' +
    '<div class="kpi hl"><b>' + fmt(snap, 0) + '</b><span>快照卡时（实际占用）</span></div>' +
    '<div class="kpi hl"><b style="color:' + colorOf(util) + '">' + util.toFixed(1) + '%</b><span>利用率</span></div>' +
    '<div class="kpi hl"><b>' + (effH ? Math.round(snap / effH) : '-') + '</b><span>平均占用卡</span></div>';
  document.getElementById('kpis2').innerHTML =
    '<div class="kpi"><b>' + rs.length + '</b><span>筛选内 Job 数</span></div>' +
    '<div class="kpi"><b>' + fmt(attr, 0) + '</b><span>归因卡时</span></div>' +
    '<div class="kpi"><b>' + (snap ? (attr / snap * 100).toFixed(0) : '0') + '%</b><span>归因覆盖</span></div>' +
    '<div class="kpi"><b>' + pods + '</b><span>Pod 启动次数</span></div>' +
    '<div class="kpi"><b>' + (attr ? (top10 / attr * 100).toFixed(1) : '0.0') + '%</b><span>Top10 占比</span></div>';
}

function renderPoolTable(attrMap){
  var html = '', tCards = 0, tSnap = 0, tAttr = 0, tMach = 0, tCap = 0;
  state.pools.forEach(function(p){
    tCards += DATA.pools[p].cards; tSnap += snapUsed(p); tAttr += (attrMap[p] || 0);
    tMach += DATA.pools[p].machines; tCap += availOf(p);
  });
  DATA.order.forEach(function(p){
    var o = DATA.pools[p], u = snapUsed(p), a = attrMap[p] || 0, cap = availOf(p);
    var util = cap ? u / cap * 100 : 0, cover = u ? a / u * 100 : 0;
    var dim = inPool(p) ? '' : ' dim';
    var sel = (inPool(p) && state.pools.length < DATA.order.length) ? ' selp' : '';
    html += '<tr class="' + (dim + sel).trim() + '"><td class="pool">' + p + '</td><td class="n">' + o.machines +
      '</td><td class="n">' + o.cards + '</td><td class="v">' + fmt(u, 0) + '</td><td class="n">' + fmt(a, 0) +
      '</td><td class="n">' + Math.round(cap).toLocaleString() + '</td><td class="util"><span class="bar"><i style="width:' +
      Math.min(util, 100).toFixed(1) + '%;background:' + colorOf(util) + '"></i></span><span style="color:' + colorOf(util) + '">' +
      (cap ? util.toFixed(1) + '%' : '-') + '</span></td><td class="n">' + (u ? cover.toFixed(0) + '%' : '-') + '</td></tr>';
  });
  var tUtil = tCap ? tSnap / tCap * 100 : 0;
  html += '<tr class="tot"><td>合计（' + state.pools.length + ' 个池）</td><td class="n">' + tMach +
    '</td><td class="n">' + tCards + '</td><td class="v">' + fmt(tSnap, 0) + '</td><td class="n">' + fmt(tAttr, 0) +
    '</td><td class="n">' + Math.round(tCap).toLocaleString() + '</td><td class="util">' + tUtil.toFixed(1) +
    '%</td><td class="n">' + (tSnap ? (tAttr / tSnap * 100).toFixed(0) + '%' : '-') + '</td></tr>';
  document.getElementById('ptb').innerHTML = html;
}

function renderChart(rs){
  var top = rs.slice().sort(function(a,b){ return b.v - a.v; }).slice(0, 15);
  var max = top.length ? top[0].v : 1;
  var sum = 0; top.forEach(function(r){ sum += r.v; });
  document.getElementById('ccap').textContent = '按 Job 归因 · 当前窗口卡时 Top 15（合计 ' + fmt(sum, 0) + ' 卡时）';
  document.getElementById('chart').innerHTML = top.map(function(r){
    var sel = (state.job === r.jb.j) ? ' sel' : '';
    var w = max ? Math.max(0.6, r.v / max * 100) : 0;
    return '<div class="crow' + sel + '" data-j="' + encodeURIComponent(r.jb.j) + '">' +
      '<span class="cl" title="' + esc(r.jb.j) + '">' + esc(r.jb.j) + '</span>' +
      '<span class="track"><i style="width:' + w.toFixed(1) + '%"></i></span>' +
      '<span class="cv">' + fmt(r.v) + ' 卡时</span></div>';
  }).join('') || '<div class="empty">无匹配 Job</div>';
}

function poolTags(jb){
  var arr = state.pools.map(function(p){ return [p, poolWin(jb, p)]; })
    .filter(function(x){ return x[1] > 0.05; })
    .sort(function(a, b){ return b[1] - a[1]; });
  if (!arr.length) return '-';
  return arr.slice(0, 2).map(function(x){ return x[0]; }).join(' / ') + (arr.length > 2 ? ' +' + (arr.length - 2) : '');
}

function renderTable(rs, attrTotal){
  var shown = rs.slice(0, MAXROWS), maxV = 0;
  shown.forEach(function(r){ if (r.v > maxV) maxV = r.v; });
  document.getElementById('hint').textContent = rs.length > MAXROWS ? ('仅显示前 ' + MAXROWS + ' 条，请用搜索缩小范围') : '';
  document.getElementById('jb').innerHTML = shown.map(function(r, i){
    var jb = r.jb, sel = (state.job === jb.j) ? ' sel' : '';
    var dv = dayVals(jb), dmax = Math.max.apply(null, dv);
    var hv = hourVals(jb), hmax = Math.max.apply(null, hv), hsel = state.hour === 'all' ? -1 : +state.hour;
    var dstrip = '<span class="strip d">' + dv.map(function(v, d){
      var hh = dmax ? Math.max(2, Math.round(v/dmax*20)) : 2;
      return '<i style="height:' + hh + 'px;opacity:' + (dmax ? (0.35 + 0.65*v/dmax).toFixed(2) : 1) + '"' +
        (inSel(d) ? ' class="on"' : '') + ' title="' + dayLabel(d) + ' · ' + v.toFixed(1) + ' 卡时"></i>';
    }).join('') + '</span>';
    var hstrip = '<span class="strip h">' + hv.map(function(v, j){
      var hh = hmax ? Math.max(2, Math.round(v/hmax*20)) : 2;
      return '<i style="height:' + hh + 'px;opacity:' + (hmax ? (0.35 + 0.65*v/hmax).toFixed(2) : 1) + '"' +
        (j === hsel ? ' class="on"' : '') + ' title="' + hourLabel(j) + ' · ' + v.toFixed(1) + ' 卡时"></i>';
    }).join('') + '</span>';
    return '<tr class="' + sel.trim() + '" data-j="' + encodeURIComponent(jb.j) + '">' +
      '<td class="rk' + (i < 3 ? ' top' : '') + '">' + (i + 1) + '</td>' +
      '<td class="jname"><span class="nm" title="' + esc(jb.j) + '">' + esc(jb.j) + '</span><span class="rp">' + esc(jb.repo) + '</span></td>' +
      '<td>' + esc(poolTags(jb)) + '</td>' +
      '<td class="n">' + r.pw + '</td>' +
      '<td class="v">' + fmt(r.v) + '</td>' +
      '<td class="avg">' + r.avg.toFixed(1) + '</td>' +
      '<td><span class="bar"><i style="width:' + (attrTotal ? Math.min(r.v/attrTotal*100, 100).toFixed(1) : 0) + '%"></i></span></td>' +
      '<td>' + dstrip + '</td><td>' + hstrip + '</td></tr>';
  }).join('') || '<tr><td colspan="9" class="empty">无匹配 Job</td></tr>';
}

function renderDetail(){
  var el = document.getElementById('detail');
  if (!state.job) { el.className = 'card detail'; el.innerHTML = ''; return; }
  var jb = DATA.jobs.filter(function(x){ return x.j === state.job; })[0];
  if (!jb) { el.className = 'card detail'; el.innerHTML = ''; return; }
  var a = ag(jb), maxv = 0;
  a.forEach(function(x){ if (x / 10 > maxv) maxv = x / 10; });
  var head = '<tr><th class="dy"></th>' + DATA.hours.map(function(h){ return '<th>' + h + '</th>'; }).join('') + '</tr>';
  var ds = dayIdxs();
  var body = ds.map(function(d){
    var tds = DATA.hours.map(function(_, j){
      var v = a[d * DATA.nh + j] / 10;
      var ratio = maxv ? v / maxv : 0;
      var bg = v > 0 ? 'rgba(31,111,235,' + (0.08 + 0.82 * ratio).toFixed(2) + ')' : '#f5f6f8';
      var cls = 'c' + (ratio > 0.55 ? ' hi' : '');
      return '<td class="' + cls + '" style="background:' + bg + '" title="' + dayLabel(d) + ' ' + hourLabel(j) + ' · ' + v.toFixed(1) + ' 卡时">' +
        (v >= 0.05 ? v.toFixed(0) : '') + '</td>';
    }).join('');
    return '<tr class="on"><th class="dy">' + dayLabel(d) + '</th>' + tds + '</tr>';
  }).join('');
  var poolTxt = state.pools.map(function(p){ return [p, poolWin(jb, p)]; })
    .filter(function(x){ return x[1] > 0.05; })
    .sort(function(x, y){ return y[1] - x[1]; })
    .map(function(x){ return x[0] + '(' + x[1].toFixed(0) + ')'; }).join(' / ') || '-';
  el.className = 'card detail show';
  el.innerHTML = '<div class="dhead"><span class="dn">' + esc(jb.j) + '</span>' +
    '<span class="dr">仓库 ' + esc(jb.repo) + ' · 选中池窗口卡时 ' + fmt(valOf(jb)) + ' · 窗口 Pod ' + podWin(jb) +
    ' 次 · 累计 Pod ' + jb.pods + ' 次 · 全池 ' + DATA.days.length + ' 天合计 ' + fmt(jb.total) + '</span>' +
    '<button id="dclose" style="margin-left:auto;height:28px;padding:0 12px;border:1px solid var(--line);background:#fff;border-radius:7px;cursor:pointer;font-size:12px">关闭</button></div>' +
    '<div class="chart-cap" style="padding-bottom:6px">池分布：' + esc(poolTxt) + '</div>' +
    '<table class="hm"><thead>' + head + '</thead><tbody>' + body + '</tbody></table>' +
    '<div class="chart-cap" style="padding-top:8px">行 = 日期，列 = 小时，格内为卡时（仅选中池）；颜色越深占比越高。</div>';
  document.getElementById('dclose').addEventListener('click', function(){ state.job = null; renderAll(); });
}

// 排队 / 被拒：按小时分布 + 机器榜（机器维度是日期范围全天合计，不随小时筛选变化）
function renderQueue(rs){
  var q = 0, r = 0, sec = 0;
  DATA.order.forEach(function(p){
    if (!inPool(p)) return;
    q += sparseSum(DATA.queue[p]);
    r += sparseSum(DATA.rejected[p]);
    sec += sparseSum(DATA.qsec[p]);
  });
  var ds = dayIdxs(), mm = {};
  DATA.mach.forEach(function(x){
    if (ds.indexOf(x[0]) < 0 || !inPool(x[1])) return;
    var k = x[1] + '|' + x[2], o = mm[k];
    if (!o) { o = mm[k] = {p: x[1], ip: x[2], q: 0, r: 0}; }
    o.q += x[3] || 0; o.r += x[4] || 0;
  });
  var mrows = Object.keys(mm).map(function(k){ return mm[k]; })
    .filter(function(o){ return o.q + o.r > 0; })
    .sort(function(a, b){ return ((b.q + b.r) - (a.q + a.r)) || (b.q - a.q); });
  var mtot = 0;
  mrows.forEach(function(o){ mtot += o.q + o.r; });

  var pods = 0;
  rs.forEach(function(x){ pods += x.pw; });
  var ratio = (q + pods) ? q / (q + pods) * 100 : 0;
  document.getElementById('kpis3').innerHTML =
    '<div class="kpi hl"><b>' + q + '</b><span>排队任务数</span></div>' +
    '<div class="kpi hl"><b>' + r + '</b><span>被拒任务数</span></div>' +
    '<div class="kpi"><b>' + fmtDur(q ? sec / q : 0) + '</b><span>平均排队时长</span></div>' +
    '<div class="kpi"><b>' + mrows.length + '</b><span>涉及主机</span></div>' +
    '<div class="kpi"><b>' + ratio.toFixed(1) + '%</b><span>排队占启动</span></div>';

  // 按小时分布：只跟随日期窗口，不随小时筛选缩小，选中小时高亮
  var hq = DATA.hours.map(function(){ return 0; }), hr = DATA.hours.map(function(){ return 0; });
  DATA.order.forEach(function(p){
    if (!inPool(p)) return;
    [['queue', hq], ['rejected', hr]].forEach(function(pair){
      var src = DATA[pair[0]][p];
      if (!src) return;
      for (var t = 0; t < src.length; t += 2) {
        if (ds.indexOf(Math.floor(src[t] / DATA.nh)) < 0) continue;
        pair[1][src[t] % DATA.nh] += src[t + 1];
      }
    });
  });
  var hmax = Math.max.apply(null, hq.concat(hr).concat([1]));
  document.getElementById('qcap').textContent =
    '按小时分布（蓝 = 排队数，红 = 被拒数）· ' + rangeTxt() + ' · 合计排队 ' + q + ' 次 / 被拒 ' + r + ' 次';
  document.getElementById('qchart').innerHTML = DATA.hours.map(function(h, j){
    var sel = (state.hour !== 'all' && +state.hour === j) ? ' sel' : '';
    return '<div class="crow' + sel + '">' +
      '<span class="cl" style="width:96px">' + hourLabel(j) + '</span>' +
      '<span class="track" title="排队 ' + hq[j] + ' 次"><i style="width:' + (hq[j] / hmax * 100).toFixed(1) + '%"></i></span>' +
      '<span class="track" title="被拒 ' + hr[j] + ' 次"><i style="width:' + (hr[j] / hmax * 100).toFixed(1) + '%;background:#dc2626"></i></span>' +
      '<span class="cv">' + hq[j] + ' / ' + hr[j] + '</span></div>';
  }).join('');

  var top = mrows.slice(0, 80);
  document.getElementById('qtb').innerHTML = top.map(function(o, i){
    var share = mtot ? (o.q + o.r) / mtot * 100 : 0;
    return '<tr><td class="rk' + (i < 3 ? ' top' : '') + '">' + (i + 1) + '</td>' +
      '<td class="jname"><span class="nm" title="' + esc(o.ip) + '">' + esc(o.ip) + '</span></td>' +
      '<td class="pool">' + esc(o.p) + '</td>' +
      '<td class="n">' + o.q + '</td><td class="n">' + o.r + '</td>' +
      '<td class="util"><span class="bar"><i style="width:' + Math.min(share, 100).toFixed(1) + '%"></i></span><span>' +
      share.toFixed(1) + '%</span></td></tr>';
  }).join('') ||
    '<tr><td colspan="6" class="empty">所选窗口内暂无排队 / 被拒记录（历史日期需重新采集后才有该数据）</td></tr>';
}

function renderMsBtn(){
  var b = document.getElementById('msbtn');
  var n = state.pools.length, total = DATA.order.length;
  b.className = n === total ? '' : 'on';
  b.innerHTML = (n === total ? '全部资源池' : (n === 0 ? '未选资源池' : '已选 ' + n + ' 个池')) +
    (n === total ? '' : ' <span class="cnt">' + n + '</span>') + ' ▾';
}
function syncBoxes(){
  document.querySelectorAll('#msmenu input[type=checkbox]').forEach(function(cb){
    cb.checked = state.pools.indexOf(cb.value) >= 0;
  });
}

function renderAll(){
  CACHE = {};
  buildAgg();
  var rs = rows();
  var attrMap = poolAttr();
  var attrTotal = 0;
  state.pools.forEach(function(p){ attrTotal += (attrMap[p] || 0); });
  renderMsBtn(); renderWin(); renderKpis(rs, attrMap); renderPoolTable(attrMap);
  renderChart(rs); renderTable(rs, attrTotal); renderDetail(); renderQueue(rs);
}

var menu = document.getElementById('msmenu');
document.getElementById('msbtn').addEventListener('click', function(e){
  e.stopPropagation(); menu.classList.toggle('show');
});
menu.addEventListener('click', function(e){
  e.stopPropagation();
  var act = e.target.dataset.act;
  if (act === 'all') { state.pools = DATA.order.slice(); }
  else if (act === 'none') { state.pools = []; }
  else {
    var lab = e.target.closest('label'); if (!lab) return;
    var p = lab.dataset.p, idx = state.pools.indexOf(p);
    if (idx >= 0) state.pools.splice(idx, 1); else state.pools.push(p);
  }
  syncBoxes();
  renderAll();
});
document.addEventListener('click', function(){ menu.classList.remove('show'); });

var drmsgT = null;
function idxOf(ymd){ for (var i = 0; i < DATA.days.length; i++) if (DATA.days[i] === ymd) return i; return -1; }
function selTxt(){
  if (state.d1 === null) return state.d0 === null ? '点击选择起始日' : '已选 ' + DATA.days[state.d0] + '，再点一个日期作为结束（最多 14 天）';
  return '已选 ' + DATA.days[state.d0].slice(5) + ' ~ ' + DATA.days[state.d1].slice(5) + '（' + (state.d1 - state.d0 + 1) + ' 天）';
}
function drMsg(t, err){
  var el = document.getElementById('drmsg');
  el.textContent = t;
  el.className = err ? 'err' : '';
  if (err) { clearTimeout(drmsgT); drmsgT = setTimeout(function(){ drMsg(selTxt()); }, 2400); }
}
function renderCal(){
  var last = DATA.days[DATA.days.length - 1];
  document.getElementById('drlabel').textContent = DATA.days[0].slice(5) + ' ~ ' + last.slice(5);
  var mons = [];
  DATA.days.forEach(function(d){
    var k = d.slice(0, 7);
    if (!mons.length || mons[mons.length - 1].k !== k) mons.push({k: k, y: +d.slice(0,4), m: +d.slice(5,7)});
  });
  var html = '';
  mons.forEach(function(mm){
    var y = mm.y, m = mm.m;
    var lead = (new Date(y + '-' + pad(m) + '-01T00:00:00').getDay() + 6) % 7;
    var dim = new Date(y, m, 0).getDate();
    var g = '<div class="dgw"><i>一</i><i>二</i><i>三</i><i>四</i><i>五</i><i>六</i><i>日</i></div><div class="dgg">';
    for (var i = 0; i < lead; i++) g += '<button class="off" tabindex="-1"></button>';
    for (var d = 1; d <= dim; d++) {
      var ymd = y + '-' + pad(m) + '-' + pad(d);
      var inr = ymd >= DATA.days[0] && ymd <= last && idxOf(ymd) >= 0;
      var idx = inr ? idxOf(ymd) : -1;
      var cls = 'd';
      if (!inr) cls = 'off';
      else if (inSel(idx)) cls = 'in';
      if (inr && idx === state.d0) cls += ' a';
      if (state.d1 !== null && inr && idx === state.d1) cls += ' b';
      if (inr && ymd === DATA.today) cls += ' today';
      g += '<button class="' + cls + '" data-i="' + idx + '" title="' + ymd + ' ' + WD[new Date(ymd + 'T00:00:00').getDay()] + '"><span>' + d + '</span><span class="dw">' + WD[new Date(ymd + 'T00:00:00').getDay()].slice(1) + '</span></button>';
    }
    html += '<div class="dcol"><div class="dgm">' + y + ' 年 ' + m + ' 月</div>' + g + '</div>';
  });
  document.getElementById('dgg').innerHTML = html;
}
function updateDrBtn(){
  document.getElementById('drbtxt').textContent = state.d1 === null ?
    DATA.days[state.d0].slice(5) + '（单日）' : DATA.days[state.d0].slice(5) + ' ~ ' + DATA.days[state.d1].slice(5);
}
document.getElementById('drbtn').addEventListener('click', function(){
  var cal = document.getElementById('drcal');
  cal.classList.toggle('show');
  if (cal.classList.contains('show')) {
    renderCal();
    drMsg(selTxt());
  }
});
document.getElementById('drclose').addEventListener('click', function(){ document.getElementById('drcal').classList.remove('show'); });
document.getElementById('dgg').addEventListener('click', function(e){
  var b = e.target.closest('button');
  if (!b || b.classList.contains('off') || b.dataset.i === undefined) return;
  var i = +b.dataset.i;
  if (state.d1 !== null) { state.d0 = i; state.d1 = null; }
  else if (state.d0 === null) { state.d0 = i; }
  else {
    var a = Math.min(state.d0, i), bb = Math.max(state.d0, i);
    if (bb - a + 1 > 14) { state.d0 = a; state.d1 = null; renderCal(); drMsg('最多选择连续 14 天', true); return; }
    state.d0 = a; state.d1 = bb;
  }
  renderCal();
  drMsg(selTxt());
  updateDrBtn();
  renderAll();
});
document.addEventListener('click', function(e){
  var cal = document.getElementById('drcal');
  if (cal.classList.contains('show') && !document.getElementById('dr').contains(e.target)) cal.classList.remove('show');
});
document.getElementById('fhour').addEventListener('change', function(e){ state.hour = e.target.value; renderAll(); });
document.getElementById('fq').addEventListener('input', function(e){ state.q = e.target.value.trim(); renderAll(); });
document.getElementById('fclear').addEventListener('click', function(){ state.job = null; renderAll(); });
document.getElementById('freset').addEventListener('click', function(){
  state = {d0: Math.max(0, DATA.days.length - 14), d1: DATA.days.length - 1, hour:'all', pools:DATA.order.slice(), q:'', job:null};
  document.getElementById('fhour').value = 'all';
  document.getElementById('fq').value = '';
  updateDrBtn();
  drMsg(selTxt());
  syncBoxes();
  renderAll();
});
function pick(name){
  state.job = (state.job === name) ? null : name;
  renderAll();
  if (state.job) document.getElementById('detail').scrollIntoView({behavior:'smooth', block:'nearest'});
}
document.getElementById('chart').addEventListener('click', function(e){
  var r = e.target.closest('.crow'); if (!r) return; pick(decodeURIComponent(r.dataset.j));
});
document.getElementById('jb').addEventListener('click', function(e){
  var tr = e.target.closest('tr[data-j]'); if (!tr) return; pick(decodeURIComponent(tr.dataset.j));
});
document.addEventListener('click', function(e){
  var th = e.target.closest('th.s'); if (!th) return;
  var k = th.dataset.k;
  if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = (k === 'j') ? 1 : -1; }
  renderAll();
});

syncBoxes();
updateDrBtn();
renderAll();
</script>
</body></html>
"""

_ref = pools[order[0]]["av"]
partial = [i for i, d in enumerate(DJ["days"]) if d == TODAY]
gaps = [i for i, d in enumerate(DJ["days"])
        if d != TODAY and any(x == 0 for x in _ref[i * NH:(i + 1) * NH])]


hourop = "".join('<option value="%d">%02d:00–%02d:00</option>' % (j, h, h + 1) for j, h in enumerate(DJ["hours"]))
poolchk = "".join('<label data-p="%s"><input type="checkbox" value="%s">%s</label>' % (p, p, p) for p in order)

notes = ["%s 为进行中，只计到 %s（约 %.1f h）" % (DJ["days"][i], nowtxt, day_eff[i]) for i in partial]
notes += ["%s 采样不全（约 %.1f h）" % (DJ["days"][i], day_eff[i]) for i in gaps]
if notes:
    pnote = "本次窗口内 " + "；".join(notes) + "，故该天利用率按实际已发生的采样时长折算。"
else:
    pnote = ""

rng = DJ["days"][0] + " ~ " + DJ["days"][-1]
doc = (doc.replace("__NOW__", nowtxt)
          .replace("__RANGE__", rng)
          .replace("__ND__", str(ND))
          .replace("__NB__", str(NB))
          .replace("__PARTIALNOTE__", pnote)
          .replace("__HOUROPTS__", hourop)
          .replace("__POOLCHK__", poolchk)
          .replace("__SHOWN__", str(len(jobs)))
          .replace("__MAXJ__", str(MAXJ))
          .replace("__PAYLOAD__", payload))
out_path = config.OUT_DIR / config.HTML_JOB
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(doc, encoding="utf-8")
print("生成 -> %s  (%.1f KB, job=%d, 天=%d, 桶=%d)" % (
    out_path, len(doc.encode("utf-8")) / 1024, len(jobs), ND, NB))
