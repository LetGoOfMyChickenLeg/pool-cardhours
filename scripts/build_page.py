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
  <iframe id="f0" class="on"__F0SRC__></iframe>
  <iframe id="f1"__F1SRC__></iframe>
</main>
<script>
var tabs=document.querySelectorAll('.tab'),
    fs=[document.getElementById('f0'),document.getElementById('f1')],
    loaded=[false,false];
function load(i){
  var f=fs[i];
  if(loaded[i])return;
  if(window.__SRC__&&window.__SRC__[i]){loaded[i]=true;f.srcdoc=window.__SRC__[i];}
  else if(f.dataset.src){loaded[i]=true;f.src=f.dataset.src;}
  else if(window.__lazy){window.__lazy(i);}
}
window.__load=load;
tabs.forEach(function(t){t.onclick=function(){
  var i=+t.dataset.i;
  tabs.forEach(function(x){x.classList.toggle('on',x===t)});
  fs.forEach(function(f,j){f.classList.toggle('on',j===i)});
  load(i);
}});
</script>
__LOCK__
</body></html>
"""

MAIN_LOCK = """
<div id="pa-lock">
  <form id="pa-form" autocomplete="off" onsubmit="return false">
    <div class="pa-badge"></div>
    <div class="pa-title">访问受保护</div>
    <div class="pa-sub">请输入访问密码</div>
    <input id="pa-pw" type="password" placeholder="访问密码" autocomplete="off" spellcheck="false">
    <button type="submit">登录</button>
    <div id="pa-msg"></div>
  </form>
  <noscript>
    <div class="pa-noscript">当前环境无法完成验证，请更换浏览器后重试。</div>
  </noscript>
</div>
<style>
#pa-lock{position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;
  background:linear-gradient(165deg,#f9fbfe 0%,#e9eff9 48%,#f2f6fb 100%);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}
#pa-form{width:320px;background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:26px 24px 22px;
  box-shadow:0 2px 4px rgba(15,23,42,.04),0 18px 40px -24px rgba(15,23,42,.35);text-align:center}
