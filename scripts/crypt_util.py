"""页面数据加密：AES-256-CTR + HMAC-SHA256（先加密后认证），密钥由 PBKDF2 派生。

构建端只用 Python 标准库实现加密；浏览器端用 WebCrypto 做对应解密，
解密脚本由 protect_html() 注入页面。

明文在加密前先做 gzip 压缩：数据是大量数字与重复结构，压缩率约 4:1，
可显著减小页面体积（密文是随机字节，HTTP 层基本压不动）。
"""
import base64
import gzip
import hashlib
import hmac
import json
import os

# --------------------------------------------------------------------------- AES-256

MASK8 = 0xFF


def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a <<= 1
        if a & 0x100:
            a ^= 0x11B
        b >>= 1
    return r & MASK8


def _build_sbox():
    exp = [0] * 255
    log = [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x = _gmul(x, 3)

    def inv(a):
        return 0 if a == 0 else exp[(255 - log[a]) % 255]

    def affine(b):
        s = b
        for _ in range(4):
            b = ((b << 1) | (b >> 7)) & MASK8
            s ^= b
        return s ^ 0x63

    box = [affine(inv(a)) for a in range(256)]
    assert box[0] == 0x63 and box[1] == 0x7C and box[0x53] == 0xED, "S-box 生成异常"
    return box


SBOX = _build_sbox()
MUL2 = [_gmul(i, 2) for i in range(256)]
MUL3 = [_gmul(i, 3) for i in range(256)]


def _expand_key(key):
    nk, nr = 8, 14
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = MUL2[rcon]
        elif i % nk == 4:
            t = [SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return [sum(w[4 * r:4 * r + 4], []) for r in range(nr + 1)]


def _shift_rows(s):
    out = [0] * 16
    for r in range(4):
        for c in range(4):
            out[r + 4 * c] = s[r + 4 * ((c + r) % 4)]
    return out


def _mix_columns(s):
    out = [0] * 16
    for c in range(4):
        a0, a1, a2, a3 = s[4 * c:4 * c + 4]
        out[4 * c + 0] = MUL2[a0] ^ MUL3[a1] ^ a2 ^ a3
        out[4 * c + 1] = a0 ^ MUL2[a1] ^ MUL3[a2] ^ a3
        out[4 * c + 2] = a0 ^ a1 ^ MUL2[a2] ^ MUL3[a3]
        out[4 * c + 3] = MUL3[a0] ^ a1 ^ a2 ^ MUL2[a3]
    return out


def _encrypt_block(block, rks):
    s = [block[i] ^ rks[0][i] for i in range(16)]
    for rnd in range(1, 14):
        s = [SBOX[b] for b in s]
        s = _shift_rows(s)
        s = _mix_columns(s)
        rk = rks[rnd]
        s = [s[i] ^ rk[i] for i in range(16)]
    s = [SBOX[b] for b in s]
    s = _shift_rows(s)
    rk = rks[14]
    return bytes(s[i] ^ rk[i] for i in range(16))


def _ctr_xor(data, key, counter16):
    rks = _expand_key(key)
    out = bytearray(len(data))
    ctr = int.from_bytes(counter16, "big")
    limit = 1 << 128
    for off in range(0, len(data), 16):
        ks = _encrypt_block(ctr.to_bytes(16, "big"), rks)
        chunk = data[off:off + 16]
        for i, b in enumerate(chunk):
            out[off + i] = b ^ ks[i]
        ctr = (ctr + 1) % limit
    return bytes(out)


def encrypt_bytes(plaintext, password, iterations=200_000, compress=True):
    salt = os.urandom(16)
    counter = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, 64)
    enc_key, mac_key = dk[:32], dk[32:]
    if compress:
        # mtime=0 保证同输入产出一致（不写入时间戳）
        plaintext = gzip.compress(plaintext, 9, mtime=0)
    ct = _ctr_xor(plaintext, enc_key, counter)
    tag = hmac.new(mac_key, ct, hashlib.sha256).digest()
    return {
        "v": 1,
        "alg": "AES-256-CTR+HMAC-SHA256",
        "kdf": "PBKDF2-SHA256",
        "iter": iterations,
        "zip": "gzip" if compress else "",
        "salt": salt.hex(),
        "ctr": counter.hex(),
        "tag": tag.hex(),
        "data": base64.b64encode(ct).decode("ascii"),
    }


# --------------------------------------------------------------------------- 页面注入

LOCK_HTML = """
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
.pa-noscript{position:fixed;left:14px;right:14px;bottom:14px;max-width:680px;margin:0 auto;
  background:#fef2f2;color:#991b1b;border:1px solid #fecaca;border-radius:10px;
  padding:12px 16px;font-size:13px}
</style>
<script id="pa-enc" type="application/json">__ENC__</script>
<script>
(function(){
  function fatal(text){
    var b=document.getElementById('pa-fatal');
    if(!b){
      b=document.createElement('div');b.id='pa-fatal';
      b.style.cssText='position:fixed;left:14px;right:14px;bottom:14px;z-index:99999;max-width:680px;margin:0 auto;background:#fef2f2;color:#991b1b;border:1px solid #fecaca;border-radius:10px;padding:12px 16px;font:13px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif;box-shadow:0 8px 24px -12px rgba(0,0,0,.45)';
      document.body.appendChild(b);
    }
    b.textContent=text||'加载失败，请稍后重试';
  }
  window.addEventListener('error',function(ev){
    fatal('页面加载失败');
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
  var done=false, busy=false;
  function b64u(s){var b=atob(s),u=new Uint8Array(b.length);for(var i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u;}
  function hexu(s){var u=new Uint8Array(s.length/2);for(var i=0;i<u.length;i++)u[i]=parseInt(s.substr(i*2,2),16);return u;}
  function eq(a,b){if(a.length!==b.length)return false;var d=0;for(var i=0;i<a.length;i++)d|=a[i]^b[i];return d===0;}
  function runApp(){
    if(done)return;done=true;
    var el=document.getElementById('pa-app');
    var code=el.textContent;
    lock.parentNode.removeChild(lock);
    try{
      window.eval(code);
    }catch(e){
      fatal('页面加载失败');
      if(window.console&&console.error)console.error(e);
    }
    if(el.parentNode)el.parentNode.removeChild(el);
  }
  function unlock(p){
    return crypto.subtle.importKey('raw',new TextEncoder().encode(p),'PBKDF2',false,['deriveBits']).then(function(km){
      return crypto.subtle.deriveBits({name:'PBKDF2',salt:hexu(enc.salt),iterations:enc.iter,hash:'SHA-256'},km,512);
    }).then(function(bits){
      var ek=new Uint8Array(bits,0,32),mk=new Uint8Array(bits,32,32);
      var ct=b64u(enc.data);
      return crypto.subtle.importKey('raw',mk,{name:'HMAC',hash:'SHA-256'},false,['sign']).then(function(macK){
        return crypto.subtle.sign('HMAC',macK,ct).then(function(sig){
          if(!eq(new Uint8Array(sig),hexu(enc.tag)))throw new Error('bad');
          return crypto.subtle.importKey('raw',ek,'AES-CTR',false,['decrypt']);
        }).then(function(aesK){
          return crypto.subtle.decrypt({name:'AES-CTR',counter:hexu(enc.ctr),length:128},aesK,ct);
        }).then(function(pt){
          var text = enc.zip==='gzip'
            ? new Response(new Blob([pt]).stream().pipeThrough(new DecompressionStream('gzip'))).text()
            : Promise.resolve(new TextDecoder().decode(pt));
          return text.then(function(t){
            window.__DATA__=JSON.parse(t);
            runApp();
          });
        });
      });
    });
  }
  function tryUnlock(p){
    return unlock(p).catch(function(e){
      msg.textContent='密码不正确';
      msg.className='err';input.select();throw e;
    });
  }
  function doLogin(){
    if(!window.crypto||!crypto.subtle){msg.textContent='暂时无法验证，请稍后重试';msg.className='err';return;}
    if(typeof TextEncoder==='undefined'||typeof TextDecoder==='undefined'){msg.textContent='暂时无法验证，请稍后重试';msg.className='err';return;}
    if(busy)return;
    busy=true;msg.textContent='验证中…';msg.className='';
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


def _json_object_end(text, start):
    depth, in_str, esc = 0, False, False
    i = start
    while i < len(text):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i + 1
        i += 1
    raise ValueError("未找到 DATA JSON 的结束位置")


def extract_payload(html):
    """拆出页面里的明文数据与可执行模板。

    返回 (template, json_text)：template 中 `var DATA = {...}` 被替换为
    `var DATA = window.__DATA__`，其余样式与脚本原样保留，可直接放入 iframe。
    """
    mark = "var DATA = "
    pos = html.find(mark)
    if pos < 0:
        raise ValueError("页面中未找到 var DATA 赋值")
    j0 = pos + len(mark)
    if html[j0:j0 + 1] != "{":
        raise ValueError("var DATA 后面不是 JSON 对象")
    j1 = _json_object_end(html, j0)
    json_text = html[j0:j1]
    return html[:j0] + "window.__DATA__" + html[j1:], json_text


def protect_html(html, password, iterations=200_000):
    """把页面里 `var DATA = {...};` 的明文数据加密，并注入密码解锁层。"""
    template, json_text = extract_payload(html)
    blob = encrypt_bytes(json_text.encode("utf-8"), password, iterations)

    pos = template.find("window.__DATA__")
    open_pos = template.rfind("<script", 0, pos)
    if open_pos < 0:
        raise ValueError("未找到 DATA 所在的 script 标签")
    head_end = template.index(">", open_pos) + 1
    close_pos = template.index("</script>", pos)

    inner = template[head_end:close_pos]
    enc_json = json.dumps(blob, ensure_ascii=False, separators=(",", ":"))

    result = (template[:open_pos]
              + '<script type="text/plain" id="pa-app">' + inner + "</script>"
              + template[close_pos + len("</script>"):])

    lock = LOCK_HTML.replace("__ENC__", enc_json)
    if "</body>" in result:
        result = result.replace("</body>", lock + "\n</body>", 1)
    else:
        result += lock
    return result


# --------------------------------------------------------------------------- 自测

def _selftest():
    # FIPS-197 附录 C.3：AES-256 单块
    key = bytes.fromhex("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f")
    pt = bytes.fromhex("00112233445566778899aabbccddeeff")
    expect = bytes.fromhex("8ea2b7ca516745bfeafc49904b496089")
    got = _encrypt_block(pt, _expand_key(key))
    assert got == expect, "AES-256 向量不匹配: %s" % got.hex()

    # NIST SP 800-38A F.5.5：AES-256-CTR 首块
    ckey = bytes.fromhex("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4")
    counter = bytes.fromhex("f0f1f2f3f4f5f6f7f8f9fafbfcfdfeff")
    plain = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
    cexpect = bytes.fromhex("601ec313775789a5b7a7f504bbf3d228")
    cgot = _ctr_xor(plain, ckey, counter)
    assert cgot == cexpect, "AES-CTR 向量不匹配: %s" % cgot.hex()

    # CTR 加解密对称性
    back = _ctr_xor(cgot, ckey, counter)
    assert back == plain, "CTR 往返失败"

    # 页面保护后不应残留明文
    sample = '<html><body><script>var DATA = {"a": "机密", "b": [1,2,3]};</script></body></html>'
    out = protect_html(sample, "test-password", iterations=1000)
    assert "机密" not in out and '"a":' not in out, "明文未清除"
    assert 'id="pa-app"' in out and 'type="text/plain"' in out and 'id="pa-lock"' in out
    assert "var DATA = window.__DATA__;" in out
    print("selftest OK")


if __name__ == "__main__":
    _selftest()
