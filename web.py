"""SNAC ANIME website: hacker-style login (with logo) + premium control panel."""
import hashlib
import hmac
import html
import json
import re
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from logo import LOGO_JPG
except Exception:  # logo.py missing -> pages still work, just without the picture
    LOGO_JPG = b""


def h(s):
    return html.escape("" if s is None else str(s), quote=True)


FONT_LOGIN = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
              '<link href="https://fonts.googleapis.com/css2?family=Orbitron:wght@600;800;900&display=swap" rel="stylesheet">')
FONT_DASH = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
             '<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@500;600;700;800&family=Orbitron:wght@800;900&display=swap" rel="stylesheet">')

# ═════════════════════════ LOGIN (hacker style, unchanged look + logo) ═════════════════════════
RAIN_JS = """
var c=document.getElementById('c'),x=c.getContext('2d'),w,hh,cols,drops;
function size(){w=c.width=innerWidth;hh=c.height=innerHeight;cols=Math.floor(w/16);drops=[];for(var i=0;i<cols;i++)drops.push(Math.random()*-60)}
size();addEventListener('resize',size);
var ch='アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモ0123456789SNACANIME<>/{}';
setInterval(function(){
 x.fillStyle='rgba(0,0,0,.09)';x.fillRect(0,0,w,hh);x.font='16px monospace';
 for(var i=0;i<cols;i++){
  var t=ch.charAt(Math.floor(Math.random()*ch.length));
  x.fillStyle=Math.random()>.97?'#fff':(Math.random()>.5?'#0f0':'#0a8');
  x.fillText(t,i*16,drops[i]*16);
  if(drops[i]*16>hh&&Math.random()>.975)drops[i]=0;
  drops[i]+=1.6;
 }
},30);
"""