.pa-badge{width:38px;height:38px;margin:0 auto 14px;border-radius:11px;
  background:linear-gradient(135deg,#2563eb,#0ea5e9);position:relative}
.pa-badge::after{content:"";position:absolute;left:50%;top:50%;width:12px;height:12px;
  transform:translate(-50%,-50%);border-radius:50%;box-shadow:0 0 0 4px rgba(255,255,255,.85)}
.pa-title{font-size:17px;font-weight:700;color:#0f172a;letter-spacing:.3px}
.pa-sub{font-size:12.5px;color:#94a3b8;margin:6px 0 16px}
#pa-pw{width:100%;height:38px;padding:0 12px;border:1px solid #e2e8f0;border-radius:9px;
  font-size:14px;color:#0f172a;outline:none;box-sizing:border-box}
#pa-pw:focus{border-color:#2563eb;box-shadow:0 0 0 3px #e0ebff}
#pa-form button{margin-top:12px;width:100%;height:38px;border:0;border-radius:9px;cursor:pointer;
  background:linear-gradient(100deg,#2563eb,#0ea5e9);color:#fff;font-size:14px;font-weight:600}
#pa-form button:hover{filter:brightness(1.05)}
#pa-msg{min-height:17px;margin-top:10px;font-size:12.5px;color:#94a3b8}
#pa-msg.err{color:#dc2626}
.pa-hint{margin-top:8px;font-size:11.5px;line-height:1.5;color:#b6c0cf}
.pa-noscript{position:fixed;left:14px;right:14px;bottom:14px;max-width:680px;margin:0 auto;
  background:#fef2f2;color:#991b1b;border:1px solid #fecaca;border-radius:10px;
  padding:12px 16px;font-size:13px}
</style>
<script>
(function(){
  // 启动看门狗：若下面的解锁脚本没能执行（响应被网络截断），自动重试
  function banner(t){
    var b=document.getElementById('pa-boot');
    if(!b){b=document.createElement('div');b.id='pa-boot';
      b.style.cssText='position:fixed;left:14px;right:14px;bottom:14px;z-index:99999;max-width:680px;margin:0 auto;background:#fef2f2;color:#991b1b;border:1px solid #fecaca;border-radius:10px;padding:12px 16px;font:13px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;box-shadow:0 8px 24px -12px rgba(0,0,0,.45);text-align:center';
      document.body.appendChild(b);}
    b.textContent=t;
  }
  function retry(){
    if(window.__paBoot)return;
    var n=+(sessionStorage.getItem('paReload')||0);
    if(n<2){
      sessionStorage.setItem('paReload',String(n+1));
      banner('网络中断，页面未完整加载，正在自动重试…');
      setTimeout(function(){location.reload();},1200);
    }else{
      banner('页面加载失败，请检查网络后刷新重试');
    }
  }
  function check(){if(!window.__paBoot)retry();}
  setTimeout(check,2500);
  window.addEventListener('load',function(){setTimeout(check,200);});
})();
</script>
<script id="pa-enc" type="application/json">__ENC__</script>
<script>
(function(){
  window.__paBoot=true;
  function fatal(text){
    var b=document.getElementById('pa-fatal');
    if(!b){
      b=document.createElement('div');b.id='pa-fatal';
      b.style.cssText='position:fixed;left:14px;right:14px;bottom:14px;z-index:99999;max-width:680px;margin:0 auto;background:#fef2f2;color:#991b1b;border:1px solid #fecaca;border-radius:10px;padding:12px 16px;font:13px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;box-shadow:0 8px 24px -12px rgba(0,0,0,.45);text-align:center';
      document.body.appendChild(b);
    }
    b.textContent=text||'加载失败，请稍后重试';
  }
  window.addEventListener('error',function(ev){
    fatal('页面加载异常');
  });
  var enc;
  try{
    enc=JSON.parse(document.getElementById('pa-enc').textContent);
    if(!enc||!enc.data||!enc.salt||!enc.tag||!enc.ctr)throw new Error('truncated');
  }catch(e){
    var n=+(sessionStorage.getItem('paReload')||0);
    if(n<2){
      sessionStorage.setItem('paReload',String(n+1));
      fatal('网络中断，页面未完整加载，正在自动重试…');
      setTimeout(function(){location.reload();},1200);
    }else{
      fatal('页面加载失败，请检查网络后刷新重试');
    }
    return;
  }
  var lock=document.getElementById('pa-lock');
  var form=document.getElementById('pa-form');
  var input=document.getElementById('pa-pw');
  var msg=document.getElementById('pa-msg');
  var done=false, busy=false, _pw='';
  var JOB_ENC_URL=__JOB_ENC_URL__;
  var JOB_LOAD_HTML='<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{height:100%;margin:0;background:#f8fafc;display:flex;align-items:center;justify-content:center;font:14px/1.5 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:#475569}</style></head><body><div>正在加载 Job 卡时数据…</div></body></html>';
  var JOB_ERR_HTML='<!DOCTYPE html><html><head><meta charset="utf-8"><style>html,body{height:100%;margin:0;background:#f8fafc;display:flex;align-items:center;justify-content:center;font:14px/1.5 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:#991b1b;text-align:center}</style></head><body><div>Job 数据加载失败（网络中断）<br><button onclick="parent.__lazy(1)" style="margin-top:10px;border:0;border-radius:6px;background:#2563eb;color:#fff;padding:6px 16px;cursor:pointer">重试</button></div></body></html>';
  function b64u(s){var b=atob(s),u=new Uint8Array(b.length);for(var i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u;}
  function hexu(s){var u=new Uint8Array(s.length/2);for(var i=0;i<u.length;i++)u[i]=parseInt(s.substr(i*2,2),16);return u;}
  function eq(a,b){if(a.length!==b.length)return false;var d=0;for(var i=0;i<a.length;i++)d|=a[i]^b[i];return d===0;}
  function decryptBlob(blob,p){
    return crypto.subtle.importKey('raw',new TextEncoder().encode(p),'PBKDF2',false,['deriveBits']).then(function(km){
      return crypto.subtle.deriveBits({name:'PBKDF2',salt:hexu(blob.salt),iterations:blob.iter,hash:'SHA-256'},km,512);
    }).then(function(bits){
      var ek=new Uint8Array(bits,0,32),mk=new Uint8Array(bits,32,32);
      var ct=b64u(blob.data);
      return crypto.subtle.importKey('raw',mk,{name:'HMAC',hash:'SHA-256'},false,['sign']).then(function(macK){
        return crypto.subtle.sign('HMAC',macK,ct).then(function(sig){
          if(!eq(new Uint8Array(sig),hexu(blob.tag)))throw new Error('bad');
          return crypto.subtle.importKey('raw',ek,'AES-CTR',false,['decrypt']);
        }).then(function(aesK){
          return crypto.subtle.decrypt({name:'AES-CTR',counter:hexu(blob.ctr),length:128},aesK,ct);
        }).then(function(pt){
          return blob.zip==='gzip'
            ? new Response(new Blob([pt]).stream().pipeThrough(new DecompressionStream('gzip'))).text()
            : Promise.resolve(new TextDecoder().decode(pt));
        });
      });
    });
  }
  function runApp(text){
    if(done)return;done=true;
    try{
      var d=JSON.parse(text);
      window.__SRC__=[TPL_POOL.replace('window.__DATA__',function(){return d.p;}),null];
      lock.parentNode.removeChild(lock);
      if(window.__load)window.__load(0);
    }catch(e){
      fatal('页面加载失败');
      if(window.console&&console.error)console.error(e);
    }
  }
  function fetchJob(attempt){
    var f=document.getElementById('f1');
    if(f)f.srcdoc=JOB_LOAD_HTML;
    fetch(JOB_ENC_URL).then(function(r){
      if(!r.ok)throw new Error('HTTP '+r.status);
      return r.json();
    }).then(function(blob){
      return decryptBlob(blob,_pw).then(function(text){
        var d=JSON.parse(text);
        window.__SRC__[1]=TPL_JOB.replace('window.__DATA__',function(){return d.j;});
        jobBusy=false;
        if(window.__load)window.__load(1);
      });
    }).catch(function(e){
      if(window.console&&console.error)console.error(e);
      if(attempt<3){
        setTimeout(function(){fetchJob(attempt+1);},1500);
      }else{
        jobBusy=false;
        var ff=document.getElementById('f1');
        if(ff)ff.srcdoc=JOB_ERR_HTML;
      }
    });
  }
  var jobBusy=false;
  window.__lazy=function(i){
    if(i===1&&!jobBusy){jobBusy=true;fetchJob(0);}
  };
  function tryUnlock(p){
    return decryptBlob(enc,p).then(runApp).catch(function(e){
      msg.textContent='密码不正确';
      msg.className='err';input.select();throw e;
    });
  }
  function doLogin(){
    if(!window.crypto||!crypto.subtle){msg.textContent='暂时无法验证，请稍后重试';msg.className='err';return;}
    if(typeof TextEncoder==='undefined'||typeof TextDecoder==='undefined'){msg.textContent='暂时无法验证，请稍后重试';msg.className='err';return;}
    if(busy)return;
    busy=true;msg.textContent='验证中…';msg.className='';
    _pw=input.value;
    var timer=setTimeout(function(){
      if(msg.textContent==='验证中…'){msg.textContent='验证中，请稍候…';msg.className='err';}
    },20000);
    function fin(){busy=false;clearTimeout(timer);}
    try{
      tryUnlock(input.value).then(fin,fin);
    }catch(e){
      fin();
      msg.textContent='密码不正确';
      msg.className='err';
      if(window.console&&console.error)console.error(e);
    }
  }
  form.addEventListener('submit',function(ev){
    ev.preventDefault();
    doLogin();
  });
  input.addEventListener('keydown',function(ev){
    if(ev.key==='Enter'||ev.keyCode===13){
      ev.preventDefault();
      doLogin();
    }
  });
  setTimeout(function(){input.focus();},50);
})();
</script>
"""


def _js_string(text):
    """转成可安全内嵌到 <script> 的 JS 字符串字面量。"""
    return json.dumps(text, ensure_ascii=False).replace("</script", "<\\/script")


def main():
    pool_data, job_data = store.load_merged(config.PAGE_DAYS)
    days = pool_data["days"]

    payload_opts = {"ensure_ascii": False, "separators": (",", ":")}
    (config.BASE_DIR / "_week13d.json").write_text(
        json.dumps(pool_data, **payload_opts), encoding="utf-8")
    (config.BASE_DIR / "_jobs_pool_13d.json").write_text(
        json.dumps(job_data, **payload_opts), encoding="utf-8")

    for script in ("_tmp_gen11.py", "_tmp_gen13.py"):
        subprocess.run([sys.executable, str(config.BASE_DIR / script)],
                       cwd=str(config.BASE_DIR), check=True)

    pool_path = config.OUT_DIR / config.HTML_POOL
    job_path = config.OUT_DIR / config.HTML_JOB
    pool_html = pool_path.read_text(encoding="utf-8")
    job_html = job_path.read_text(encoding="utf-8")

    if config.PAGE_PASSWORD:
        pool_tpl, pool_json = crypt_util.extract_payload(pool_html)
        job_tpl, job_json = crypt_util.extract_payload(job_html)
        # 池数据加密进主页；Job 数据独立成密文文件，登录后按需加载（主页瘦身约 4 倍）
        bundle = json.dumps({"p": pool_json},
                            ensure_ascii=False, separators=(",", ":"))
        blob = crypt_util.encrypt_bytes(bundle.encode("utf-8"), config.PAGE_PASSWORD)
        job_bundle = json.dumps({"j": job_json},
                                ensure_ascii=False, separators=(",", ":"))
        job_blob = crypt_util.encrypt_bytes(
            job_bundle.encode("utf-8"), config.PAGE_PASSWORD)
        for path, raw in ((pool_path, pool_html), (job_path, job_html)):
            path.write_text(crypt_util.protect_html(raw, config.PAGE_PASSWORD), encoding="utf-8")
        tpl_script = '<script>var TPL_POOL=%s,TPL_JOB=%s;</script>\n' % (
            _js_string(pool_tpl), _js_string(job_tpl))
        job_enc_url = config.JOB_ENC_FILE + "?v=" + days[-1]
        lock = tpl_script + MAIN_LOCK.replace(
            "__JOB_ENC_URL__", json.dumps(job_enc_url)).replace(
            "__ENC__", json.dumps(blob, ensure_ascii=False, separators=(",", ":")))
        f0src, f1src = "", ""
        job_enc_path = config.OUT_DIR / config.JOB_ENC_FILE
        job_enc_path.write_text(
            json.dumps(job_blob, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8")
        print("已加密池数据进主页，Job 数据独立密文 -> %s" % job_enc_path)
    else:
        lock = ""
        f0src, f1src = ' src="%s?embed=1"' % config.HTML_POOL, ' data-src="%s?embed=1"' % config.HTML_JOB

    now = datetime.now(BJ).strftime("%Y-%m-%d %H:%M")
    html = (SHELL
            .replace("__RANGE__", "%s ~ %s" % (days[0], days[-1]))
            .replace("__NOW__", now)
            .replace("__F0SRC__", f0src)
            .replace("__F1SRC__", f1src)
            .replace("__LOCK__", lock))
    out = config.OUT_DIR / config.HTML_MAIN
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print("生成 -> %s（%d 天，Job %d 个）" % (out, len(days), len(job_data["jobs"])))


if __name__ == "__main__":
    main()
