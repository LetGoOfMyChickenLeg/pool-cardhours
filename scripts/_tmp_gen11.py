import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config
import store

DATA = json.load(open(str(config.BASE_DIR / "_week13d.json"), encoding="utf-8"))

ND = len(DATA["days"])
NH = len(DATA["hours"])
NB = ND * NH

META = {
    "gy-001": ("Ascend910B / 310P 混插", "贵阳", "CI UT 池"),
    "gy003": ("Ascend310P-8", "贵阳", "310P 推理 CI 池"),
    "gy-004": ("Ascend910A3-25", "贵阳", "算子/内核 CI 池"),
    "gy-005": ("Ascend910A3-25", "贵阳", "大模型验证池"),
    "gy006": ("Ascend910B-20", "贵阳", "单机测试池"),
    "wlcb-001": ("Ascend910B-20", "乌兰察布", "CI UT 池"),
    "hk-001": ("Ascend910B-20", "香港", "CI UT 池"),
    "sz-lab": ("910B / 910A3 / npu 混合", "深圳", "混合测试池"),
    "sh-001": ("npu-32", "上海", "e2e 验证池"),
    "sh-002": ("npu-28", "上海", "算子 CI 池"),
    "cn12-001": ("Ascend910A3-20", "CN12 区", "CI/验证混合池"),
    "verl-hb3": ("Ascend910A3-20", "HB3 区", "RL 训练 + CI"),
    "aiframework-hb3": ("Ascend910A3-20", "HB3 区", "框架 CI + RL"),
}
ORDER = ["gy-001", "gy003", "gy-004", "gy-005", "gy006", "wlcb-001", "hk-001",
         "sz-lab", "sh-001", "sh-002", "cn12-001", "verl-hb3", "aiframework-hb3"]

miss = []
for p in ORDER:
    n = sum(1 for f in DATA["pools"][p]["frames"] if 0 < f < 12)
    if n:
        miss.append("%s %d 个" % (p, n))
miss_txt = "、".join(miss) if miss else "无"

NOW = datetime.now()
nowtxt = NOW.strftime("%Y-%m-%d %H:%M")
TODAY = NOW.strftime("%Y-%m-%d")

# 每天有效采样小时（以 gy-001 的帧数为准，各池基本一致）
day_eff = [round(sum(min(1.0, DATA["pools"]["gy-001"]["frames"][d * NH + j] / 12.0)
                     for j in range(NH)), 2) for d in range(ND)]

data = {"days": DATA["days"], "hours": DATA["hours"], "nh": NH, "nb": NB, "order": ORDER,
        "today": TODAY, "hw": store.HW_NAMES,
        "pools": {p: {"meta": META[p], "frames": DATA["pools"][p]["frames"],
                      "machines": DATA["pools"][p]["machines"]} for p in ORDER}}

payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))

