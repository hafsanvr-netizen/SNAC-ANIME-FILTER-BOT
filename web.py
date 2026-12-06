"""SNAC ANIME hacker-style landing page (served by the bot's web server)."""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SNAC ANIME</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{height:100%;background:#000;overflow:hidden;font-family:"Courier New",monospace}
canvas{position:fixed;inset:0;width:100%;height:100%}
.scan{position:fixed;inset:0;pointer-events:none;background:repeating-linear-gradient(0deg,rgba(0,0,0,.28) 0 1px,transparent 1px 3px);animation:flick .15s infinite}
.vig{position:fixed;inset:0;pointer-events:none;background:radial-gradient(circle,transparent 40%,rgba(0,0,0,.85) 100%)}
@keyframes flick{50%{opacity:.8}}
.stage{position:fixed;inset:0;display:grid;place-items:center}
.wrap{position:relative;width:min(92vw,560px);aspect-ratio:1;display:grid;place-items:center}
.ring{position:absolute;border-radius:50%}
.r1{inset:0;border:3px solid transparent;border-top-color:#0f0;border-bottom-color:#0f0;box-shadow:0 0 28px #0f0;animation:spin 1.4s linear infinite}
.r2{inset:7%;border:2px dashed #00ffa2;animation:spin 3s linear infinite reverse}
.r3{inset:14%;border:3px solid transparent;border-left-color:#0ff;border-right-color:#0ff;box-shadow:0 0 22px #0ff;animation:spin .8s linear infinite}
.r4{inset:21%;border:3px dotted #0f0;animation:spin 5s linear infinite reverse}
.r5{inset:-5%;border:1px solid rgba(0,255,70,.35);animation:pulse 1.2s ease-in-out infinite}
.orb{position:absolute;inset:0;animation:spin 1.1s linear infinite}
.orb i{position:absolute;top:-7px;left:50%;width:14px;height:14px;margin-left:-7px;border-radius:50%;background:#0f0;box-shadow:0 0 16px 6px #0f0}
.orb.b{inset:14%;animation-duration:.7s;animation-direction:reverse}
.orb.b i{background:#0ff;box-shadow:0 0 16px 6px #0ff}
.orb.c{inset:-5%;animation-duration:2.4s}
.orb.c i{background:#f0f;box-shadow:0 0 16px 6px #f0f}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes pulse{50%{transform:scale(1.05);opacity:.4}}
.glitch{position:relative;white-space:nowrap;color:#0f0;font-weight:900;font-size:clamp(22px,7.4vw,58px);letter-spacing:.05em;text-shadow:0 0 14px #0f0,0 0 40px #0a0;animation:jit 2.2s infinite}
.glitch::before,.glitch::after{content:attr(data-t);position:absolute;left:0;top:0}
.glitch::before{color:#f0f;transform:translate(-3px,0);animation:g1 1.2s infinite linear alternate-reverse}
.glitch::after{color:#0ff;transform:translate(3px,0);animation:g2 .9s infinite linear alternate-reverse}
@keyframes g1{0%{clip-path:inset(5% 0 80% 0)}20%{clip-path:inset(40% 0 30% 0)}40%{clip-path:inset(70% 0 5% 0)}60%{clip-path:inset(20% 0 55% 0)}80%{clip-path:inset(50% 0 20% 0)}100%{clip-path:inset(10% 0 75% 0)}}
@keyframes g2{0%{clip-path:inset(65% 0 10% 0)}25%{clip-path:inset(10% 0 70% 0)}50%{clip-path:inset(45% 0 35% 0)}75%{clip-path:inset(80% 0 2% 0)}100%{clip-path:inset(25% 0 50% 0)}}
@keyframes jit{0%,92%,100%{transform:none}93%{transform:translate(2px,-1px) skewX(6deg)}95%{transform:translate(-3px,1px)}97%{transform:translate(1px,2px) skewX(-6deg)}}
.term{position:fixed;left:0;right:0;bottom:6vh;text-align:center;color:#0f0;font-size:clamp(11px,3.2vw,15px);letter-spacing:.12em;text-shadow:0 0 8px #0f0}
.term b{animation:blink .7s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
.tag{position:fixed;top:4vh;left:0;right:0;text-align:center;color:#0c0;font-size:clamp(10px,2.8vw,13px);letter-spacing:.3em;opacity:.8}
</style></head>
<body>
<canvas id="c"></canvas>
<div class="stage"><div class="wrap">
<div class="ring r5"></div><div class="ring r1"></div><div class="ring r2"></div>
<div class="ring r3"></div><div class="ring r4"></div>
<div class="orb"><i></i></div><div class="orb b"><i></i></div><div class="orb c"><i></i></div>
<div class="glitch" data-t="SNAC ANIME">SNAC ANIME</div>
</div></div>
<div class="tag">// HINDI DUBBED ANIME NETWORK //</div>
<div class="term" id="t">&gt; <span id="m">INITIALIZING</span><b>_</b></div>
<div class="scan"></div><div class="vig"></div>
<script>
var c=document.getElementById('c'),x=c.getContext('2d'),w,h,cols,drops;
function size(){w=c.width=innerWidth;h=c.height=innerHeight;cols=Math.floor(w/16);drops=[];for(var i=0;i<cols;i++)drops.push(Math.random()*-60)}
size();addEventListener('resize',size);
var ch='アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモ0123456789SNACANIME<>/{}';
setInterval(function(){
 x.fillStyle='rgba(0,0,0,.09)';x.fillRect(0,0,w,h);x.font='16px monospace';
 for(var i=0;i<cols;i++){
  var t=ch.charAt(Math.floor(Math.random()*ch.length));
  x.fillStyle=Math.random()>.97?'#fff':(Math.random()>.5?'#0f0':'#0a8');
  x.fillText(t,i*16,drops[i]*16);
  if(drops[i]*16>h&&Math.random()>.975)drops[i]=0;
  drops[i]+=1.6;
 }
},30);
var msgs=['INITIALIZING','BREACHING FIREWALL','DECRYPTING ANIME DATABASE','ACCESS GRANTED','SNAC BOT STATUS: ONLINE'],k=0,m=document.getElementById('m');
setInterval(function(){k=(k+1)%msgs.length;m.textContent=msgs[k]},1600);
</script>
</body></html>
"""
