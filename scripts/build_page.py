"""从数据库合并最近 N 天数据，生成两个子页面和融合页签主页面。"""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import config
import crypt_util
import store

BJ = timezone(timedelta(hours=8))

SHELL = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>卡时看板</title>
<style>
html,body{height:100%;margin:0}
body{display:flex;flex-direction:column;background:linear-gradient(165deg,#eef2f8,#e6ecf6);color:#0f172a;
  font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}
header{flex:none;display:flex;align-items:center;gap:20px;padding:13px 22px;
  background:linear-gradient(100deg,#0b1220 0%,#152238 55%,#1b3a6b 100%);
  border-bottom:1px solid rgba(255,255,255,.08);box-shadow:0 2px 14px rgba(2,6,23,.22)}
h1{font-size:19px;margin:0;letter-spacing:.6px;font-weight:700;color:#fff;display:flex;align-items:center;gap:10px}
h1::before{content:"";width:9px;height:9px;border-radius:50%;background:#38bdf8;box-shadow:0 0 0 4px rgba(56,189,248,.18)}
.tabs{display:flex;gap:6px}
.tab{height:32px;padding:0 16px;border:1px solid rgba(255,255,255,.16);background:rgba(255,255,255,.06);border-radius:8px;
  color:#cbd5e1;font-size:13px;cursor:pointer;transition:background .15s,color .15s}
.tab:hover{background:rgba(255,255,255,.13);color:#fff}
.tab.on{background:#38bdf8;border-color:#38bdf8;color:#06243a;font-weight:600}
.meta{margin-left:auto;color:#94a3b8;font-size:12px;white-space:nowrap}
main{flex:1;min-height:0;position:relative}
iframe{position:absolute;inset:0;width:100%;height:100%;border:0;display:none;background:transparent}
iframe.on{display:block}
</style></head>
<body>
<header>
  <h1>卡时看板</h1>
  <div class="tabs">
    <button class="tab on" data-i="0">资源池卡时</button>
    <button class="tab" data-i="1">Job 卡时</button>
  </div>
  <span class="meta">__RANGE__ · 全部 · 更新于 __NOW__</span>
</header>
<main>
  <iframe id="f0" class="on" src="__POOLPAGE__?embed=1"></iframe>
  <iframe id="f1" data-src="__JOBPAGE__?embed=1"></iframe>
</main>
<script>
var tabs=document.querySelectorAll('.tab'),
    fs=[document.getElementById('f0'),document.getElementById('f1')];
tabs.forEach(function(t){t.onclick=function(){
  var i=+t.dataset.i;
  tabs.forEach(function(x){x.classList.toggle('on',x===t)});
  fs.forEach(function(f,j){f.classList.toggle('on',j===i)});
  var f=fs[i];
  if(!f.src && f.dataset.src){f.src=f.dataset.src;}
}});
</script>
</body></html>
"""


def main():
    pool_data, job_data = store.load_merged(config.PAGE_DAYS)
    days = pool_data["days"]

    payload_opts = {"ensure_ascii": False, "separators": (",", ":")}
    (config.BASE_DIR / "_week13d.json").write_text(
        json.dumps(pool_data, **payload_opts), encoding="utf-8")
    (config.BASE_DIR / "_jobs_pool_13d.json").write_text(
        json.dumps(job_data, **payload_opts), encoding="utf-8")

    for script in ("_tmp_gen11.py", "_tmp_gen12.py"):
        subprocess.run([sys.executable, str(config.BASE_DIR / script)],
                       cwd=str(config.BASE_DIR), check=True)

    if config.PAGE_PASSWORD:
        for name in (config.HTML_POOL, config.HTML_JOB):
            path = config.OUT_DIR / name
            path.write_text(
                crypt_util.protect_html(path.read_text(encoding="utf-8"), config.PAGE_PASSWORD),
                encoding="utf-8")
        print("已加密两个子页面的数据（AES-256-CTR）")

    now = datetime.now(BJ).strftime("%Y-%m-%d %H:%M")
    html = (SHELL
            .replace("__RANGE__", "%s ~ %s" % (days[0], days[-1]))
            .replace("__NOW__", now)
            .replace("__POOLPAGE__", config.HTML_POOL)
            .replace("__JOBPAGE__", config.HTML_JOB))
    out = config.OUT_DIR / config.HTML_MAIN
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print("生成 -> %s（%d 天，Job %d 个）" % (out, len(days), len(job_data["jobs"])))


if __name__ == "__main__":
    main()