LOGIN_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SNAC ANIME</title><link rel="icon" href="/logo.jpg">__FONTS__
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{height:100%;background:#000;overflow:hidden;font-family:"Courier New",monospace}
canvas{position:fixed;inset:0;width:100%;height:100%}
.scan{position:fixed;inset:0;pointer-events:none;z-index:5;background:repeating-linear-gradient(0deg,rgba(0,0,0,.28) 0 1px,transparent 1px 3px);animation:flick .15s infinite}
.vig{position:fixed;inset:0;pointer-events:none;z-index:4;background:radial-gradient(circle,transparent 40%,rgba(0,0,0,.85) 100%)}
@keyframes flick{50%{opacity:.8}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes blink{50%{opacity:0}}
@keyframes pulse{50%{transform:scale(1.05);opacity:.4}}
@keyframes float{50%{transform:translateY(-6px)}}
.glitch{position:relative;white-space:nowrap;color:#0f0;font-family:Orbitron,"Courier New",monospace;font-weight:900;letter-spacing:.05em;text-shadow:0 0 14px #0f0,0 0 40px #0a0;animation:jit 2.2s infinite;font-size:clamp(22px,7vw,52px)}
.glitch::before,.glitch::after{content:attr(data-t);position:absolute;left:0;top:0}
.glitch::before{color:#f0f;transform:translate(-3px,0);animation:g1 1.2s infinite linear alternate-reverse}
.glitch::after{color:#0ff;transform:translate(3px,0);animation:g2 .9s infinite linear alternate-reverse}
@keyframes g1{0%{clip-path:inset(5% 0 80% 0)}20%{clip-path:inset(40% 0 30% 0)}40%{clip-path:inset(70% 0 5% 0)}60%{clip-path:inset(20% 0 55% 0)}80%{clip-path:inset(50% 0 20% 0)}100%{clip-path:inset(10% 0 75% 0)}}
@keyframes g2{0%{clip-path:inset(65% 0 10% 0)}25%{clip-path:inset(10% 0 70% 0)}50%{clip-path:inset(45% 0 35% 0)}75%{clip-path:inset(80% 0 2% 0)}100%{clip-path:inset(25% 0 50% 0)}}
@keyframes jit{0%,92%,100%{transform:none}93%{transform:translate(2px,-1px) skewX(6deg)}95%{transform:translate(-3px,1px)}97%{transform:translate(1px,2px) skewX(-6deg)}}
.brand{position:fixed;top:16px;left:18px;z-index:8;font:900 clamp(22px,5.5vw,30px) Orbitron,"Courier New",monospace;letter-spacing:.14em;color:#0f0;text-shadow:0 0 12px #0f0,0 0 28px #0a0}
.stage{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4.5vh;padding:9vh 0 17vh}
.wrap{position:relative;width:min(74vw,36vh,400px);aspect-ratio:1;display:grid;place-items:center}
.ring{position:absolute;border-radius:50%}
.r1{inset:0;border:3px solid transparent;border-top-color:#0f0;border-bottom-color:#0f0;box-shadow:0 0 28px #0f0;animation:spin 1.4s linear infinite}
.r2{inset:6%;border:2px dashed #00ffa2;animation:spin 3s linear infinite reverse}
.r3{inset:12%;border:3px solid transparent;border-left-color:#0ff;border-right-color:#0ff;box-shadow:0 0 22px #0ff;animation:spin .8s linear infinite}
.r4{inset:18%;border:3px dotted #0f0;animation:spin 5s linear infinite reverse}
.r5{inset:-5%;border:1px solid rgba(0,255,70,.35);animation:pulse 1.2s ease-in-out infinite}
.orb{position:absolute;inset:0;animation:spin 1.1s linear infinite}
.orb i{position:absolute;top:-7px;left:50%;width:14px;height:14px;margin-left:-7px;border-radius:50%;background:#0f0;box-shadow:0 0 16px 6px #0f0}
.orb.b{inset:12%;animation-duration:.7s;animation-direction:reverse}
.orb.b i{background:#0ff;box-shadow:0 0 16px 6px #0ff}
.orb.c{inset:-5%;animation-duration:2.4s}
.orb.c i{background:#f0f;box-shadow:0 0 16px 6px #f0f}
.logo{position:relative;width:62%;aspect-ratio:1;border-radius:50%;object-fit:cover;border:3px solid #0f0;box-shadow:0 0 22px #0f0,0 0 60px rgba(0,255,100,.45),inset 0 0 18px rgba(0,0,0,.6);animation:float 3s ease-in-out infinite;background:#001a0a}
.sub{color:#0c0;font-size:clamp(10px,2.8vw,13px);letter-spacing:.3em;opacity:.85;margin-top:-2vh;text-align:center}
.gate{position:fixed;left:50%;bottom:11vh;transform:translateX(-50%);width:min(90vw,360px);z-index:7;display:flex;gap:8px}
.gate input{flex:1;min-width:0;padding:13px 14px;background:rgba(0,16,6,.82);border:1px solid #0f0;border-radius:10px;color:#0f0;font:700 15px "Courier New",monospace;letter-spacing:.25em;outline:none;box-shadow:0 0 16px rgba(0,255,70,.35);text-align:center}
.gate input::placeholder{color:#0a6;letter-spacing:.2em}
.gate button{padding:0 18px;border:0;border-radius:10px;background:linear-gradient(135deg,#00ff66,#00c8ff);color:#001a0a;font:900 14px "Courier New",monospace;letter-spacing:.15em;cursor:pointer;box-shadow:0 0 18px rgba(0,255,100,.6)}
.err{position:fixed;left:0;right:0;bottom:7.5vh;text-align:center;color:#ff3b6b;font-size:13px;letter-spacing:.2em;z-index:7;text-shadow:0 0 8px #f03}
.term{position:fixed;left:0;right:0;bottom:4vh;text-align:center;color:#0f0;font-size:clamp(11px,3.2vw,15px);letter-spacing:.12em;text-shadow:0 0 8px #0f0;z-index:6}
.term b{animation:blink .7s steps(1) infinite}
</style></head>
<body>
<canvas id="c"></canvas>
<div class="brand">SNAC</div>
<div class="stage">
 <div class="wrap">
  <div class="ring r5"></div><div class="ring r1"></div><div class="ring r2"></div>
  <div class="ring r3"></div><div class="ring r4"></div>
  <div class="orb"><i></i></div><div class="orb b"><i></i></div><div class="orb c"><i></i></div>
  <img class="logo" src="/logo.jpg" alt="SNAC">
 </div>
 <div class="glitch" data-t="SNAC ANIME">SNAC ANIME</div>
 <div class="sub">// HINDI DUBBED ANIME NETWORK //</div>
</div>
<form class="gate" method="post" action="/login" autocomplete="off">
<input type="password" name="pw" placeholder="ACCESS KEY" required>
<button type="submit">ENTER</button>
</form>
__ERR__
<div class="term">&gt; <span id="m">INITIALIZING</span><b>_</b></div>
<div class="scan"></div><div class="vig"></div>
<script>
__RAIN__
var msgs=['INITIALIZING','BREACHING FIREWALL','DECRYPTING ANIME DATABASE','AWAITING ACCESS KEY','SNAC SYSTEM: ONLINE'],k=0,m=document.getElementById('m');
setInterval(function(){k=(k+1)%msgs.length;m.textContent=msgs[k]},1600);
</script>
</body></html>
"""

# ═════════════════════════ DASHBOARD (premium, clean) ═════════════════════════
DASH_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SNAC // Control Center</title><link rel="icon" href="/logo.jpg">__FONTS__
<style>
:root{--bg:#070b14;--card:rgba(255,255,255,.045);--card2:rgba(255,255,255,.07);--line:rgba(255,255,255,.09);--tx:#eef2ff;--mut:#97a3c0;--gold:#f5c451;--gold2:#ff9f43;--blue:#5aa9ff;--red:#ff5d73;--ok:#3ddc97}
*{margin:0;padding:0;box-sizing:border-box}
html{scroll-behavior:smooth}
body{min-height:100vh;color:var(--tx);font-family:Manrope,system-ui,-apple-system,"Segoe UI",sans-serif;font-size:15px;font-weight:500;line-height:1.45;
 background:radial-gradient(900px 520px at 88% -8%,rgba(245,196,81,.14),transparent 60%),radial-gradient(800px 520px at -8% 6%,rgba(90,169,255,.17),transparent 60%),radial-gradient(700px 600px at 50% 120%,rgba(120,90,255,.10),transparent 60%),var(--bg);background-attachment:fixed}
a{color:inherit;text-decoration:none}
.hdr{position:sticky;top:0;z-index:20;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 16px;background:rgba(7,11,20,.72);-webkit-backdrop-filter:blur(16px);backdrop-filter:blur(16px);border-bottom:1px solid var(--line)}
.brand{font:900 24px Orbitron,Manrope,sans-serif;letter-spacing:.16em;background:linear-gradient(135deg,#ffe08a,#f5c451 45%,#ff9f43);-webkit-background-clip:text;background-clip:text;color:transparent}
.hr{display:flex;align-items:center;gap:10px}
.pill{display:inline-flex;align-items:center;gap:7px;padding:6px 12px;border-radius:999px;font-weight:800;font-size:11px;letter-spacing:.12em;border:1px solid}
.pill i{width:8px;height:8px;border-radius:50%;background:currentColor;box-shadow:0 0 10px currentColor}
.pill.on{color:var(--ok);border-color:rgba(61,220,151,.4);background:rgba(61,220,151,.09)}
.pill.off{color:var(--red);border-color:rgba(255,93,115,.4);background:rgba(255,93,115,.09)}
.shell{max-width:1120px;margin:0 auto;padding:0 14px 70px}
.nav{display:flex;gap:8px;overflow-x:auto;padding:14px 2px 10px;scrollbar-width:none}
.nav::-webkit-scrollbar{display:none}
.nav a{display:flex;align-items:center;gap:9px;padding:10px 15px;border-radius:12px;color:var(--mut);font-weight:700;font-size:14px;white-space:nowrap;border:1px solid transparent;transition:.18s}
.nav a svg{width:18px;height:18px;flex:none;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
.nav a:hover{color:var(--tx);background:var(--card)}
.nav a.on{color:#1b1200;background:linear-gradient(135deg,#ffe08a,#f5c451 50%,#ff9f43);box-shadow:0 6px 22px rgba(245,196,81,.28)}
main{min-width:0}
@media(min-width:900px){
 .shell{display:grid;grid-template-columns:230px 1fr;gap:26px;align-items:start;padding-top:16px}
 .nav{flex-direction:column;overflow:visible;position:sticky;top:78px;padding:0}
 .nav a{padding:12px 15px}
}
.sec{display:none;animation:fade .25s ease}
.sec.on{display:block}
@keyframes fade{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.ttl{margin:6px 2px 14px}
.ttl h1{font-size:24px;font-weight:800;letter-spacing:-.01em}
.ttl p{color:var(--mut);margin-top:2px}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px;margin-bottom:14px;box-shadow:0 10px 40px rgba(0,0,0,.28);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px)}
.card h2{font-size:12px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;color:var(--mut);margin-bottom:14px}
.hero{display:flex;gap:18px;align-items:center;flex-wrap:wrap;background:linear-gradient(135deg,rgba(245,196,81,.12),rgba(90,169,255,.10));border-color:rgba(245,196,81,.25)}
.hero img{width:84px;height:84px;border-radius:50%;object-fit:cover;border:2px solid var(--gold);box-shadow:0 0 0 5px rgba(245,196,81,.14),0 10px 30px rgba(0,0,0,.5)}
.hero .tx{flex:1;min-width:180px}
.hero h1{font-size:22px;font-weight:800}
.hero p{color:var(--mut);margin-top:3px}
.stats{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin-bottom:14px}
@media(min-width:700px){.stats{grid-template-columns:repeat(3,1fr)}}
.stat{padding:16px;border-radius:16px;background:var(--card);border:1px solid var(--line)}
.stat span{font-size:11px;font-weight:800;letter-spacing:.14em;color:var(--mut);text-transform:uppercase}
.stat b{display:block;font-size:30px;font-weight:800;margin-top:4px;letter-spacing:-.02em}
.stat.g b{background:linear-gradient(135deg,#ffe08a,#ff9f43);-webkit-background-clip:text;background-clip:text;color:transparent}
.item{display:flex;gap:12px;align-items:flex-start;justify-content:space-between;padding:13px 14px;border-radius:14px;background:var(--card);border:1px solid var(--line);margin-bottom:9px;transition:.15s}
.item:hover{background:var(--card2)}
.item.dupe{border-color:rgba(255,93,115,.45);background:rgba(255,93,115,.05)}
.im{flex:1;min-width:0}
.it{font-weight:800;font-size:16px;word-break:break-word;line-height:1.3}
.it.mono{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:15px;color:var(--gold)}
.meta{display:flex;gap:6px;flex-wrap:wrap;margin-top:7px;align-items:center}
.tag{font-size:11px;font-weight:800;letter-spacing:.08em;padding:3px 9px;border-radius:999px;background:rgba(255,255,255,.07);color:var(--mut);border:1px solid var(--line)}
.tag.b{color:var(--blue);background:rgba(90,169,255,.1);border-color:rgba(90,169,255,.3)}
.tag.g{color:var(--gold);background:rgba(245,196,81,.1);border-color:rgba(245,196,81,.3)}
.tag.r{color:var(--red);background:rgba(255,93,115,.1);border-color:rgba(255,93,115,.35)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:9px}
.chip{font:600 12px ui-monospace,Menlo,Consolas,monospace;padding:3px 9px;border-radius:8px;background:rgba(90,169,255,.1);color:#b9d8ff;border:1px solid rgba(90,169,255,.22)}
.sm{color:var(--mut);font-size:13px;margin-top:7px;word-break:break-word}
.mut{color:var(--mut);font-size:13px;margin-top:8px}
form{margin:0}
.row{display:flex;gap:8px;margin-top:12px}
input[type=text],input[type=search],select,textarea{width:100%;padding:12px 14px;background:rgba(0,0,0,.35);border:1px solid var(--line);border-radius:12px;color:var(--tx);font:600 15px Manrope,system-ui,sans-serif;outline:none;transition:.15s}
input:focus,select:focus,textarea:focus{border-color:var(--gold);box-shadow:0 0 0 3px rgba(245,196,81,.16)}
select{margin-bottom:10px}
select option{background:#0d1322}
textarea{min-height:120px;resize:vertical;margin-bottom:10px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:11px 18px;border:0;border-radius:12px;background:linear-gradient(135deg,#ffe08a,#f5c451 50%,#ff9f43);color:#1b1200;font:800 13px Manrope,sans-serif;letter-spacing:.04em;cursor:pointer;white-space:nowrap;box-shadow:0 6px 20px rgba(245,196,81,.25);transition:.15s}
.btn:hover{transform:translateY(-1px)}
.btn:active{transform:scale(.97)}
.btn.ghost{background:transparent;color:var(--tx);border:1px solid var(--line);box-shadow:none}
.btn.ghost:hover{background:var(--card2)}
.btn.danger{background:rgba(255,93,115,.12);color:#ff8d9d;border:1px solid rgba(255,93,115,.4);box-shadow:none}
.btn.danger:hover{background:rgba(255,93,115,.22)}
.btn.sm2{padding:7px 12px;font-size:11px;border-radius:10px}
.btn.big{width:100%;padding:15px;font-size:14px}
.btn.ok{background:linear-gradient(135deg,#7bf0bd,#3ddc97);color:#02170d;box-shadow:0 6px 20px rgba(61,220,151,.25)}
.views{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px}
.views .btn{flex:1;min-width:140px}
.toast{margin:12px 0;padding:13px 16px;border-radius:14px;background:rgba(90,169,255,.12);border:1px solid rgba(90,169,255,.4);color:#cfe5ff;font-weight:700}
.drop{display:block;padding:20px;border:2px dashed rgba(245,196,81,.4);border-radius:14px;text-align:center;color:var(--gold);cursor:pointer;font-weight:800;font-size:13px;letter-spacing:.06em;margin-bottom:10px;word-break:break-all;transition:.15s}
.drop.on,.drop:hover{background:rgba(245,196,81,.07)}
.drop input{display:none}
#pv img,#pv video{max-width:100%;max-height:230px;border-radius:12px;margin-bottom:10px;border:1px solid var(--line)}
.chk{display:flex;align-items:center;gap:9px;margin-bottom:12px;color:var(--mut);font-weight:700}
.chk input{width:17px;height:17px;accent-color:#f5c451}
.bar{height:5px;border-radius:3px;background:rgba(255,255,255,.08);margin-bottom:12px;overflow:hidden}
.bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#ffe08a,#5aa9ff);transition:width .15s}
.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}
@media(max-width:560px){.two{grid-template-columns:1fr}.hero img{width:70px;height:70px}}
.sep{height:1px;background:var(--line);margin:16px 0}
.kv{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid var(--line)}
.kv:last-child{border:0}
.kv span{color:var(--mut)}
.kv b{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px;word-break:break-all;text-align:right}
</style></head>
<body>
<header class="hdr">
 <div class="brand">SNAC</div>
 <div class="hr">__PILL__<form method="post" action="/logout"><button class="btn ghost sm2">Logout</button></form></div>
</header>
<div class="shell">
<nav class="nav" id="nav">__NAV__</nav>
<main>
__TOAST__
__SECTIONS__
</main>
</div>
<script>
var G=function(i){return document.getElementById(i)};
var SECS=__SECIDS__;
function show(id){if(SECS.indexOf(id)<0)id='overview';
 SECS.forEach(function(s){G('sec-'+s).classList.toggle('on',s===id);G('nav-'+s).classList.toggle('on',s===id)});
 var n=G('nav-'+id);if(n&&n.scrollIntoView&&innerWidth<900)n.scrollIntoView({inline:'center',block:'nearest'})}
function route(){var s=location.search,id=(location.hash||'').slice(1);
 if(!id){id=/[?&]fq=/.test(s)?'filters':(/[?&](q|view)=/.test(s)?'library':'overview')}
 show(id)}
(function(){try{var u=new URL(location.href);if(u.searchParams.has('m')){u.searchParams.delete('m');history.replaceState(null,'',u.pathname+u.search+u.hash)}}catch(e){}})();
addEventListener('hashchange',route);route();
function ps(t,bad){var e=G('ps');e.textContent=t;e.style.color=bad?'#ff8d9d':'#97a3c0'}
function pick(){var f=G('fl').files[0],dn=G('dn'),pv=G('pv');pv.innerHTML='';
 if(!f){dn.textContent='Tap to attach a photo, video or file';return}
 dn.textContent=f.name+' ('+(f.size/1048576).toFixed(1)+' MB)';
 var u=URL.createObjectURL(f);
 if(f.type.indexOf('image/')==0){var im=document.createElement('img');im.src=u;pv.appendChild(im)}
 else if(f.type.indexOf('video/')==0){var v=document.createElement('video');v.src=u;v.controls=true;v.muted=true;pv.appendChild(v)}}
(function(){var fl=G('fl'),dr=G('drop');if(!fl)return;fl.onchange=pick;
 ['dragover','dragenter'].forEach(function(e){dr.addEventListener(e,function(ev){ev.preventDefault();dr.classList.add('on')})});
 ['dragleave','drop'].forEach(function(e){dr.addEventListener(e,function(ev){ev.preventDefault();dr.classList.remove('on')})});
 dr.addEventListener('drop',function(ev){if(ev.dataTransfer.files.length){fl.files=ev.dataTransfer.files;pick()}})})();
function sendPost(e){e.preventDefault();var f=G('fl').files[0],t=G('tx').value;
 if(!t.trim()&&!f){ps('Write something or attach a file',1);return false}
 if(f&&f.size>48*1048576){ps('File too large (max 48 MB)',1);return false}
 var fd=new FormData();fd.append('target',G('tg').value);fd.append('text',t);fd.append('bold',G('bd').checked?'1':'0');
 if(f)fd.append('file',f,f.name);
 var x=new XMLHttpRequest();x.open('POST','/post');
 x.upload.onprogress=function(p){if(p.lengthComputable)G('pb').style.width=(p.loaded/p.total*100)+'%'};
 x.onload=function(){G('sb').disabled=false;G('pb').style.width='0';
  try{var j=JSON.parse(x.responseText);ps(j.msg,!j.ok);if(j.ok){G('tx').value='';G('fl').value='';pick()}}catch(_){ps('Session expired or server error',1)}};
 x.onerror=function(){G('sb').disabled=false;ps('Network error',1)};
 G('sb').disabled=true;ps('Uploading...');x.send(fd);return false}
function restore(inp){var f=inp.files[0];if(!f)return;var r=new FileReader();
r.onload=function(){fetch('/restore',{method:'POST',body:r.result,headers:{'Content-Type':'text/plain'}}).then(function(x){return x.json()}).then(function(j){location.href='/?m='+encodeURIComponent(j.msg)+'#backup'}).catch(function(){alert('Restore failed')})};
r.readAsText(f)}
</script>
</body></html>
"""

ICONS = {
    "overview": '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/>',
    "library": '<rect x="2" y="2" width="20" height="20" rx="2.2"/><line x1="7" y1="2" x2="7" y2="22"/><line x1="17" y1="2" x2="17" y2="22"/><line x1="2" y1="12" x2="22" y2="12"/>',
    "filters": '<polygon points="22 3 2 3 10 12.5 10 19 14 21 14 12.5 22 3"/>',
    "post": '<line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>',
    "sources": '<circle cx="12" cy="12" r="2"/><path d="M16.2 7.8a6 6 0 0 1 0 8.5m-8.5-.1a6 6 0 0 1 0-8.5m11.3-2.8a10 10 0 0 1 0 14.1m-14.1 0a10 10 0 0 1 0-14.1"/>',
    "backup": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.7-4 3-9 3s-9-1.3-9-3"/><path d="M3 5v14c0 1.7 4 3 9 3s9-1.3 9-3V5"/>',
    "admins": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
}
SECTIONS = [("overview", "Overview"), ("library", "Anime Library"), ("filters", "Filters"),
            ("post", "Post"), ("sources", "Channels & Groups"), ("backup", "Backup"), ("admins", "Admins")]
ANCHOR = {"toggle": "overview", "add_channel": "sources", "rm_channel": "sources", "add_group": "sources",
          "rm_group": "sources", "set_bd": "backup", "add_admin": "admins", "rm_admin": "admins",
          "del_anime": "library", "dedupe": "library", "filter_off": "filters"}


def _act_form(op, val, label, cls="btn danger sm2", confirm=True):
    c = ' onsubmit="return confirm(\'Are you sure?\')"' if confirm else ""
    return ('<form method="post" action="/act"%s><input type="hidden" name="op" value="%s">'
            '<input type="hidden" name="val" value="%s"><button class="%s">%s</button></form>'
            % (c, h(op), h(val), cls, label))


def _fmt_time(ts):
    try:
        t = datetime.fromtimestamp(float(ts), timezone(timedelta(hours=6)))
        return t.strftime("%d %b %Y, %H:%M (UTC+6)")
    except Exception:
        return "never"


def _title(t, sub):
    return '<div class="ttl"><h1>%s</h1><p>%s</p></div>' % (t, sub)


def render_login(err=""):
    e = '<div class="err">%s</div>' % h(err) if err else ""
    return (LOGIN_PAGE.replace("__FONTS__", FONT_LOGIN).replace("__RAIN__", RAIN_JS).replace("__ERR__", e))


def _sec_overview(o, on):
    stats = "".join('<div class="stat%s"><span>%s</span><b>%s</b></div>' % (g, k, v) for g, k, v in (
        (" g", "Anime", o["total"]), ("", "Movies", o["movies"]), ("", "Seasons", o["seasons"]),
        ("", "Channels", len(o["channels"])), ("", "Groups", len(o["groups"])),
        ("", "Admins", len(o["owners"]) + len(o["admins"]))))
    if on:
        power = _act_form("toggle", "stop", "Stop bot", "btn danger sm2")
        state = "The bot is running and replying in your allowed groups."
    else:
        power = _act_form("toggle", "start", "Start bot", "btn ok sm2", confirm=False)
        state = "The bot is stopped and ignores every Telegram message."
    return (_title("Overview", "Everything about your bot at a glance.")
            + '<div class="card hero"><img src="/logo.jpg" alt=""><div class="tx"><h1>SNAC Anime Bot</h1><p>%s</p></div>%s</div>'
            % (state, power)
            + '<div class="stats">%s</div>' % stats
            + '<div class="card"><h2>Status</h2>'
              '<div class="kv"><span>Backup group</span><b>%s</b></div>'
              '<div class="kv"><span>Last auto backup</span><b>%s</b></div>'
              '<div class="kv"><span>Auto backup</span><b>every 24 hours, pinned in the group</b></div></div>'
            % (h(o["backup_group"]) if o["backup_group"] else "not set", h(_fmt_time(o["last_backup"]))))


def _sec_library(rows, dup_n, total_n, view, q):
    items = ""
    for a in rows:
        tag = "MOVIE" if a["type"] == "movie" else ("SEASON %s" % a["season"] if a.get("season") else "")
        status = ""
        if a["dup"]:
            status = '<span class="tag g">ORIGINAL</span>' if a["original"] else '<span class="tag r">DUPLICATE</span>'
        chips = "".join('<span class="chip">%s</span>' % h(k) for k in a["filters"])
        items += ('<div class="item%s"><div class="im"><div class="it">%s</div><div class="meta">%s%s<span class="tag">#%s</span></div>'
                  '<div class="chips">%s</div></div>%s</div>' % (
                      " dupe" if a["dup"] else "", h(a["title"]),
                      '<span class="tag b">%s</span>' % h(tag) if tag else "", status, a["id"], chips,
                      _act_form("del_anime", a["id"], "Delete")))
    if not items:
        items = '<div class="card"><p class="mut">%s</p></div>' % (
            "No duplicates found. Everything is unique." if view == "dup" else "No anime found.")
    qs = "&q=" + urllib.parse.quote(q) if q else ""
    views = ('<div class="views"><a class="btn%s" href="/?view=dup%s#library">Duplicates (%d)</a>'
             '<a class="btn%s" href="/?view=all%s#library">All (%d)</a></div>' % (
                 "" if view == "dup" else " ghost", qs, dup_n, "" if view == "all" else " ghost", qs, total_n))
    if view == "dup" and dup_n:
        views += '<div style="margin-top:10px">%s</div>' % _act_form(
            "dedupe", "1", "Delete all duplicates (keep oldest)", "btn danger big")
    return (_title("Anime Library", "Full names with every filter. Delete anything you don't need.")
            + '<div class="card">%s<form class="row" method="get" action="/#library"><input type="hidden" name="view" value="%s">'
              '<input type="search" name="q" value="%s" placeholder="Search by title or filter"><button class="btn">Search</button></form></div>'
            % (views, h(view), h(q)) + items)


def _sec_filters(flt, fq):
    items = ""
    for f in flt:
        shown = " · ".join(h(x) for x in f["items"][:4])
        more = len(f["items"]) - 4
        if more > 0:
            shown += " · +%d more" % more
        items += ('<div class="item"><div class="im"><div class="it mono">%s</div><div class="meta"><span class="tag b">%d anime</span></div>'
                  '<div class="sm">%s</div></div>%s</div>' % (
                      h(f["kw"]), f["n"], shown, _act_form("filter_off", f["kw"], "Filter off")))
    if not items:
        items = '<div class="card"><p class="mut">No filters found.</p></div>'
    return (_title("Filters", "Search words users type to find an anime. Turn off any you don't want.")
            + '<div class="card"><h2>/filter_off</h2><form class="row" style="margin-top:0" method="post" action="/act">'
              '<input type="hidden" name="op" value="filter_off"><input type="text" name="val" placeholder="Filter name (comma separated for several)" required>'
              '<button class="btn danger">Filter off</button></form>'
              '<p class="mut">Removes that filter from every anime. Same as sending /filter_off &lt;name&gt; to the bot.</p></div>'
            + '<div class="card"><form class="row" style="margin-top:0" method="get" action="/#filters">'
              '<input type="search" name="fq" value="%s" placeholder="Search filters"><button class="btn">Search</button></form></div>' % h(fq)
            + items)


def _sec_post(o):
    opts, seen = "", set()
    for label, ids in (("Group", o["groups"]), ("Channel", o["channels"]),
                       ("Backup group", [o["backup_group"]] if o["backup_group"] else [])):
        for i in ids:
            if str(i) in seen:
                continue
            seen.add(str(i))
            opts += '<option value="%s">%s  %s</option>' % (h(i), label, h(i))
    if not opts:
        return _title("Post", "Send a message through the bot.") + '<div class="card"><p class="mut">Add a group first.</p></div>'
    return (_title("Post", "Write something or attach a file and the bot posts it for you.")
            + '<div class="card"><form onsubmit="return sendPost(event)"><select id="tg">%s</select>'
              '<textarea id="tx" placeholder="Write your message..."></textarea>'
              '<label class="drop" id="drop"><input type="file" id="fl"><span id="dn">Tap to attach a photo, video or file</span></label>'
              '<div id="pv"></div><label class="chk"><input type="checkbox" id="bd" checked> Bold text</label>'
              '<div class="bar"><i id="pb"></i></div><button class="btn big" id="sb">Post now</button></form>'
              '<p class="mut" id="ps">Sent by the bot. Max file size 48 MB.</p></div>' % opts)


def _ids(ids, perm, rm_op):
    if not ids:
        return '<p class="mut">None yet.</p>'
    out = ""
    for i in ids:
        right = '<span class="tag g">PERMANENT</span>' if i in perm else _act_form(rm_op, i, "Remove")
        out += '<div class="item" style="align-items:center"><div class="im"><div class="it mono">%s</div></div>%s</div>' % (h(i), right)
    return out


def _add(op, ph, btn):
    return ('<form class="row" method="post" action="/act"><input type="hidden" name="op" value="%s">'
            '<input type="text" name="val" placeholder="%s" required><button class="btn">%s</button></form>' % (op, ph, btn))


def _sec_sources(o):
    return (_title("Channels & Groups", "Where the bot collects anime from and where users can search.")
            + '<div class="card"><h2>Channels (anime source)</h2>%s%s</div>' % (
                _ids(o["channels"], o["perm_channels"], "rm_channel"), _add("add_channel", "-100xxxxxxxxxx", "Add"))
            + '<div class="card"><h2>Allowed groups (search works here)</h2>%s%s</div>' % (
                _ids(o["groups"], o["perm_groups"], "rm_group"), _add("add_group", "-100xxxxxxxxxx", "Allow")))


def _sec_backup(o):
    return (_title("Backup", "Keep your data safe and bring it back any time.")
            + '<div class="card"><h2>Backup group</h2><div class="kv"><span>Current</span><b>%s</b></div>%s'
              '<p class="mut">New anime copies and the 6-hourly backup file go here. Last auto backup: %s</p></div>' % (
                  h(o["backup_group"]) if o["backup_group"] else "not set", _add("set_bd", "-100xxxxxxxxxx", "Set"),
                  h(_fmt_time(o["last_backup"])))
            + '<div class="card"><h2>Download &amp; restore</h2><div class="two">'
              '<a class="btn big" href="/backup.json">Download backup</a>'
              '<label class="btn ghost big" style="cursor:pointer">Restore from file<input type="file" accept=".json,application/json" onchange="restore(this)" style="display:none"></label>'
              '</div><p class="mut">Restore adds back every anime, channel, group and admin from a SNAC backup file. Existing ones are skipped.</p></div>')


def _sec_admins(o):
    rows = "".join('<div class="item" style="align-items:center"><div class="im"><div class="it mono">%s</div></div><span class="tag g">OWNER</span></div>' % h(i)
                   for i in o["owners"])
    rows += "".join('<div class="item" style="align-items:center"><div class="im"><div class="it mono">%s</div></div>%s</div>'
                    % (h(i), _act_form("rm_admin", i, "Remove")) for i in o["admins"])
    return (_title("Admins", "People who can manage the bot in Telegram.")
            + '<div class="card">%s%s</div>' % (rows, _add("add_admin", "Telegram user id", "Add admin")))


def render_dash(ctrl, msg="", q="", view="all", fq=""):
    o = ctrl.overview()
    on = ctrl.enabled()
    view = "dup" if view == "dup" else "all"
    rows, dup_n, total_n = ctrl.library(view, q)
    pill = ('<span class="pill on"><i></i>ONLINE</span>' if on else '<span class="pill off"><i></i>STOPPED</span>')
    nav = "".join('<a href="#%s" id="nav-%s"><svg viewBox="0 0 24 24">%s</svg>%s</a>' % (k, k, ICONS[k], h(t))
                  for k, t in SECTIONS)
    body = {"overview": _sec_overview(o, on), "library": _sec_library(rows, dup_n, total_n, view, q),
            "filters": _sec_filters(ctrl.filters(fq), fq), "post": _sec_post(o), "sources": _sec_sources(o),
            "backup": _sec_backup(o), "admins": _sec_admins(o)}
    sections = "".join('<section class="sec" id="sec-%s">%s</section>' % (k, body[k]) for k, _ in SECTIONS)
    toast = '<div class="toast">%s</div>' % h(msg) if msg else ""
    return (DASH_PAGE.replace("__FONTS__", FONT_DASH).replace("__PILL__", pill).replace("__NAV__", nav)
            .replace("__TOAST__", toast).replace("__SECIDS__", json.dumps([k for k, _ in SECTIONS]))
            .replace("__SECTIONS__", sections))


def parse_multipart(ctype, body):
    """multipart/form-data কে {name: (filename, content_type, bytes)} এ ভাঙে (cgi ছাড়া)।"""
    m = re.search(r'boundary="?([^";]+)"?', ctype or "")
    if not m:
        return {}
    delim = b"--" + m.group(1).encode()
    out = {}
    for chunk in body.split(delim)[1:]:
        if chunk.startswith(b"--"):
            break
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        if chunk.endswith(b"\r\n"):
            chunk = chunk[:-2]
        head, sep, data = chunk.partition(b"\r\n\r\n")
        if not sep:
            continue
        hd = head.decode("utf-8", "replace")
        nm = re.search(r'name="([^"]*)"', hd)
        if not nm:
            continue
        fn = re.search(r'filename="([^"]*)"', hd)
        ct = re.search(r"content-type:\s*([^\r\n]+)", hd, re.I)
        out[nm.group(1)] = (fn.group(1) if fn else None, ct.group(1).strip() if ct else None, data)
    return out


def start_server(port, ctrl):
    tok = hmac.new((ctrl.secret or "snac").encode(), b"snac-web:" + ctrl.password.encode(),
                   hashlib.sha256).hexdigest()
    fails = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def ip(self):
            return (self.headers.get("X-Forwarded-For") or self.client_address[0]).split(",")[0].strip()

        def authed(self):
            try:
                c = SimpleCookie(self.headers.get("Cookie", ""))
                return "snac" in c and hmac.compare_digest(c["snac"].value, tok)
            except Exception:
                return False

        def send(self, body, code=200, ctype="text/html; charset=utf-8", extra=()):
            if isinstance(body, str):
                body = body.encode("utf-8")
            hd = dict(extra)
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if "Cache-Control" not in hd:
                self.send_header("Cache-Control", "no-store")
            for k, v in hd.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def redirect(self, to, extra=()):
            self.send_response(303)
            self.send_header("Location", to)
            self.send_header("Content-Length", "0")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()

        def body(self, limit):
            n = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(min(n, limit)) if n <= limit else None

        def form(self):
            raw = self.body(4096) or b""
            return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "ignore")).items()}

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            qs = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            if u.path == "/health":
                return self.send("ok", ctype="text/plain")
            if u.path in ("/logo.jpg", "/favicon.ico"):
                if not LOGO_JPG:
                    return self.send("no logo", 404, "text/plain")
                return self.send(LOGO_JPG, ctype="image/jpeg", extra=[("Cache-Control", "public, max-age=86400")])
            if u.path == "/backup.json":
                if not self.authed():
                    return self.redirect("/")
                name = "snac_backup_" + datetime.now(timezone(timedelta(hours=6))).strftime("%Y%m%d_%H%M") + ".json"
                return self.send(ctrl.export_bytes(), ctype="application/json",
                                 extra=[("Content-Disposition", 'attachment; filename="%s"' % name)])
            if u.path == "/":
                if self.authed():
                    return self.send(render_dash(ctrl, qs.get("m", ""), qs.get("q", ""), qs.get("view", "all"),
                                                 qs.get("fq", "")))
                return self.send(render_login())
            self.send("not found", 404, "text/plain")

        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            if path == "/login":
                ip, now = self.ip(), time.time()
                cnt, first = fails.get(ip, (0, now))
                if cnt >= 5 and now - first < 300:
                    return self.send(render_login("TOO MANY ATTEMPTS - WAIT 5 MIN"), 429)
                if now - first >= 300:
                    cnt, first = 0, now
                pw = self.form().get("pw", "")
                if hmac.compare_digest(pw.encode(), ctrl.password.encode()):
                    fails.pop(ip, None)
                    cookie = "snac=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=604800" % tok
                    if self.headers.get("X-Forwarded-Proto") == "https":
                        cookie += "; Secure"
                    return self.redirect("/", [("Set-Cookie", cookie)])
                fails[ip] = (cnt + 1, first)
                return self.send(render_login("ACCESS DENIED"), 401)
            if path == "/logout":
                return self.redirect("/", [("Set-Cookie", "snac=; Path=/; Max-Age=0")])
            if path == "/post":
                if not self.authed():
                    return self.send(json.dumps({"ok": False, "msg": "Session expired - login again"}), 401, "application/json")
                n = int(self.headers.get("Content-Length") or 0)
                if n > 52 * 1024 * 1024:
                    return self.send(json.dumps({"ok": False, "msg": "File too large (max 48 MB)"}), 413, "application/json")
                parts = parse_multipart(self.headers.get("Content-Type", ""), self.rfile.read(n))
                text = parts.get("text", (None, None, b""))[2].decode("utf-8", "ignore")
                target = parts.get("target", (None, None, b""))[2].decode("utf-8", "ignore")
                bold = parts.get("bold", (None, None, b"1"))[2] == b"1"
                f = parts.get("file")
                file = (f[0] or "file", f[1], f[2]) if f and f[0] and f[2] else None
                ok, msg = ctrl.post(target, text, bold, file)
                return self.send(json.dumps({"ok": ok, "msg": msg}), ctype="application/json")
            if not self.authed():
                return self.redirect("/")
            if path == "/act":
                f = self.form()
                msg = ctrl.act(f.get("op", ""), f.get("val", ""))
                anchor = ANCHOR.get(f.get("op", ""), "")
                return self.redirect("/?m=" + urllib.parse.quote(msg) + ("#" + anchor if anchor else ""))
            if path == "/restore":
                raw = self.body(30 * 1024 * 1024)
                msg = "File too large" if raw is None else ctrl.import_bytes(raw)
                return self.send(json.dumps({"msg": msg}), ctype="application/json")
            self.send("not found", 404, "text/plain")

    srv = ThreadingHTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