doc = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>资源池机器卡时 · 按天 / 按小时（全部 9:00–22:00）</title>
<style>
:root{--bg:#eef2f8;--card:#fff;--line:#e2e8f0;--line2:#edf1f7;--ink:#0f172a;--ink2:#475569;--ink3:#94a3b8;--brand:#2563eb;--brand-soft:#e0ebff;--shadow:0 1px 2px rgba(15,23,42,.05),0 10px 26px -20px rgba(15,23,42,.3)}
*{box-sizing:border-box}
body{margin:0;background:linear-gradient(165deg,#f9fbfe 0%,#e9eff9 48%,#f2f6fb 100%) fixed;color:var(--ink);font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:1320px;margin:0 auto;padding:26px 20px 60px}
h1{font-size:25px;font-weight:700;letter-spacing:.2px;margin:0 0 8px;padding-left:14px;position:relative;color:#0f172a}
h1::before{content:"";position:absolute;left:0;top:3px;bottom:3px;width:5px;border-radius:3px;background:linear-gradient(180deg,#2563eb,#0ea5e9)}
.sub{color:var(--ink3);font-size:12.5px;margin:0}
.filters{position:sticky;top:0;z-index:20;background:rgba(238,242,248,.9);backdrop-filter:blur(8px);
  padding:12px 0 10px;margin:14px 0 4px;border-bottom:1px solid var(--line);display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.filters select,.filters input[type=search]{height:34px;padding:0 10px;border:1px solid var(--line);border-radius:8px;background:#fff;font-size:13px;color:var(--ink);outline:none}
.filters input[type=search]{width:190px}
.filters select:focus,.filters input:focus{border-color:var(--brand);box-shadow:0 0 0 3px var(--brand-soft)}
.chk{display:inline-flex;align-items:center;gap:6px;height:34px;padding:0 12px;background:#fff;border:1px solid var(--line);border-radius:8px;font-size:13px;color:var(--ink2);cursor:pointer;user-select:none}
.chk input{accent-color:var(--brand)}
.filters button{height:34px;padding:0 14px;border:1px solid var(--line);background:#fff;border-radius:8px;color:var(--ink2);cursor:pointer;font-size:13px}
.filters button:hover{border-color:#cfd4dc;color:var(--ink)}
.hwchips{display:inline-flex;gap:4px}
.hwchips button{height:34px;padding:0 12px;border:1px solid var(--line);background:#fff;border-radius:8px;color:var(--ink2);cursor:pointer;font-size:13px}
.hwchips button.on{background:var(--brand);border-color:var(--brand);color:#fff;font-weight:600}
.legend{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 10px;font-size:11.5px;color:var(--ink3)}
.legend i,.ipc{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:4px;vertical-align:middle}
.grow{flex:1}
.kpis{display:flex;gap:12px;flex-wrap:wrap;margin:12px 0 16px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:11px 16px;min-width:118px;box-shadow:var(--shadow)}
.kpi b{display:block;font-size:19px;line-height:1.25}
.kpi span{color:var(--ink3);font-size:12px}
.scope{color:var(--ink3);font-size:12.5px;margin:0 0 12px}
h2{font-size:15px;margin:24px 0 10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;box-shadow:var(--shadow)}
table{width:100%;border-collapse:collapse;font-size:13px}
th{background:#f8fafc;border-bottom:1px solid var(--line);padding:9px 12px;text-align:left;font-weight:600;font-size:12px;color:var(--ink2);white-space:nowrap}
th.s{cursor:pointer;user-select:none}th.s:hover{color:var(--brand)}
th .arw{color:#c3c9d2;font-size:9px;margin-left:3px}
td{padding:7px 12px;border-bottom:1px solid var(--line2);vertical-align:middle}
tbody tr:last-child td{border-bottom:none}
tbody tr:hover{background:#fafbfc}
td.ip{font-family:ui-monospace,Consolas,monospace;font-size:12.5px}
td.cards,td.n,td.d,td.tot,td.cap,td.avg{font-variant-numeric:tabular-nums}
td.tot{font-weight:600}
td.cap,td.avg{color:var(--ink2)}
td.d{text-align:right;line-height:1.32;padding-top:5px;padding-bottom:5px}
td.d b{font-weight:600;font-size:12.5px}
td.d .ch{color:#a2a9b4;font-size:10.5px}
th.d{text-align:right}
.wd{color:#a2a9b4;font-weight:400;font-size:10.5px}
td.d.on{background:#eef6ff}
td.d.on b{color:#0b4fb3}
th.d.on{background:#eef6ff;color:#0b4fb3}
.u-hi{color:#b91c1c}.u-mid{color:#1d4ed8}.u-lo{color:#0e7490}.u-idle{color:#9aa2ae}
td.pool{font-weight:600;white-space:nowrap}
.util{white-space:nowrap}
.bar{display:inline-block;width:66px;height:6px;background:#eef0f3;border-radius:4px;overflow:hidden;vertical-align:middle}
.bar i{display:block;height:100%;border-radius:4px}
.util span{margin-left:8px;font-size:12px;color:var(--ink2);font-variant-numeric:tabular-nums}
.spark,.hstrip{display:inline-flex;gap:2px;align-items:flex-end;height:20px}
.spark i{display:block;width:6px;background:#c7dcff;border-radius:1px}
.spark i.on{background:var(--brand)}
.hstrip i{display:block;width:4px;border-radius:1px}
.hstrip i.on{outline:2px solid #1f6feb;outline-offset:1px}
section.pool{background:var(--card);border:1px solid var(--line);border-radius:12px;margin-bottom:16px;overflow:hidden}
.phead{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;padding:13px 16px 9px;border-bottom:1px solid var(--line2)}
.ptitle{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.ptitle h3{margin:0;font-size:15px}
.tag{font-size:11.5px;padding:1px 7px;border-radius:5px;background:#f3f4f6;color:#374151;border:1px solid #e5e7eb}
.tag-p{background:#eef2ff;color:#4338ca;border-color:#e0e7ff}
.pkpi{display:flex;gap:16px;flex-wrap:wrap}
.pkpi div{text-align:right}
.pkpi b{display:block;font-size:15px;font-variant-numeric:tabular-nums}
.pkpi span{font-size:11px;color:var(--ink3)}
.tw{overflow:auto}
.notes{margin-top:18px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 18px;color:var(--ink2);font-size:12.5px}
.notes ol{margin:8px 0 0;padding-left:20px}.notes li{margin:4px 0}
.empty{padding:28px;text-align:center;color:var(--ink3);font-size:13px}
.hchart{padding:10px 16px 14px}
.hrow{display:flex;align-items:center;gap:10px;padding:3px 0;cursor:pointer;border-radius:6px}
.hrow:hover{background:#f7f9fc}
.hrow.on{background:#eef6ff}
.hrow .hl{width:104px;flex:none;font-size:12px;color:var(--ink2);font-variant-numeric:tabular-nums}
.hrow.on .hl{color:#0b4fb3;font-weight:600}
.hrow .track{flex:1;height:14px;background:#f1f3f6;border-radius:4px;overflow:hidden}
.hrow .track i{display:block;height:100%;border-radius:4px}
.hrow .hv{width:56px;flex:none;text-align:right;font-size:12px;font-variant-numeric:tabular-nums;color:var(--ink2)}
.chart-cap{font-size:12px;color:var(--ink3);padding:0 0 8px}
body.embed .wrap{padding-top:14px}body.embed h1,body.embed .sub{display:none}
</style></head><body><div class="wrap">
<script>if(location.search.indexOf('embed')>=0)document.body.classList.add('embed');</script>
<h1>资源池机器卡时 · 按天 / 按小时（全部 9:00–22:00）</h1>
<p class="sub">__RANGE__，每日 09:00–22:00 共 13 个小时槽 · 数据源 <span style="font-family:ui-monospace,Consolas,monospace">/api/v1/clusters/capacity</span> 5 分钟快照 · 生成于 __NOW__</p>

<div class="filters">
  <select id="fdate"><option value="all">全部</option>__DATEOPTS__</select>
  <select id="fhour"><option value="all">全部时段 09–22 点</option>__HOUROPTS__</select>
  <select id="fpool"><option value="">全部资源池</option>__POOLOPTS__</select>
  <span class="hwchips" id="fhw"></span>
  <input id="fq" type="search" placeholder="搜索 IP / 池名">
  <label class="chk"><input id="flow" type="checkbox">只看 &lt;20% 的机器</label>
  <button id="freset">重置</button>
  <span class="grow"></span>
</div>
<div class="legend" id="legend"></div>

<div class="kpis" id="kpis"></div>
<p class="scope" id="scope"></p>

<h2>时段分布（点击某一小时即可筛到该时段）</h2>
<div class="card"><div class="chart-cap" id="hcap"></div><div class="hchart" id="hchart"></div></div>

<h2>资源池汇总</h2>
<div class="card"><table id="poolt">
<thead><tr><th>资源池</th><th>机器</th><th>卡数</th><th>卡时</th><th>可用卡时</th><th>利用率</th><th>平均占用卡</th><th>逐日趋势</th></tr></thead>
<tbody id="poolb"></tbody></table></div>

<h2>分资源池明细</h2>
<div id="sections"></div>

<div class="notes">
<b>口径说明</b>
<ol>
<li>卡时 = Σ(每 5 分钟快照的已用卡数) ÷ 12；一个完整「小时槽」= 12 个快照帧 × 5 分钟 = 1 h。</li>
<li>可用卡时 = 卡数 × 有效采样时长；时长按 <b>min(1, 帧数 ÷ 12)</b> 逐小时折算，缺帧的小时和尚未走完的小时不会拉低利用率。全部时段名义 __NB__ h，实际有效时长见下方汇总。</li>
<li>明细表每日单元格：上行是该日（当前时段口径）的利用率，下行灰色小字是该日卡时；分母同样按该日有效采样时长折算。</li>
<li>利用率 = 卡时 ÷ 可用卡时；机器默认按利用率降序，点表头可切换排序。</li>
<li>__PARTIALNOTE__缺帧小时槽（不足 12 帧）：__MISS__。</li>
<li>机器清单为窗口内快照出现过的全部机器，卡数取窗口内最大值；中途上线/下线的机器会保留，未在线时段计 0。</li>
<li>硬件归属按节点 <span style="font-family:ui-monospace,Consolas,monospace">service_type</span> 判定：910B→A2、910A3→A3、npu-32/28→A5、310P→310P；sz-lab 等混合池按每台机器逐台归类，切换硬件选项即按该硬件拆分统计。</li>
</ol>
</div>
</div>
<script>
var DATA = __PAYLOAD__;
var state = {date:'all', hour:'all', pool:'', q:'', low:false, hw:'all'};
var sortKey = 'util', sortDir = -1;
var WD = ['周日','周一','周二','周三','周四','周五','周六'];
var PC = {'gy-001':'#2563eb','gy003':'#7c3aed','gy-004':'#059669','gy-005':'#0d9488',
  'gy006':'#b45309','wlcb-001':'#ea580c','hk-001':'#e11d48','sz-lab':'#9333ea',
  'sh-001':'#0284c7','sh-002':'#4f46e5','cn12-001':'#16a34a','verl-hb3':'#ca8a04',
  'aiframework-hb3':'#db2777'};
function poolColor(p){ return PC[p] || '#64748b'; }
function hwName(w){ return DATA.hw[w] || '未标注'; }
function msOf(p){
  var arr = DATA.pools[p].machines;
  if (state.hw === 'all') return arr;
  var w = +state.hw;
  return arr.filter(function(m){ return m.w === w; });
}
function hwCounts(){
  var c = {};
  DATA.order.forEach(function(p){
    if (state.pool && state.pool !== p) return;
    DATA.pools[p].machines.forEach(function(m){ c[m.w] = (c[m.w] || 0) + 1; });
  });
  return c;
}
function renderHwChips(){
  var c = hwCounts();
  if (state.hw !== 'all' && !c[+state.hw]) state.hw = 'all';
  var html = '<button data-hw="all" class="' + (state.hw === 'all' ? 'on' : '') + '">全部</button>';
  DATA.hw.forEach(function(name, w){
    if (!c[w]) return;
    html += '<button data-hw="' + w + '" class="' + (state.hw === String(w) ? ' on' : '') + '">' +
      name + '<span style="opacity:.6;font-size:11px;margin-left:3px">' + c[w] + '</span></button>';
  });
  document.getElementById('fhw').innerHTML = html;
}
function renderLegend(){
  document.getElementById('legend').innerHTML = DATA.order.map(function(p){
    return '<span><i style="background:' + poolColor(p) + '"></i>' + p + '</span>';
  }).join('');
}

function pad(n){ return (n < 10 ? '0' : '') + n; }
function hourLabel(j){ var h = DATA.hours[j]; return pad(h) + ':00–' + pad(h + 1) + ':00'; }
function dayIdxs(){ return state.date === 'all' ? DATA.days.map(function(_, i){ return i; }) : [+state.date]; }
function hourIdxs(){ return state.hour === 'all' ? DATA.hours.map(function(_, j){ return j; }) : [+state.hour]; }
function winHours(){ return dayIdxs().length * hourIdxs().length; }
function effAt(p, d, j){ var f = DATA.pools[p].frames[d * DATA.nh + j]; return f >= 12 ? 1 : f / 12; }
function effH(p){
  var s = 0, ds = dayIdxs(), hs = hourIdxs();
  for (var a = 0; a < ds.length; a++) for (var b = 0; b < hs.length; b++) s += effAt(p, ds[a], hs[b]);
  return s;
}
function dayEff(p, d){
  var s = 0, hs = hourIdxs();
  for (var b = 0; b < hs.length; b++) s += effAt(p, d, hs[b]);
  return s;
}
function usedOf(m){
  var s = 0, ds = dayIdxs(), hs = hourIdxs();
  for (var a = 0; a < ds.length; a++) for (var b = 0; b < hs.length; b++) s += m.h[ds[a] * DATA.nh + hs[b]];
  return s;
}
function perDay(m){
  var hs = hourIdxs();
  return DATA.days.map(function(_, d){ var s = 0; for (var b = 0; b < hs.length; b++) s += m.h[d * DATA.nh + hs[b]]; return s; });
}
function perHour(m){
  var ds = dayIdxs();
  return DATA.hours.map(function(_, j){ var s = 0; for (var a = 0; a < ds.length; a++) s += m.h[ds[a] * DATA.nh + j]; return s; });
}
function colorOf(u){ return u >= 80 ? '#dc2626' : (u >= 50 ? '#1f6feb' : (u >= 20 ? '#0e7490' : '#c7ccd4')); }
function ucls(u){ return u >= 80 ? 'u-hi' : (u >= 50 ? 'u-mid' : (u >= 20 ? 'u-lo' : 'u-idle')); }
function fmt(v, d){ return v >= 100 ? v.toFixed(d === undefined ? 0 : d) : v.toFixed(1); }
function bar(u){
  return '<div class="bar"><i style="width:' + Math.min(u,100).toFixed(1) + '%;background:' + colorOf(u) + '"></i></div><span>' + u.toFixed(1) + '%</span>';
}
function scopeLabel(){
  var d = state.date === 'all' ? '全部 ' + DATA.days.length + ' 天' :
    DATA.days[+state.date] + ' ' + WD[new Date(DATA.days[+state.date] + 'T00:00:00').getDay()] +
    (DATA.days[+state.date] === DATA.today ? '（进行中）' : '');
  var h = state.hour === 'all' ? '每日 09:00–22:00' : hourLabel(+state.hour);
  return d + ' · ' + h + '（窗口 ' + winHours() + ' h）';
}
function poolRows(){
  var rows = [];
  DATA.order.forEach(function(p){
    if (state.pool && state.pool !== p) return;
    var pool = DATA.pools[p], cards = 0, used = 0, n = 0, dayUsed = [], maxDay = 0;
    var e = effH(p);
    var ms = msOf(p);
    if (!ms.length) return;
    ms.forEach(function(m){
      cards += m.cards; n++; used += usedOf(m);
      var pd = perDay(m);
      if (!dayUsed.length) dayUsed = pd; else dayUsed = dayUsed.map(function(v, i){ return v + pd[i]; });
    });
    dayUsed.forEach(function(v){ if (v > maxDay) maxDay = v; });
    rows.push({pool:p, n:n, cards:cards, used:used, cap:cards*e, eff:e,
      util: cards*e ? used/(cards*e)*100 : 0, avg: e ? used/e : 0, dayUsed:dayUsed});
  });
  return rows.sort(function(a,b){ return b.util - a.util; });
}

function renderKpis(){
  var rows = poolRows(), cards = 0, used = 0, cap = 0, n = 0;
  rows.forEach(function(r){ cards += r.cards; used += r.used; cap += r.cap; n += r.n; });
  var util = cap ? used/cap*100 : 0;
  var effHAll = cards ? cap/cards : 0;
  document.getElementById('kpis').innerHTML =
    '<div class="kpi"><b>' + rows.length + '</b><span>资源池</span></div>' +
    '<div class="kpi"><b>' + n + '</b><span>机器</span></div>' +
    '<div class="kpi"><b>' + cards + '</b><span>卡数</span></div>' +
    '<div class="kpi"><b>' + fmt(used) + '</b><span>卡时</span></div>' +
    '<div class="kpi"><b>' + Math.round(cap) + '</b><span>可用卡时</span></div>' +
    '<div class="kpi"><b style="color:' + colorOf(util) + '">' + util.toFixed(1) + '%</b><span>利用率</span></div>' +
    '<div class="kpi"><b>' + (used && effHAll ? (used/effHAll).toFixed(0) : '-') + '</b><span>平均占用卡</span></div>';
  var effTail = Math.abs(effHAll - winHours()) > 0.05 ? ' · 有效采样 ' + effHAll.toFixed(1) + ' h' : '';
  document.getElementById('scope').textContent = '当前口径：' + scopeLabel() + effTail +
    (state.hw !== 'all' ? ' · 硬件 ' + hwName(+state.hw) : '') +
    (state.pool ? ' · 仅 ' + state.pool : '') + (state.q ? ' · 搜索「' + state.q + '」' : '');
}

function renderHourChart(){
  var ds = dayIdxs();
  var cards = 0, sums = new Array(DATA.nh).fill(0), dens = new Array(DATA.nh).fill(0);
  DATA.order.forEach(function(p){
    if (state.pool && state.pool !== p) return;
    var ms = msOf(p);
    if (!ms.length) return;
    var pc = 0;
    ms.forEach(function(m){
      pc += m.cards; cards += m.cards;
      for (var j = 0; j < DATA.nh; j++) for (var a = 0; a < ds.length; a++) sums[j] += m.h[ds[a] * DATA.nh + j];
    });
    for (var j2 = 0; j2 < DATA.nh; j2++) for (var a2 = 0; a2 < ds.length; a2++) dens[j2] += pc * effAt(p, ds[a2], j2);
  });
  document.getElementById('hcap').textContent =
    (state.hw !== 'all' ? hwName(+state.hw) + ' · ' : '') +
    (state.pool ? state.pool + ' · ' : '全部资源池 · ') + (state.date === 'all' ? DATA.days.length + ' 天合计' : DATA.days[+state.date]) +
    '，各小时利用率（分母 = 卡数 × 该小时有效天数）';
  var us = sums.map(function(v, j){ return dens[j] ? v/dens[j]*100 : 0; });
  var html = '';
  for (var j = 0; j < DATA.nh; j++) {
    var on = (state.hour !== 'all' && +state.hour === j) ? ' on' : '';
    html += '<div class="hrow' + on + '" data-h="' + j + '"><span class="hl">' + hourLabel(j) + '</span>' +
      '<span class="track"><i style="width:' + Math.min(us[j],100).toFixed(1) + '%;background:' + colorOf(us[j]) + '"></i></span>' +
      '<span class="hv">' + us[j].toFixed(1) + '%</span></div>';
  }
  document.getElementById('hchart').innerHTML = html;
}

function renderPoolTable(){
  var rows = poolRows(), maxDay = 0;
  rows.forEach(function(r){ r.dayUsed.forEach(function(v){ if (v > maxDay) maxDay = v; }); });
  var html = '';
  rows.forEach(function(r){
    var spark = '<span class="spark">' + r.dayUsed.map(function(v, i){
      var h = maxDay ? Math.max(2, Math.round(v/maxDay*20)) : 2;
      var on = (state.date !== 'all' && +state.date === i) ? ' class="on"' : '';
      return '<i style="height:' + h + 'px"' + on + ' title="' + DATA.days[i] + ' · ' + (state.hour==='all'?'全天':hourLabel(+state.hour)) + ': ' + v.toFixed(1) + ' 卡时"></i>';
    }).join('') + '</span>';
    html += '<tr><td class="pool" style="color:' + poolColor(r.pool) + '">' + r.pool + '</td><td class="n">' + r.n + '</td><td class="cards">' + r.cards + '</td>' +
      '<td class="tot">' + fmt(r.used) + '</td><td class="cap">' + Math.round(r.cap) + '</td>' +
      '<td class="util">' + bar(r.util) + '</td><td class="avg">' + r.avg.toFixed(1) + '</td><td>' + spark + '</td></tr>';
  });
  document.getElementById('poolb').innerHTML = html || '<tr><td colspan="8" class="empty">无匹配资源池</td></tr>';
}

function renderSections(){
  var out = '';
  var dhead = DATA.days.map(function(d, i){
    var wd = WD[new Date(d + 'T00:00:00').getDay()];
    var on = (state.date !== 'all' && +state.date === i) ? ' on' : '';
    return '<th class="d' + on + '">' + d.slice(5) + '<br><span class="wd">' + wd + '</span></th>';
  }).join('');

  DATA.order.forEach(function(p){
    if (state.pool && state.pool !== p) return;
    var pool = DATA.pools[p], meta = pool.meta, ms = [];
    var e = effH(p);
    var poolMs = msOf(p);
    if (!poolMs.length) return;
    poolMs.forEach(function(m){
      var u = usedOf(m);
      var util = (m.cards && e) ? u/(m.cards*e)*100 : 0;
      var txt = (m.ip + ' ' + p + ' ' + meta.join(' ')).toLowerCase();
      if (state.q && txt.indexOf(state.q.toLowerCase()) < 0) return;
      if (state.low && util >= 20) return;
      ms.push({ip:m.ip, cards:m.cards, h:m.h, used:u, util:util, avg: e ? u/e : 0,
        pd:perDay(m), ph:perHour(m)});
    });
    ms.sort(function(a, b){
      if (sortKey === 'cards') return sortDir*(a.cards - b.cards);
      if (sortKey === 'used') return sortDir*(a.used - b.used);
      if (sortKey === 'ip') return sortDir*(a.ip < b.ip ? -1 : 1);
      return sortDir*(a.util - b.util);
    });

    var cards = 0, used = 0;
    ms.forEach(function(m){ cards += m.cards; used += m.used; });
    var putil = (cards && e) ? used/(cards*e)*100 : 0;
    var dsN = dayIdxs().length;
    var body = ms.map(function(m){
      var cells = m.pd.map(function(v, i){
        var on = (state.date !== 'all' && +state.date === i) ? ' on' : '';
        var de = dayEff(p, i);
        var u = (m.cards && de) ? v/(m.cards*de)*100 : 0;
        return '<td class="d' + on + '"><b class="' + ucls(u) + '">' + u.toFixed(1) + '%</b><br><span class="ch">' + fmt(v) + '</span></td>';
      }).join('');
      var strip = '<span class="hstrip">' + m.ph.map(function(v, j){
        var dh = 0, ds = dayIdxs();
        for (var a = 0; a < ds.length; a++) dh += effAt(p, ds[a], j);
        var pct = (m.cards && dh) ? v/(m.cards*dh)*100 : 0;
        var on = (state.hour !== 'all' && +state.hour === j) ? ' class="on"' : '';
        return '<i style="height:' + Math.max(2, Math.round(pct/100*20)) + 'px;background:' + colorOf(pct) + '"' + on +
          ' title="' + hourLabel(j) + ' · ' + pct.toFixed(1) + '% · ' + v.toFixed(1) + ' 卡时"></i>';
      }).join('') + '</span>';
      return '<tr><td class="ip"><i class="ipc" style="background:' + poolColor(p) + '"></i>' + m.ip + '</td><td class="cards">' + m.cards + '</td>' + cells +
        '<td class="tot">' + fmt(m.used) + '</td><td class="cap">' + Math.round(m.cards*e) + '</td>' +
        '<td class="util">' + bar(m.util) + '</td><td class="avg">' + m.avg.toFixed(1) + '</td><td>' + strip + '</td></tr>';
    }).join('');

    var comp = {};
    pool.machines.forEach(function(m){ comp[m.w] = (comp[m.w] || 0) + 1; });
    var hwtags = Object.keys(comp).sort(function(a, b){ return a - b; }).map(function(k){
      return '<span class="tag">' + hwName(+k) + '×' + comp[k] + '</span>';
    }).join('');
    out += '<section class="pool"><div class="phead"><div class="ptitle"><h3 style="color:' + poolColor(p) + '">' + p + '</h3>' +
      '<span class="tag">' + meta[0] + '</span><span class="tag">' + meta[1] + '</span><span class="tag tag-p">' + meta[2] + '</span>' + hwtags + '</div>' +
      '<div class="pkpi"><div><b>' + ms.length + '</b><span>机器</span></div><div><b>' + cards + '</b><span>卡数</span></div>' +
      '<div><b>' + fmt(used) + '</b><span>卡时</span></div><div><b>' + Math.round(cards*e) + '</b><span>可用卡时</span></div>' +
      '<div><b style="color:' + colorOf(putil) + '">' + putil.toFixed(1) + '%</b><span>利用率</span></div></div></div>' +
      '<div class="tw"><table><thead><tr><th class="s" data-k="ip">机器 IP<span class="arw">▲▼</span></th>' +
      '<th class="s cards" data-k="cards">卡数<span class="arw">▲▼</span></th>' + dhead +
      '<th class="s tot" data-k="used">卡时<span class="arw">▲▼</span></th><th class="cap">可用卡时</th>' +
      '<th class="s" data-k="util">利用率<span class="arw">▲▼</span></th><th class="avg">平均占用卡</th><th>时段趋势</th></tr></thead>' +
      '<tbody>' + (body || '<tr><td colspan="' + (DATA.days.length + 8) + '" class="empty">无匹配机器</td></tr>') + '</tbody></table></div></section>';
  });
  document.getElementById('sections').innerHTML = out || '<div class="card"><div class="empty">无匹配资源池</div></div>';
}

function renderAll(){ renderLegend(); renderHwChips(); renderKpis(); renderHourChart(); renderPoolTable(); renderSections(); }

document.getElementById('fdate').addEventListener('change', function(e){ state.date = e.target.value; renderAll(); });
document.getElementById('fhour').addEventListener('change', function(e){ state.hour = e.target.value; renderAll(); });
document.getElementById('fpool').addEventListener('change', function(e){ state.pool = e.target.value; renderAll(); });
document.getElementById('fhw').addEventListener('click', function(e){
  var b = e.target.closest('button');
  if (!b) return;
  state.hw = b.dataset.hw;
  renderAll();
});
document.getElementById('fq').addEventListener('input', function(e){ state.q = e.target.value.trim(); renderSections(); });
document.getElementById('flow').addEventListener('change', function(e){ state.low = e.target.checked; renderSections(); });
document.getElementById('freset').addEventListener('click', function(){
  state = {date:'all', hour:'all', pool:'', q:'', low:false, hw:'all'};
  document.getElementById('fdate').value = 'all';
  document.getElementById('fhour').value = 'all';
  document.getElementById('fpool').value = '';
  document.getElementById('fq').value = '';
  document.getElementById('flow').checked = false;
  renderAll();
});
document.getElementById('hchart').addEventListener('click', function(e){
  var row = e.target.closest('.hrow');
  if (!row) return;
  var j = row.dataset.h;
  state.hour = (state.hour === j) ? 'all' : j;
  document.getElementById('fhour').value = state.hour;
  renderAll();
});
document.addEventListener('click', function(e){
  var th = e.target.closest('th.s');
  if (!th) return;
  var k = th.dataset.k;
  if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = (k === 'ip') ? 1 : -1; }
  renderSections();
});

renderAll();
</script>
</body></html>
"""

WD_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
_ref = DATA["pools"][ORDER[0]]["frames"]
partial = [i for i, d in enumerate(DATA["days"]) if d == TODAY]
gaps = [i for i, d in enumerate(DATA["days"])
        if d != TODAY and any(x == 0 for x in _ref[i * NH:(i + 1) * NH])]


def _flag(i):
    if i in partial:
        return "（进行中）"
    if i in gaps:
        return "（采样不全）"
    return ""


dateopts = "".join(
    '<option value="%d">%s %s%s</option>' % (i, d, WD_CN[datetime.strptime(d, "%Y-%m-%d").weekday()], _flag(i))
    for i, d in enumerate(DATA["days"]))
houropts = "".join('<option value="%d">%02d:00–%02d:00</option>' % (j, h, h + 1) for j, h in enumerate(DATA["hours"]))
poolopts = "".join('<option value="%s">%s</option>' % (p, p) for p in ORDER)

notes = ["%s 为进行中，只计到 %s（有效 %.1f h）" % (DATA["days"][i], nowtxt, day_eff[i]) for i in partial]
notes += ["%s 采样不全（有效 %.1f h）" % (DATA["days"][i], day_eff[i]) for i in gaps]
pnote = ("；".join(notes) + "。") if notes else ""

rng = DATA["days"][0] + " ~ " + DATA["days"][-1]
doc = (doc.replace("__NOW__", nowtxt)
          .replace("__RANGE__", rng)
          .replace("__ND__", str(ND))
          .replace("__NB__", str(NB))
          .replace("__PARTIALNOTE__", pnote)
          .replace("__DATEOPTS__", dateopts)
          .replace("__HOUROPTS__", houropts)
          .replace("__POOLOPTS__", poolopts)
          .replace("__MISS__", miss_txt)
          .replace("__PAYLOAD__", payload))
out_path = config.OUT_DIR / config.HTML_POOL
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(doc, encoding="utf-8")
print("生成 -> %s  (%.1f KB, 天=%d, 缺帧: %s)" % (
    out_path, len(doc.encode("utf-8")) / 1024, ND, miss_txt))
