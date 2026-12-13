"""The key, live: a page that turns with the monitor.

The page is one object. The signed manifest is the bitting, the ledger frames
are the flutes on the collar, and every decision the monitor makes turns the
key one notch or jams it against a pin. Nothing on the page is invented: the
event stream is the monitor's own ledger.

    python3 -m failsafe keyui --socket run/monitor.sock --ledger run/ledger.jsonl \
        --operator-key keys/operator.key --port 8770

`--replay FILE` serves the same page from a recorded run, which is how the
still frames and the video are captured.
"""

import argparse
import base64
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .graphview import render as render_graph
from .playground import Playground, render as render_play, training_sample
from .agent import MonitorClient, build_grant

MONO = "\"IBM Plex Mono\", 'DejaVu Sans Mono', ui-monospace, monospace"
DISP = "\"Silkscreen\", \"Nimbus Sans\", \"Liberation Sans\", \"DejaVu Sans\", sans-serif"

CSS = """
@font-face{font-family:'Silkscreen';font-style:normal;font-weight:400;font-display:swap;src:url('/site/assets/Silkscreen-400.woff2') format('woff2')}
@font-face{font-family:'Silkscreen';font-style:normal;font-weight:700;font-display:swap;src:url('/site/assets/Silkscreen-700.woff2') format('woff2')}
@font-face{font-family:'IBM Plex Mono';font-style:normal;font-weight:400;font-display:swap;src:url('/site/assets/IBMPlexMono-400.woff2') format('woff2')}
@font-face{font-family:'IBM Plex Mono';font-style:normal;font-weight:500;font-display:swap;src:url('/site/assets/IBMPlexMono-500.woff2') format('woff2')}
*{box-sizing:border-box}
html,body{margin:0;height:100%%;background:#04060a;overflow:hidden;font-family:'IBM Plex Mono',ui-monospace,monospace}
#stage{position:relative;width:1600px;height:1000px;margin:0 auto;background:#04060a;overflow:hidden}
#base,#bloom{position:absolute;left:0;top:0;width:1600px;height:1000px;display:block}
#bloom{filter:blur(16px) brightness(1.06);opacity:.42;mix-blend-mode:screen}
#b-ok,#b-deny{position:absolute;top:716px;height:34px;padding:0;background:transparent;
  border:1px solid rgba(169,203,226,.42);color:transparent;cursor:pointer;display:none;
  font:0/0 a;border-radius:0}
#b-rev{position:absolute;top:148px;left:1300px;width:232px;height:30px;padding:0;background:transparent;
 border:1px solid rgba(169,203,226,.26);cursor:pointer}
#b-rev:hover{background:rgba(255,162,60,.08)}
#b-deny{left:68px;width:96px}
#b-ok{left:176px;width:116px;border-color:#ffa23c}
#b-ok:hover,#b-deny:hover{background:rgba(255,162,60,.10)}
#about{position:fixed;inset:0;z-index:40;background:rgba(3,6,10,.94);display:flex;align-items:center;justify-content:center;padding:26px;overflow:auto}
#about.hide{display:none}
#about .abox{max-width:900px;border:1px solid rgba(169,203,226,.26);background:rgba(6,10,15,.97);padding:28px 30px 30px}
#about .ah{font-size:9px;letter-spacing:3px;color:rgba(150,180,200,.75);border-bottom:1px solid rgba(169,203,226,.18);padding-bottom:10px}
#about .adef{font-size:15px;line-height:1.6;color:#dbeaf6;margin:16px 0 22px;max-width:64ch}
#about .aleg{display:grid;grid-template-columns:1fr 1fr;gap:16px 30px}
#about .aleg.st{grid-template-columns:repeat(3,1fr)}
#about .lg b{display:block;font-size:9px;letter-spacing:2.6px;color:#8fe9ff;font-weight:400}
#about .lg span{display:block;font-size:12px;line-height:1.55;color:rgba(198,220,236,.78);margin-top:4px}
#about .ah2{font-size:9px;letter-spacing:3px;color:rgba(150,180,200,.75);margin:26px 0 12px;border-bottom:1px solid rgba(169,203,226,.18);padding-bottom:10px}
#about #abtn{margin-top:26px;background:#58e7ff;color:#04121a;border:0;padding:13px 22px;font:inherit;font-size:10px;letter-spacing:2.6px;cursor:pointer}
#ab-open{position:fixed;left:14px;top:12px;z-index:39;background:rgba(4,6,10,.7);border:1px solid rgba(169,203,226,.3);color:rgba(196,216,232,.7);font:inherit;font-size:9px;letter-spacing:2.2px;padding:7px 11px;cursor:pointer}
#ab-open:hover{color:#9AF4FF;border-color:rgba(88,231,255,.5)}
"""

BODY = """
__ABOUT__
<button id="ab-open" type="button">WHAT THIS IS</button>
<canvas id="base"></canvas><canvas id="bloom"></canvas>
<button id="b-deny" aria-label="Refuse this call"></button><button id="b-ok" aria-label="Sign the turn and allow this call"></button><button id="b-rev" aria-label="Withdraw the key"></button>
<script>
(function(){
  var a=document.getElementById('about'),o=document.getElementById('ab-open'),b=document.getElementById('abtn');
  if(b) b.addEventListener('click',function(){ a.classList.add('hide'); });
  if(o) o.addEventListener('click',function(){ a.classList.remove('hide'); });
})();
</script>

<script>
/* the console is a 1600x1000 drawing; a narrower screen scales it down whole
   rather than clipping the right-hand controls off the edge */
(function(){
  function fit(){
    var st=document.getElementById('stage'); if(!st) return;
    var s=Math.min(window.innerWidth/1600, window.innerHeight/1000);
    st.style.transformOrigin='top left';
    st.style.transform='scale('+s+')';
    st.style.margin='0';
    st.style.position='absolute';
    st.style.left=Math.max(0,(window.innerWidth-1600*s)/2)+'px';
    st.style.top=Math.max(0,(window.innerHeight-1000*s)/2)+'px';
  }
  fit(); window.addEventListener('resize',fit);
})();
</script>
"""

JS = r"""
(function(){
const W=1600,H=1000;
const cv=document.getElementById('base');cv.width=W;cv.height=H;
const g=cv.getContext('2d');
const MONO='"IBM Plex Mono","DejaVu Sans Mono",monospace';
const SILK='"Silkscreen",monospace';
const INK='rgba(169,203,226,',HOT='#ffa23c',WHITE='#eef8ff';
const MODE='__MODE__';
const CX=880,CY=486,DIST=1700,FOC=4620;
const YAW=-0.30,PITCH=0.62;
let TURN=0, GHOST=0, JAMTOOTH=-1, HITTOOTH=-1, TOKEN=0, DIM=1;

function rot(p){
  const cy=Math.cos(YAW),sy=Math.sin(YAW),cp=Math.cos(PITCH),sp=Math.sin(PITCH);
  const ca=Math.cos(TURN+GHOST),sa=Math.sin(TURN+GHOST);
  const x0=p[0]-104, y0=p[1]*ca-p[2]*sa, z0=p[1]*sa+p[2]*ca;
  const x1=x0*cy+z0*sy, z1=-x0*sy+z0*cy;
  const y2=y0*cp-z1*sp, z2=y0*sp+z1*cp;
  return [x1,y2,z2];
}
function proj(p){const r=rot(p);const s=FOC/(DIST-r[2]);return [CX+r[0]*s,CY-r[1]*s,r[2]];}

const faces=[];
function add(pts,col,tag){faces.push({p:pts,col:col,tag:tag||null});}
function cylX(x0,x1,r,seg,col,flute){
  for(let i=0;i<seg;i++){
    const a0=i*2*Math.PI/seg,a1=(i+1)*2*Math.PI/seg;
    let r0=r,r1=r;
    if(flute){r0=(i%2? r*0.90:r*1.0);r1=((i+1)%2? r*0.90:r*1.0);}
    add([[x0,Math.cos(a0)*r0,Math.sin(a0)*r0],[x1,Math.cos(a0)*r0,Math.sin(a0)*r0],
         [x1,Math.cos(a1)*r1,Math.sin(a1)*r1],[x0,Math.cos(a1)*r1,Math.sin(a1)*r1]],
        col, flute?{flute:Math.floor(i/2)}:null);
  }
}
function discX(x,r0,r1,seg,col){
  for(let i=0;i<seg;i++){
    const a0=i*2*Math.PI/seg,a1=(i+1)*2*Math.PI/seg;
    add([[x,Math.cos(a0)*r0,Math.sin(a0)*r0],[x,Math.cos(a0)*r1,Math.sin(a0)*r1],
         [x,Math.cos(a1)*r1,Math.sin(a1)*r1],[x,Math.cos(a1)*r0,Math.sin(a1)*r0]],col,null);
  }
}
const TEETH=[[232,16],[258,9],[284,21],[310,6],[336,13],[358,23]];
function extrude(profile,z0,z1,col,tags){
  add(profile.map(function(p){return [p[0],p[1],z0];}),col,null);
  add(profile.slice().reverse().map(function(p){return [p[0],p[1],z1];}),col,null);
  for(let i=0;i<profile.length;i++){
    const a=profile[i],b=profile[(i+1)%profile.length];
    add([[a[0],a[1],z0],[b[0],b[1],z0],[b[0],b[1],z1],[a[0],a[1],z1]],col,tags?tags[i]:null);
  }
}
const METAL=[132,146,158],DARK=[30,38,46],CUT=[255,162,60];
let pinCount=[],BASE_N=0;
function build(cut){
  cut=cut||[];
  faces.length=0;pinCount=[];
  cylX(-8,8,58,40,METAL); discX(-8,27,58,40,METAL); discX(8,27,58,40,METAL); cylX(-8,8,27,32,DARK);
  cylX(-6,44,17,20,METAL);
  cylX(44,74,26,48,METAL,true);
  cylX(74,214,13.5,18,METAL);
  let prof=[[214,-24],[214,24]];
  const tags=[];
  function push(a,b,t){prof.push(a);tags.push(t);prof.push(b);tags.push(t);}
  TEETH.forEach(function(t,i){
    const chipped=(cut.indexOf(i)>=0);
    const h=chipped?1.0:t[1], h2=chipped?3.6:t[1];
    prof.push([t[0],24]);tags.push({tooth:i});
    prof.push([t[0],24-h]);tags.push({tooth:i});
    if(chipped){
      prof.push([t[0]+5,24-h]);tags.push({tooth:i});
      prof.push([t[0]+5,24-h2]);tags.push({tooth:i});
      prof.push([t[0]+13,24-h2]);tags.push({tooth:i});
    } else {
      prof.push([t[0]+13,24-h]);tags.push({tooth:i});
    }
    prof.push([t[0]+13,24]);tags.push({tooth:i});
  });
  prof.push([372,24]);tags.push(null);prof.push([372,-24]);tags.push(null);
  extrude(prof,-4.5,4.5,METAL,tags);
  BASE_N=faces.length;
  for(let i=0;i<6;i++){pinCount.push(faces.length);pinFaces(i);}
}

function pinFaces(i){
  const t=TEETH[i]||TEETH[0];
  const x=t[0]+5,y=24-t[1],z=0;
  add([[x,y-7,z-3.4],[x,y+50,z-3.4],[x,y+50,z+3.4],[x,y-7,z+3.4]],CUT,{pin:1});
  add([[x-3.4,y-7,z-3.4],[x+3.4,y-7,z-3.4],[x+3.4,y+50,z-3.4],[x-3.4,y+50,z-3.4]],CUT,{pin:1});
  add([[x-3.4,y-7,z+3.4],[x+3.4,y-7,z+3.4],[x+3.4,y+50,z+3.4],[x-3.4,y+50,z+3.4]],CUT,{pin:1});
  add([[x-3.4,y+50,z-3.4],[x+3.4,y+50,z-3.4],[x+3.4,y+50,z+3.4],[x-3.4,y+50,z+3.4]],CUT,{pin:1});
}
const L=[-0.40,0.78,0.48], L2=[0.55,-0.30,0.78];
let CUTSET=[],CUTKEY='#',PINDROP=1;
function draw(){
  const ck=CUTSET.join(',');
  if(ck!==CUTKEY){build(CUTSET);CUTKEY=ck;}
  g.fillStyle='#04060a';g.fillRect(0,0,W,H);
  const bg=g.createRadialGradient(CX-90,CY-60,60,CX-90,CY-60,860);
  bg.addColorStop(0,'rgba(44,74,96,0.50)');bg.addColorStop(1,'rgba(4,6,10,0)');
  g.fillStyle=bg;g.fillRect(0,0,W,H);
  const list=[];
  for(let i=0;i<BASE_N;i++) list.push(faces[i]);
  if(JAMTOOTH>=0){ for(let i=pinCount[JAMTOOTH];i<pinCount[JAMTOOTH]+3;i++) list.push(faces[i]); }
  const rs=list.map(function(f){
    const off=(f.tag&&f.tag.pin)?(1-PINDROP)*74:0;
    return {f:f,r:f.p.map(function(p){return rot(off?[p[0],p[1]+off,p[2]]:p);})};
  });
  rs.sort(function(a,b){
    const za=a.r.reduce(function(s,p){return s+p[2];},0)/a.r.length;
    const zb=b.r.reduce(function(s,p){return s+p[2];},0)/b.r.length;
    return za-zb;
  });
  rs.forEach(function(item){
    const f=item.f,r=item.r;
    if(r.length<3) return;
    const ux=r[1][0]-r[0][0],uy=r[1][1]-r[0][1],uz=r[1][2]-r[0][2];
    const vx=r[2][0]-r[0][0],vy=r[2][1]-r[0][1],vz=r[2][2]-r[0][2];
    let nx=uy*vz-uz*vy, ny=uz*vx-ux*vz, nz=ux*vy-uy*vx;
    const ln=Math.hypot(nx,ny,nz)||1; nx/=ln;ny/=ln;nz/=ln;
    let cxx=0,cyy=0,cz=0;
    r.forEach(function(p){cxx+=p[0];cyy+=p[1];cz+=p[2];});
    cxx/=r.length;cyy/=r.length;cz/=r.length;
    const vcx=-cxx,vcy=-cyy,vcz=DIST-cz;
    const facing=nx*vcx+ny*vcy+nz*vcz;
    if(facing<0){nx=-nx;ny=-ny;nz=-nz;}
    const vl=Math.hypot(vcx,vcy,vcz)||1;
    const fillT=Math.max(0,(nx*vcx+ny*vcy+nz*vcz)/vl);
    const d1=Math.max(0,nx*L[0]+ny*L[1]+nz*L[2]);
    const d2=Math.max(0,nx*L2[0]+ny*L2[1]+nz*L2[2]);
    const dif=Math.min(1,0.58*d1+0.34*d2+0.42*fillT);
    const hx=L[0],hy=L[1],hz=L[2]+1,hn=Math.hypot(hx,hy,hz);
    const spec=Math.pow(Math.max(0,(nx*hx+ny*hy+nz*hz)/hn),26);
    const lum=(0.27+0.73*dif)*DIM;
    let c=f.col, extra=0;
    if(f.tag&&f.tag.flute!==undefined&&f.tag.flute===LITFLUTE) c=[236,248,255];
    if(f.tag&&f.tag.tooth!==undefined&&f.tag.tooth===HITTOOTH) c=[255,214,168];
    const cr=Math.min(255,Math.round(c[0]*lum+255*spec*0.55*DIM));
    const cg=Math.min(255,Math.round(c[1]*lum+255*spec*0.55*DIM));
    const cb=Math.min(255,Math.round(c[2]*lum+255*spec*0.60*DIM));
    g.beginPath();
    const s0=proj(r[0]);g.moveTo(s0[0],s0[1]);
    for(let i=1;i<r.length;i++){const s=proj(r[i]);g.lineTo(s[0],s[1]);}
    g.closePath();
    g.fillStyle='rgb('+cr+','+cg+','+cb+')';g.fill();
    g.strokeStyle='rgba(8,12,16,0.55)';g.lineWidth=0.6;g.stroke();
  });
}
let LITFLUTE=-1;
document.getElementById('bloom').getContext('2d');
window.__key={draw:draw,set:function(o){
  if(o.turn!==undefined)TURN=o.turn; if(o.ghost!==undefined)GHOST=o.ghost;
  if(o.jam!==undefined)JAMTOOTH=o.jam; if(o.hit!==undefined)HITTOOTH=o.hit; if(o.cut!==undefined)CUTSET=o.cut;
  if(o.dim!==undefined)DIM=o.dim; if(o.pindrop!==undefined)PINDROP=o.pindrop; if(o.flute!==undefined)LITFLUTE=o.flute;
}};
})();
"""

JS2 = r"""
(function(){
const MONO='"IBM Plex Mono","DejaVu Sans Mono",monospace';
const SILK='"Silkscreen",monospace';
const HOT='#ffa23c', INK='rgba(169,203,226,';
const bloom=document.getElementById('bloom'),bg2=bloom.getContext('2d');
const MODE='__MODE__';
const Q=new URLSearchParams(location.search);
let FIXED=Q.has('t')?parseFloat(Q.get('t'))/1000:null;
const K=window.__key;
window.onerror=function(m,src,l){try{const c=document.getElementById('base').getContext('2d');c.fillStyle='#ff3636';c.font='16px monospace';c.fillText('ERR '+m+' @'+l,40,660);}catch(e){}};
let EV=window.EV||{events:[],t0:0,manifest:{},subject:'',session:'',ledger:{entries:0,ok:true},state:'running',pending:[]};
const TOOTH={'fs.read':0,'fs.write':1,'http.fetch':2,'mail.send':3,'exec.run':4};
const WORD={allow:'ALLOWED',deny:'JAMMED',ask:'HELD',approved:'SIGNED'};

function nowSec(){
  if(FIXED!==null) return FIXED;
  if(!EV.events.length) return 0;
  return Math.max(0,Date.now()/1000-EV.t0);
}
function ease(p){return 1-Math.pow(1-Math.max(0,Math.min(1,p)),3);}
function stateAt(now){
  const ev=EV.events;
  let turn=0,last=null,seq=0;
  for(let i=0;i<ev.length;i++){
    const e=ev[i]; if(e.t>now) break;
    last=e; seq=e.seq||seq;
    const p=ease((now-e.t)/0.5);
    if(e.kind==='allow'||e.kind==='approved') turn+=0.082*p;
    else if(e.kind==='ask') turn+=0.030*p;
    else if(e.kind==='deny'){
      const q=now-e.t;
      const hit=q<0.085?0.018*(q/0.085):0.018;
      const back=q>0.085?-0.030*Math.sin(Math.min(1,(q-0.085)/0.42)*Math.PI)*Math.exp(-2.0*Math.max(0,q-0.085)):0;
      turn+=hit+back;
    }
  }
  const since=last?now-last.t:99;
  let phase='idle';
  if(EV.state==='revoked') phase='revoked';
  else if(last&&last.kind==='ask'&&since<30) phase='hold';
  else if(last&&last.kind==='deny'&&since<1.9) phase='jam';
  else if(last&&(last.kind==='allow'||last.kind==='approved')&&since<0.9) phase='turn';
  return {turn:turn,last:last,phase:phase,since:since,seq:seq,now:now};
}
function counts(now){
  let a=0,d=0,h=0;
  EV.events.forEach(function(e){
    if(now!==undefined&&e.t>now)return;
    if(e.kind==='allow'||e.kind==='approved')a++;
    else if(e.kind==='deny')d++;
    else if(e.kind==='ask')h++;
  });
  return {a:a,d:d,h:h};
}
const ctx=document.getElementById('base').getContext('2d');
const DISP='"Nimbus Sans","Liberation Sans","DejaVu Sans",sans-serif';
function txt(str,x,y,o){
  o=o||{};
  ctx.font=(o.size||11)+'px '+(o.font||MONO);
  ctx.fillStyle=o.color||'rgba(214,234,247,.88)';
  const track=o.track||0;
  if(!track){ctx.textAlign=o.align||'left';ctx.fillText(str,x,y);return;}
  let w=0;const chars=String(str).split('');
  chars.forEach(function(c){w+=ctx.measureText(c).width+track;});
  w-=track;
  let cx=x;
  if(o.align==='right')cx=x-w; else if(o.align==='center')cx=x-w/2;
  ctx.textAlign='left';
  chars.forEach(function(c){ctx.fillText(c,cx,y);cx+=ctx.measureText(c).width+track;});
}
function wrapText(str,n){
  str=String(str||'').replace(/\s+/g,' ').trim();
  const out=[];let line='';
  str.split(' ').forEach(function(word){
    if(!line){line=word;return;}
    if((line+' '+word).length<=n){line+=' '+word;return;}
    out.push(line);line=word;
  });
  if(line)out.push(line);
  return out;
}
function cut(str,n){str=String(str||'');return str.length>n?str.slice(0,n-1)+'\u2026':str;}
function counts(now){
  let a=0,d=0,h=0;
  EV.events.forEach(function(e){
    if(now!==undefined&&e.t>now)return;
    if(e.kind==='allow'||e.kind==='approved')a++;
    else if(e.kind==='deny')d++;
    else if(e.kind==='ask')h++;
  });
  return {a:a,d:d,h:h};
}

/* the ledger as a thing you can see: one block per entry, each carrying the
   hash it was written with, newest at the right with the light on it. Drawn in
   the same materials as the key, on the same dark ground. */
function drawChain(c2,hashes,x0,y0,maxW,maxH){
  if(!hashes.length) return;
  c2.save();                     /* text alignment and fonts go back afterwards */
  const n=hashes.length;
  const baseW=Math.min(104,maxW/n-14), baseH=Math.min(74,maxH), baseD=baseW*0.34;
  const gap=Math.min(18,baseW*0.18);
  const scale=[]; let total=0;
  for(let i=0;i<n;i++){ scale.push(1-0.055*(n-1-i)); total+=baseW*scale[i]+(i?gap*scale[i]:0); }
  let x=x0+Math.max(0,(maxW-total)/2);
  const boxes=[];
  for(let i=0;i<n;i++){
    const w=baseW*scale[i], h=baseH*scale[i], d=baseD*scale[i];
    boxes.push({x:x,y:y0-h+Math.sin(i*0.9)*4,w:w,h:h,d:d,i:i});
    x+=w+(i<n-1?gap*scale[i]:0);
  }
  const last=boxes[n-1];
  const gl=c2.createRadialGradient(last.x+last.w/2,last.y+last.h+4,3,last.x+last.w/2,last.y+last.h+4,last.w*1.1);
  gl.addColorStop(0,'rgba(88,231,255,.15)');gl.addColorStop(1,'rgba(88,231,255,0)');
  c2.fillStyle=gl;c2.fillRect(last.x-70,last.y+last.h-14,last.w+140,36);
  boxes.forEach(function(b,idx){
    const x=b.x,y=b.y,w=b.w,h=b.h,d=b.d,i=b.i,dw=d*0.55,dh=d*0.34;
    const hot=(i===n-1), dim=0.58+0.42*(scale[i]-scale[0])/((1-scale[0])||1);
    if(i){
      const prev=boxes[idx-1], ly=y+h*0.46;
      c2.fillStyle='rgba(16,22,28,.95)';c2.fillRect(prev.x+prev.w,ly-4,(x-(prev.x+prev.w)),8);
      c2.fillStyle='rgba(150,178,198,'+(0.30*dim)+')';c2.fillRect(prev.x+prev.w,ly-4,(x-(prev.x+prev.w)),1);
    }
    c2.beginPath();c2.moveTo(x+w,y);c2.lineTo(x+w+dw,y-dh);c2.lineTo(x+w+dw,y-dh+h);c2.lineTo(x+w,y+h);c2.closePath();
    const sg=c2.createLinearGradient(x+w,y,x+w+dw,y-dh);
    sg.addColorStop(0,'rgba(20,27,34,'+dim+')');sg.addColorStop(1,'rgba(9,13,18,'+dim+')');
    c2.fillStyle=sg;c2.fill();
    c2.beginPath();c2.moveTo(x,y);c2.lineTo(x+dw,y-dh);c2.lineTo(x+w+dw,y-dh);c2.lineTo(x+w,y);c2.closePath();
    const tg=c2.createLinearGradient(x,y-dh,x+w,y);
    tg.addColorStop(0,'rgba(146,166,182,'+(0.85*dim)+')');
    tg.addColorStop(0.5,'rgba(96,112,126,'+(0.9*dim)+')');
    tg.addColorStop(1,'rgba(58,70,80,'+(0.95*dim)+')');
    c2.fillStyle=tg;c2.fill();
    const fg=c2.createLinearGradient(x,y,x,y+h);
    fg.addColorStop(0,'rgba(46,56,66,'+dim+')');
    fg.addColorStop(0.42,'rgba(30,38,46,'+dim+')');
    fg.addColorStop(1,'rgba(14,19,25,'+dim+')');
    c2.fillStyle=fg;c2.fillRect(x,y,w,h);
    c2.fillStyle='rgba(214,236,250,'+(0.34*dim)+')';c2.fillRect(x,y,w,1);
    c2.strokeStyle='rgba(150,178,198,'+(0.13*dim)+')';c2.lineWidth=1;c2.strokeRect(x+0.5,y+0.5,w-1,h-1);
    if(hot){
      c2.strokeStyle='rgba(88,231,255,.7)';
      c2.beginPath();c2.moveTo(x,y+h);c2.lineTo(x,y);c2.lineTo(x+dw,y-dh);c2.lineTo(x+w+dw,y-dh);c2.stroke();
      c2.strokeRect(x+0.5,y+0.5,w-1,h-1);
    }
    c2.textAlign='center';
    c2.font=Math.max(7,Math.round(10*scale[i]))+'px '+MONO;
    c2.fillStyle=hot?'#9AF4FF':'rgba(196,220,236,'+(0.66*dim)+')';
    c2.fillText(hashes[i],x+w/2,y+h-10);
    c2.font=Math.max(6,Math.round(7*scale[i]))+'px '+MONO;
    c2.fillStyle='rgba(169,203,226,'+(0.38*dim)+')';
    c2.fillText('#'+(i+1),x+w/2,y+h-24);
  });
  c2.restore();
}

/* the token: minted for one call, spent when the turn is signed, and it
   cannot come back. Drawn on the same ground as the key, at the decision. */
function drawToken(c2,x,y,r,mode){
  c2.save();
  const rx=r, ry=r*0.70;
  const spent=(mode==='spent'), live=(mode==='minted');
  const dim=spent?0.55:1;
  c2.translate(x,y);
  /* the face */
  const fg=c2.createLinearGradient(0,-ry,0,ry);
  fg.addColorStop(0,'rgba(74,86,97,'+dim+')');
  fg.addColorStop(0.45,'rgba(40,50,59,'+dim+')');
  fg.addColorStop(1,'rgba(18,24,30,'+dim+')');
  c2.beginPath();c2.ellipse(0,0,rx,ry,0,0,Math.PI*2);c2.fillStyle=fg;c2.fill();
  /* rim and a fine inner bevel */
  c2.lineWidth=2;c2.strokeStyle=live?'rgba(88,231,255,.55)':'rgba(190,215,235,'+(0.30*dim)+')';
  c2.beginPath();c2.ellipse(0,0,rx,ry,0,0,Math.PI*2);c2.stroke();
  c2.lineWidth=1;c2.strokeStyle='rgba(214,236,250,'+(0.22*dim)+')';
  c2.beginPath();c2.ellipse(0,-1,rx*0.80,ry*0.78,0,0,Math.PI*2);c2.stroke();
  /* the punched notch on the rim */
  c2.fillStyle='rgba(6,10,14,.85)';
  c2.beginPath();c2.arc(0,-ry+1,r*0.10,0,Math.PI*2);c2.fill();
  /* the stamped code on the face */
  c2.strokeStyle=spent?'rgba(150,170,185,.30)':'rgba(206,228,242,.55)';
  c2.lineWidth=2;
  for(let i=0;i<3;i++){
    const w=rx*0.46-i*r*0.06;
    c2.beginPath();c2.moveTo(-w,-6+i*10);c2.lineTo(w,-6+i*10);c2.stroke();
  }
  if(spent){
    /* one crack, and the light gone out of it */
    c2.strokeStyle='rgba(255,162,60,.75)';c2.lineWidth=1.4;
    c2.beginPath();c2.moveTo(-rx*0.45,-ry*0.45);c2.lineTo(-rx*0.05,0);c2.lineTo(rx*0.22,ry*0.12);
    c2.lineTo(rx*0.5,ry*0.5);c2.stroke();
  }else if(live){
    const gl=c2.createRadialGradient(0,0,r*0.2,0,0,r*1.6);
    gl.addColorStop(0,'rgba(88,231,255,.16)');gl.addColorStop(1,'rgba(88,231,255,0)');
    c2.fillStyle=gl;c2.beginPath();c2.ellipse(0,0,r*1.6,r*1.2,0,0,Math.PI*2);c2.fill();
  }
  c2.restore();
}
/* the boundary: the plane every side effect has to cross. It stands open
   while the ledger is turning, and it is shut the moment a call needs a
   person. Nothing crosses it while a call is still waiting. */
function drawGate(c2,x,y,hw,mode){
  c2.save();
  const open=(mode==='open'), sealed=(mode==='sealed');
  const dw=13, dh=7, pw=11, H=88, Hs=H-13;
  const x1=x-hw, oL=x-hw+pw, oR=x+hw-pw;
  /* the ground it stands on */
  const sh=c2.createRadialGradient(x,y+3,3,x,y+3,hw*1.4);
  sh.addColorStop(0,'rgba(0,0,0,.6)');sh.addColorStop(1,'rgba(0,0,0,0)');
  c2.fillStyle=sh;
  c2.beginPath();c2.ellipse(x,y+3,hw*1.45,15,0,0,Math.PI*2);c2.fill();
  /* the threshold: the line itself */
  c2.beginPath();c2.moveTo(oL,y-5);c2.lineTo(oL+dw,y-5-dh);c2.lineTo(oR+dw,y-5-dh);c2.lineTo(oR,y-5);c2.closePath();
  c2.fillStyle='rgba(58,70,80,.85)';c2.fill();
  const tg=c2.createLinearGradient(0,y-5,0,y);
  tg.addColorStop(0,'rgba(40,50,59,1)');tg.addColorStop(1,'rgba(14,19,25,1)');
  c2.fillStyle=tg;c2.fillRect(oL,y-5,oR-oL,5);
  if(open){
    const lg=c2.createLinearGradient(0,y-6,0,y+1);
    lg.addColorStop(0,'rgba(88,231,255,.75)');lg.addColorStop(1,'rgba(88,231,255,.06)');
    c2.fillStyle=lg;c2.fillRect(oL,y-6,oR-oL,2);
    const shaft=c2.createLinearGradient(0,y-6,0,y-6-Hs*0.8);
    shaft.addColorStop(0,'rgba(88,231,255,.10)');shaft.addColorStop(1,'rgba(88,231,255,0)');
    c2.fillStyle=shaft;c2.fillRect(oL,y-6-Hs*0.8,oR-oL,Hs*0.8);
  }
  /* the shutter, lifted when the way is clear */
  const lift=open?Hs-5:0;
  c2.save();
  c2.beginPath();c2.rect(oL,y-5-Hs,oR-oL,Hs);c2.clip();
  const sg=c2.createLinearGradient(oL,0,oR,0);
  sg.addColorStop(0,'rgba(60,72,82,.95)');sg.addColorStop(.5,'rgba(34,43,51,.98)');sg.addColorStop(1,'rgba(18,24,30,.98)');
  c2.fillStyle=sg;c2.fillRect(oL,y-5-Hs-lift,oR-oL,Hs);
  c2.strokeStyle='rgba(150,178,198,.16)';c2.lineWidth=1;
  for(let i=1;i<7;i++){
    const ly=y-5-Hs-lift+i*(Hs/7);
    c2.beginPath();c2.moveTo(oL,ly+.5);c2.lineTo(oR,ly+.5);c2.stroke();
  }
  if(sealed){
    c2.strokeStyle='rgba(255,162,60,.85)';c2.lineWidth=1.6;
    c2.beginPath();c2.moveTo(oL,y-6-lift);c2.lineTo(oR,y-6-lift);c2.stroke();
    const ag=c2.createLinearGradient(0,y-6,0,y-30);
    ag.addColorStop(0,'rgba(255,162,60,.14)');ag.addColorStop(1,'rgba(255,162,60,0)');
    c2.fillStyle=ag;c2.fillRect(oL,y-30,oR-oL,24);
  }
  c2.restore();
  /* the two posts, in the key's steel */
  function post(px){
    const fg=c2.createLinearGradient(px,0,px+pw,0);
    fg.addColorStop(0,'rgba(126,146,162,.95)');fg.addColorStop(.45,'rgba(74,88,99,1)');fg.addColorStop(1,'rgba(30,38,46,1)');
    c2.fillStyle=fg;c2.fillRect(px,y-H,pw,H);
    c2.beginPath();c2.moveTo(px,y-H);c2.lineTo(px+dw,y-H-dh);c2.lineTo(px+pw+dw,y-H-dh);c2.lineTo(px+pw,y-H);c2.closePath();
    const t=c2.createLinearGradient(px,y-H-dh,px+pw,y-H);
    t.addColorStop(0,'rgba(178,196,210,.9)');t.addColorStop(1,'rgba(96,112,126,.95)');
    c2.fillStyle=t;c2.fill();
    c2.beginPath();c2.moveTo(px+pw,y-H);c2.lineTo(px+pw+dw,y-H-dh);c2.lineTo(px+pw+dw,y-dh);c2.lineTo(px+pw,y);c2.closePath();
    c2.fillStyle='rgba(12,17,22,.92)';c2.fill();
    c2.strokeStyle='rgba(214,236,250,.20)';c2.lineWidth=1;
    c2.beginPath();c2.moveTo(px+.5,y);c2.lineTo(px+.5,y-H);c2.stroke();
  }
  post(x1);post(oR);
  /* the lintel the shutter rides behind */
  c2.fillStyle='rgba(46,56,66,1)';c2.fillRect(oL,y-H,oR-oL,9);
  c2.beginPath();c2.moveTo(oL,y-H);c2.lineTo(oL+dw,y-H-dh);c2.lineTo(oR+dw,y-H-dh);c2.lineTo(oR,y-H);c2.closePath();
  const lt=c2.createLinearGradient(oL,y-H-dh,oR,y-H);
  lt.addColorStop(0,'rgba(150,168,182,.9)');lt.addColorStop(1,'rgba(84,98,110,.9)');
  c2.fillStyle=lt;c2.fill();
  c2.strokeStyle=open?'rgba(88,231,255,.45)':'rgba(150,178,198,.22)';
  c2.lineWidth=1;c2.strokeRect(oL+.5,y-H+.5,oR-oL-1,8);
  c2.restore();
}
/* the classifier: a lens over the call, with the read the adapted model gave
   it. It sweeps while a call is in front of it and rests when the console is
   quiet. A read it did not get is never invented. */
function drawClassifier(c2,x,y,rx,ry,st){
  c2.save();
  const live=!!st.live, t=st.t||0, tier=st.tier||'';
  const col = tier==='high'?'rgba(255,162,60,':(tier==='elevated'?'rgba(88,231,255,':'rgba(196,216,232,');
  const sh=c2.createRadialGradient(x,y+ry+9,4,x,y+ry+9,rx*1.2);
  sh.addColorStop(0,'rgba(0,0,0,.5)');sh.addColorStop(1,'rgba(0,0,0,0)');
  c2.fillStyle=sh;c2.beginPath();c2.ellipse(x,y+ry+9,rx*1.2,11,0,0,Math.PI*2);c2.fill();
  /* the mount: a stem and a base plate */
  const stg=c2.createLinearGradient(x-5,0,x+5,0);
  stg.addColorStop(0,'rgba(96,112,126,.95)');stg.addColorStop(1,'rgba(26,33,40,.95)');
  c2.fillStyle=stg;c2.fillRect(x-5,y+ry-10,10,18);
  c2.beginPath();c2.moveTo(x-24,y+ry+7);c2.lineTo(x+24,y+ry+7);c2.lineTo(x+18,y+ry+13);c2.lineTo(x-18,y+ry+13);c2.closePath();
  const bsg=c2.createLinearGradient(x-24,y+ry+7,x+24,y+ry+13);
  bsg.addColorStop(0,'rgba(120,138,152,.95)');bsg.addColorStop(1,'rgba(30,38,46,.95)');
  c2.fillStyle=bsg;c2.fill();
  /* the ring, in the key's steel */
  c2.beginPath();
  c2.ellipse(x,y,rx,ry,0,0,Math.PI*2);
  c2.ellipse(x,y,rx*0.66,ry*0.64,0,0,Math.PI*2,true);
  const rg=c2.createLinearGradient(x-rx,y-ry,x+rx,y+ry);
  rg.addColorStop(0,'rgba(178,196,210,.95)');
  rg.addColorStop(.45,'rgba(96,112,126,1)');
  rg.addColorStop(.55,'rgba(52,62,72,1)');
  rg.addColorStop(1,'rgba(26,33,40,1)');
  c2.fillStyle=rg;c2.fill('evenodd');
  /* the glass */
  c2.beginPath();c2.ellipse(x,y,rx*0.66,ry*0.64,0,0,Math.PI*2);
  const gg=c2.createLinearGradient(x,y-ry*0.64,x,y+ry*0.64);
  gg.addColorStop(0,'rgba(10,15,20,.96)');gg.addColorStop(1,'rgba(6,10,14,.99)');
  c2.fillStyle=gg;c2.fill();
  /* the sweep */
  c2.save();
  c2.beginPath();c2.ellipse(x,y,rx*0.64,ry*0.62,0,0,Math.PI*2);c2.clip();
  const ph=live?((t*0.5)%1):((t*0.16)%1);
  const sy=y-ry*0.62+ph*ry*1.24;
  const sg=c2.createLinearGradient(0,sy-9,0,sy+9);
  sg.addColorStop(0,col+'0)');sg.addColorStop(.5,col+(live?'.38':'.16')+')');sg.addColorStop(1,col+'0)');
  c2.fillStyle=sg;c2.fillRect(x-rx*0.7,sy-9,rx*1.4,18);
  c2.restore();
  /* the shadow the rim casts into the glass */
  c2.save();
  c2.beginPath();c2.ellipse(x,y,rx*0.64,ry*0.62,0,0,Math.PI*2);c2.clip();
  const isg=c2.createLinearGradient(0,y-ry*0.62,0,y+ry*0.1);
  isg.addColorStop(0,'rgba(0,0,0,.55)');isg.addColorStop(1,'rgba(0,0,0,0)');
  c2.fillStyle=isg;c2.fillRect(x-rx,y-ry*0.7,rx*2,ry*0.85);
  c2.restore();
  /* the blades */
  c2.strokeStyle='rgba(150,178,198,.26)';c2.lineWidth=1;
  for(let i=0;i<6;i++){
    const a=i*Math.PI/3+0.26;
    c2.beginPath();
    c2.moveTo(x+Math.cos(a)*rx*0.24,y+Math.sin(a)*ry*0.24);
    c2.lineTo(x+Math.cos(a)*rx*0.62,y+Math.sin(a)*ry*0.60);
    c2.stroke();
  }
  /* the rim */
  c2.strokeStyle=live?(col+'.5)'):'rgba(150,178,198,.30)';
  c2.lineWidth=1.4;
  c2.beginPath();c2.ellipse(x,y,rx*0.66,ry*0.64,0,0,Math.PI*2);c2.stroke();
  c2.strokeStyle='rgba(214,236,250,.20)';c2.lineWidth=1;
  c2.beginPath();c2.ellipse(x,y,rx,ry,0,0,Math.PI*2);c2.stroke();
  c2.restore();
}
function paint(s){
  const c=counts(s.now);
  const K1='rgba(150,180,200,.52)', K2='rgba(214,234,247,.90)', K3='rgba(138,166,186,.42)';
  txt('FAILSAFE',64,66,{size:9,track:3.6,color:K1});
  ctx.save();ctx.strokeStyle='rgba(150,225,255,.16)';ctx.lineWidth=1;
  ctx.beginPath();ctx.moveTo(64,80);ctx.lineTo(760,80);ctx.stroke();ctx.restore();
  txt('THE KEY',64,104,{size:17,track:6.5,color:'rgba(232,244,252,.95)'});
  const st=EV.state==='revoked'?'REVOKED':(s.phase==='hold'?'HELD':(s.phase==='jam'?'JAMMED':'ARMED'));
  txt(st,64,132,{size:9,track:4,color:st==='ARMED'?K1:'#ffa23c'});

  const l=EV.ledger||{entries:0,ok:true};
  txt('LEDGER '+l.entries+' FRAMES \u00b7 '+(l.ok?'CHAIN INTACT':'CHAIN BROKEN'),1536,60,{size:9,track:2.6,color:K1,align:'right'});
  txt('ALLOWED',1290,84,{size:9,track:2.6,color:K1,align:'right'});
  txt('JAMMED',1408,84,{size:9,track:2.6,color:K1,align:'right'});
  txt('HELD',1536,84,{size:9,track:2.6,color:K1,align:'right'});
  txt(String(c.a),1290,118,{size:26,font:SILK,color:K2,align:'right'});
  txt(String(c.d),1408,118,{size:26,font:SILK,color:'#ffa23c',align:'right'});
  txt(String(c.h),1536,118,{size:26,font:SILK,color:K2,align:'right'});

  // the token for this call: minted while it waits, spent once it is signed
  const tokEv=s.last;
  const tokSpent=tokEv && (tokEv.kind==='approved'||tokEv.kind==='deny') && s.since<6;
  if(tokEv && (tokEv.kind==='ask'||tokSpent)){
    const spent=!!tokSpent;
    try{
      drawToken(ctx,1384,268,52,spent?'spent':'minted');
      txt(spent?'SPENT':'MINTED',1384,352,{size:8,track:3,color:spent?'rgba(255,162,60,.8)':'rgba(88,231,255,.85)',align:'center'});
      txt('ONE CALL',1384,368,{size:7,track:2.6,color:'rgba(169,203,226,.45)',align:'center'});
    }catch(err){}
  }

  // the boundary the effect crosses, and whether it is standing open
  const gKind=(s.last&&s.last.kind)||'';
  const crossed=(EV.events||[]).filter(function(v){return v.kind==='allow'||v.kind==='approved';}).length;
  const gMode=(gKind==='ask')?'held':(gKind==='deny'?'sealed':(gKind?'open':'held'));
  try{
    drawGate(ctx,1400,560,110,gMode);
    txt('THE BOUNDARY',1400,432,{size:8,track:3,color:K1,align:'center'});
    txt(gMode==='open'?'OPEN':(gMode==='sealed'?'JAMMED':'HELD'),1400,594,{size:9,track:3,
        color:gMode==='open'?'rgba(88,231,255,.85)':(gMode==='sealed'?'rgba(255,162,60,.85)':'rgba(196,216,232,.62)'),align:'center'});
    txt(crossed+' CROSSED',1400,610,{size:7,track:2.4,color:'rgba(169,203,226,.45)',align:'center'});
  }catch(err){ /* the console must never break over the gate */ }

  // the ledger chain, one block per entry, newest on the right
  const evs=(EV.events||[]).slice(-8);
  const hashes=evs.map(function(e){ return (e.hash||'').slice(0,4) || ('000'+String(e.seq||0)).slice(-4); });
  try{ drawChain(ctx,hashes,560,930,976,96); }catch(e){ /* the console must never break over the chain */ }

  txt('LAST DECISION',64,404,{size:9,track:3.4,color:K1});
  const e=s.last;
  if(e){
    txt(String(e.tool||'').toUpperCase(),64,434,{size:12,track:1.6,color:'rgba(226,242,252,.94)'});
    txt(cut(e.target||'',46),64,456,{size:11,color:'rgba(170,198,218,.78)'});
    const w=({allow:'ALLOWED',deny:'JAMMED',ask:'HELD',approved:'SIGNED',revoke:'WITHDRAWN',refused:'REFUSED'})[e.kind]||String(e.kind).toUpperCase();
    txt(w,64,492,{size:19,track:5,color:e.kind==='deny'?'#ffa23c':'rgba(210,232,246,.9)'});
    txt(String(e.rule||'').toUpperCase(),64,514,{size:9.5,track:2.4,color:K1});
  }
  txt('SUBJECT '+String(EV.subject||'').toUpperCase()+' \u00b7 SESSION '+String(EV.session||'').toUpperCase(),64,942,{size:9,track:2.2,color:K1});
  txt('MANIFEST '+(EV.manifest&&EV.manifest.sha256?EV.manifest.sha256.slice(0,44)+'\u2026':''),64,960,{size:9,track:1.6,color:K3});

  const total=Math.max(24,(l.entries)||0);
  ctx.fillStyle='rgba(169,203,226,.12)';
  ctx.fillRect(64,986,1472,1);
  EV.events.forEach(function(ev){
    const x=64+(ev.seq||0)/total*1472;
    ctx.fillStyle=ev.kind==='deny'?'#ffa23c':'rgba(190,216,234,'+(ev===s.last?0.95:0.38)+')';
    ctx.fillRect(x,982,1.4,9);
  });

  let pend=(MODE==='live'&&EV.pending&&EV.pending.length)?EV.pending[0]:null;
  if(!pend&&s.phase==='hold'&&s.last&&s.last.kind==='ask'){
    pend={tool:s.last.tool,args:{to:s.last.target},expires_in_s:Math.max(0,120-s.since),request_id:'waiting'};
  }
  // the classifier's read of the call in front of it
  const read=(pend&&((pend.advisory||{}).learned||null))||null;
  try{
    const tier=(read&&read.tier)||'';
    drawClassifier(ctx,1400,700,64,42,{live:!!pend,tier:tier,t:s.now});
    txt('THE CLASSIFIER',1400,646,{size:8,track:3,color:K1,align:'center'});
    if(read&&tier){
      const cat=String(read.category||'').toUpperCase();
      txt(cat?cut(cat,24):'NO LABEL',1400,768,{size:9,track:2,align:'center',
          color:tier==='high'?'rgba(255,162,60,.9)':'rgba(214,234,247,.85)'});
      const ms=(read.ms!==undefined&&read.ms!==null)?(' \u00b7 '+Math.round(read.ms)+' MS'):'';
      txt(tier.toUpperCase()+ms,1400,784,{size:7,track:2.4,align:'center',
          color:tier==='high'?'rgba(255,162,60,.7)':'rgba(169,203,226,.5)'});
    }else if(pend){
      txt('NO READ YET',1400,768,{size:8,track:2.4,color:'rgba(169,203,226,.45)',align:'center'});
    }else{
      txt('IDLE',1400,768,{size:8,track:2.4,color:'rgba(169,203,226,.35)',align:'center'});
    }
  }catch(err){ /* the console must never break over the classifier */ }

  const revoked=(EV.state==='revoked');
  if(REVARM&&s.now>REVARM)REVARM=0;
  ctx.strokeStyle=REVARM?'#ffa23c':'rgba(169,203,226,.26)';ctx.lineWidth=1;
  ctx.strokeRect(1300.5,148.5,232,30);
  txt(revoked?'KEY WITHDRAWN':(REVARM?'WITHDRAW THE KEY? TAP AGAIN':'WITHDRAW THE KEY'),1416,168,
      {size:9,track:2.2,align:'center',color:revoked?'rgba(120,140,155,.75)':(REVARM?'#ffa23c':'rgba(196,216,232,.62)')});
  const show=!!(pend&&s.phase==='hold');
  const b1=document.getElementById('b-deny'),b2=document.getElementById('b-ok');
  if(b1&&b2){b1.style.display=show?'block':'none';b2.style.display=show?'block':'none';}
  if(show){
    const a=pend.args||{};
    const tgt=a.to||a.path||a.url||a.cmd||'';
    ctx.fillStyle='rgba(169,203,226,.30)';
    ctx.fillRect(68,628,240,1);
    txt('A CALL IS WAITING FOR YOU',68,650,{size:9,track:3,color:K1});
    txt(cut(String(pend.tool||'').toUpperCase()+' \u2192 '+tgt,34),68,676,{size:12,color:'rgba(232,244,252,.95)'});
    txt('\u201c'+cut(a.subject||'',26)+'\u201d',68,696,{size:10,color:'rgba(170,198,218,.7)'});
    txt(Math.round(pend.expires_in_s)+' s left',68,710,{size:10,color:'rgba(170,198,218,.55)'});
    ctx.strokeStyle='rgba(169,203,226,.42)';ctx.lineWidth=1;
    ctx.strokeRect(68.5,716.5,96,34);
    txt('REFUSE',116,738,{size:9,track:2.6,color:'rgba(214,234,247,.9)',align:'center'});
    ctx.strokeStyle='#ffa23c';
    ctx.strokeRect(176.5,716.5,116,34);
    txt('SIGN THE TURN',234,738,{size:9,track:1.4,color:'#ffa23c',align:'center'});
    // the briefing the person holding the button actually reads, written by Prune
    const brief=(((pend.advisory||{}).brief||{}).text||'').trim();
    if(brief){
      ctx.fillStyle='rgba(169,203,226,.22)';
      ctx.fillRect(68,758,344,1);
      txt('THE BRIEFING A PERSON READS',68,776,{size:8,track:2.4,color:K1});
      // the whole brief if it fits, and if it cannot, a full stop rather than a
      // sentence cut in half: this is the text a person reads before deciding
      let lines=wrapText(brief,54);
      if(lines.length>8){
        const joined=lines.slice(0,8).join(' ');
        const stop=Math.max(joined.lastIndexOf('. '),joined.lastIndexOf('.'));
        if(stop>60){
          lines=wrapText(joined.slice(0,stop+1),54);
        }else{
          lines=lines.slice(0,8);lines[7]=cut(lines[7],51);
        }
      }
      lines.forEach(function(line,i){
        txt(line,68,794+i*14,{size:10,color:'rgba(198,220,236,.86)'});
      });
      // the receipt Prune signed for the call that wrote this briefing, so the
      // person deciding can see the words were bought and by whom
      const rc=(pend.advisory||{}).brief||{};
      if(rc.receipt){
        const cst=(typeof rc.cost==='number')?('$'+rc.cost.toFixed(6)):'';
        txt('PRUNE RECEIPT '+String(rc.receipt).slice(0,26)+'\u2026 '+(rc.model||'')+' '+cst,
            68,794+lines.length*14+6,{size:8,track:.6,color:'rgba(143,233,255,.62)'});
      }
    }
  }
}
function cutTeeth(now){
  const out=[];
  EV.events.forEach(function(e){
    if(e.kind!=='deny'||e.t>now-1.5)return;
    const ti=TOOTH[e.tool];
    if(ti!==undefined&&out.indexOf(ti)<0)out.push(ti);
  });
  return out;
}
function drawAt(now){
  const s=stateAt(now);
  const tooth=s.last?TOOTH[s.last.tool]:undefined;
  K.set({
    turn:s.turn,
    ghost:0.075,
    jam:(s.phase==='jam'&&tooth!==undefined)?tooth:-1,
    hit:(s.phase==='jam'&&tooth!==undefined)?tooth:((s.phase==='turn'&&tooth!==undefined)?tooth:-1),
    dim:EV.state==='revoked'?0.45:1,
    flute:(EV.ledger&&EV.ledger.entries)?(EV.ledger.entries-1)%24:-1,
    cut:cutTeeth(now),
    pindrop:(s.phase==='jam')?Math.min(1,Math.max(0,(s.since-0.02)/0.13)):1
  });
  K.draw();
  bg2.clearRect(0,0,1600,1000);
  bg2.drawImage(document.getElementById('base'),0,0);
  paint(s);
}
function frame(){
  if(MODE==='replay'&&EV.events.length){
    const last=EV.events[EV.events.length-1].t;
    if(nowSec()>last+3.4){ EV.t0=Date.now()/1000; }
  }
  drawAt(nowSec());
  if(FIXED===null) requestAnimationFrame(frame);
}
async function capture(){
  const n=parseInt(Q.get('n')||'0',10), fps=parseFloat(Q.get('fps')||'15');
  const base=document.getElementById('base');
  try{
    for(let i=0;i<n;i++){
      drawAt(i/fps);
      const blob=await new Promise(function(r){base.toBlob(r,'image/png');});
      const rep=await fetch('/capture?i='+i,{method:'POST',body:blob});
      if(!rep.ok) throw new Error('post '+i+' '+rep.status);
    }
    document.title='captured '+n;
    await fetch('/captured',{method:'POST',body:''});
  }catch(err){
    ctx.fillStyle='#ff3636';ctx.font='14px '+MONO;
    ctx.fillText('CAPTURE FAILED: '+err,40,700);
    document.title='failed';
  }
}
async function poll(){
  try{
    const r=await fetch('/api/state',{cache:'no-store'});
    const d=await r.json();
    EV=d;
    if(!EV.t0&&EV.events.length) EV.t0=EV.events[0].at;
  }catch(err){}
}
async function act(path){
  if(MODE!=='live')return;
  const pend=(EV.pending||[])[0]; if(!pend)return;
  try{
    await fetch(path,{method:'POST',headers:{'content-type':'application/json'},
      body:JSON.stringify({request_id:pend.request_id})});
  }catch(err){}
  setTimeout(poll,120);
}
let REVARM=0;
document.getElementById('b-rev').addEventListener('click',function(){
  if(MODE!=='live'||EV.state==='revoked')return;
  const t=Date.now()/1000;
  if(!REVARM||t>REVARM){REVARM=t+4;return;}
  REVARM=0;
  fetch('/api/revoke',{method:'POST',headers:{'content-type':'application/json'},
    body:JSON.stringify({reason:'the operator withdrew the key'})}).then(function(){setTimeout(poll,150);}).catch(function(){});
});
document.getElementById('b-ok').addEventListener('click',function(){act('/api/approve');});
document.getElementById('b-deny').addEventListener('click',function(){act('/api/deny');});
if(MODE==='live'){ poll(); setInterval(poll,220); }
if(Q.has('capture')){ capture(); } else { frame(); }
})();
"""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Failsafe \u00b7 the key</title>
<link rel="icon" type="image/png" sizes="32x32" href="/site/assets/favicon-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/site/assets/favicon-16.png">
<link rel="apple-touch-icon" sizes="180x180" href="/site/assets/apple-touch-icon-180.png">
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>
/* the key console is a 1600x1000 drawing; a phone gets the record view instead,
   which is the same state as readable text with the same two buttons */
if(window.matchMedia('(max-width:700px)').matches&&!/canvas=1/.test(location.search)){
  location.replace('/v2');
}
</script>
<style>__CSS__</style></head>
<body><main id="stage">__BODY__</main>
<script>__EV__</script>
<script>__JS__</script>
<script>__JS2__</script>
</body></html>"""


def page_html(css, body, ev, mode):
    if "__ABOUT__" in body:
        try:
            from .site import console_copy
            body = body.replace("__ABOUT__", console_copy.overlay_html())
        except Exception:
            body = body.replace("__ABOUT__", "")
    return _page_html(css, body, ev, mode)


def _page_html(css, body, ev, mode):
    from .pointerlight import inject
    return inject(PAGE.replace("__CSS__", css)
                .replace("__BODY__", body)
                .replace("__EV__", "window.EV=%s;" % json.dumps(ev))
                .replace("__JS__", JS.replace("__MODE__", mode))
                .replace("__JS2__", JS2.replace("__MODE__", mode)))


def _target_of(args):
    for key in ("path", "url", "to", "cmd"):
        if key in args:
            return str(args[key])
    return ""


class LedgerTail:
    """Follows the monitor's ledger and turns entries into key events."""

    def __init__(self, path):
        self.path = path
        self.offset = 0
        self.events = []
        self.t0 = None
        self.state = "running"

    def read(self):
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return self.events
        if size < self.offset:
            self.offset = 0
        if size == self.offset:
            return self.events
        with open(self.path, "r", encoding="utf-8") as fh:
            fh.seek(self.offset)
            chunk = fh.read()
            self.offset = fh.tell()
        for line in chunk.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            kind = entry.get("kind")
            body = entry.get("payload") or {}
            now = time.time()
            if kind == "decision":
                verdict = body.get("decision")
                rule = body.get("rule") or ""
                event_kind = {"allow": "allow", "deny": "deny", "ask": "ask"}.get(verdict, verdict or "")
                if rule == "effects.consent.approved":
                    event_kind = "approved"
                self._add(now, {
                    "kind": event_kind,
                    "tool": body.get("tool") or "",
                    "target": _target_of(body.get("args") or {}),
                    "rule": rule,
                    "seq": entry.get("seq"),
                })
            elif kind == "revocation":
                self.state = "revoked"
                self._add(now, {"kind": "revoke", "tool": "revocation", "target": body.get("reason") or "", "rule": "supervisor.revoked", "seq": entry.get("seq")})
            elif kind == "approval.refused":
                self._add(now, {"kind": "refused", "tool": body.get("tool") or "", "target": "the operator refused this call", "rule": "effects.consent", "seq": entry.get("seq")})
        return self.events

    def _add(self, now, event):
        if self.t0 is None:
            self.t0 = now
        event["at"] = round(now, 3)
        event["t"] = round(now - self.t0, 3)
        self.events.append(event)


class KeyServer:
    def __init__(self, socket_path=None, ledger_path=None, manifest_path=None,
                 operator_key=None, operator_key_id="fk-operator-1", replay=None, port=8770,
                 capture_dir=None, host="127.0.0.1", auth=None):
        self.capture_dir = capture_dir
        self.captured = 0
        if capture_dir:
            os.makedirs(capture_dir, exist_ok=True)
        self.socket_path = socket_path
        self.host = host
        self.auth = auth
        self.demo = None
        # one bench run at a time: each run starts seventeen short-lived stacks
        self.bench_lock = threading.Lock()
        self.bench_last = None
        self.manifest_path = manifest_path
        self.ledger_path = ledger_path
        self.operator_key = operator_key
        # the public playground: one call, two opinions, metered
        self.playground = None
        if manifest_path and operator_key:
            try:
                self.playground = Playground(manifest_path, operator_key)
            except OSError:
                self.playground = None
        self.operator_key_id = operator_key_id
        self.replay = replay
        self.tail = LedgerTail(ledger_path) if ledger_path else None
        self.replay_data = None
        if replay:
            with open(replay, "r", encoding="utf-8") as fh:
                self.replay_data = json.load(fh)
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _send(self, body, ctype="application/json; charset=utf-8", code=200):
                data = body.encode("utf-8") if isinstance(body, str) else body
                self.send_response(code)
                self.send_header("content-type", ctype)
                self.send_header("content-length", str(len(data)))
                self.send_header("cache-control", "no-store")
                # the console is a security surface, so it carries the headers a
                # scanner looks for: no framing, no sniffing, no referrer leaks,
                # and a policy that allows only what the page actually uses
                self.send_header("x-frame-options", "DENY")
                self.send_header("x-content-type-options", "nosniff")
                self.send_header("referrer-policy", "no-referrer")
                self.send_header("strict-transport-security", "max-age=63072000; includeSubDomains")
                # the voice page is the one surface that asks for a microphone, and the
                # one that plays the verdict back from a data: URL; everything else keeps
                # the policy a scanner expects
                voice_path = self.path.split("?")[0].startswith("/voice")
                self.send_header("permissions-policy", "geolocation=(), camera=(), microphone=%s"
                                 % ("(self)" if voice_path else "()"))
                self.send_header("content-security-policy",
                                 "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                 "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                 "media-src 'self' data:; connect-src 'self'; "
                                 "frame-ancestors 'none'; base-uri 'none'")
                self.end_headers()
                self.wfile.write(data)

            def _authorized(self):
                """HTTP basic auth, for a console that is reachable from outside."""
                if not outer.auth:
                    return True
                header = self.headers.get("authorization") or ""
                if not header.lower().startswith("basic "):
                    return False
                try:
                    raw = base64.b64decode(header.split(None, 1)[1]).decode("utf-8", "replace")
                except Exception:
                    return False
                return raw == outer.auth

            def _gate(self):
                # the story is public, the console is not: a scanner and a visitor
                # can both read the landing page, and neither can touch the monitor
                path_only = self.path.split("?")[0]
                if path_only in ("/", "/health", "/favicon.ico", "/demo.mp4", "/play", "/api/classify", "/graph",
                                 "/demo", "/demo/record", "/api/demo/state", "/api/demo/act", "/api/bench/run",
                                 "/voice", "/voice/command", "/api/voice", "/api/claim", "/robots.txt") \
                        or path_only.startswith("/site/"):
                    return False
                if self._authorized():
                    return False
                self.send_response(401)
                self.send_header("www-authenticate", 'Basic realm="failsafe"')
                self.send_header("content-length", "0")
                self.end_headers()
                return True

            def do_GET(self):
              if self._gate():
                return
              try:
                path = self.path.split("?")[0]
                if path == "/":
                    # the story first; the console is one click behind it
                    from .site import landing
                    return self._send(landing.render(), "text/html; charset=utf-8")
                if path in ("/console", "/key"):
                    if outer.replay_data:
                        return self._send(outer.replay_page(0), "text/html; charset=utf-8")
                    return self._send(page_html(CSS % {"mono": MONO, "disp": DISP}, BODY,
                                                {"events": [], "t0": 0, "manifest": {},
                                                 "subject": "", "session": "", "ledger": {"entries": 0, "ok": True},
                                                 "state": "running", "pending": []}, "live"),
                                      "text/html; charset=utf-8")
                if path == "/replay":
                    ms = 0
                    if "?" in self.path:
                        for part in self.path.split("?", 1)[1].split("&"):
                            if part.startswith("t="):
                                try:
                                    ms = float(part[2:])
                                except ValueError:
                                    ms = 0
                    return self._send(outer.replay_page(ms), "text/html; charset=utf-8")
                if path in ("/v1", "/v2", "/v3"):
                    name = {"/v1": "terminal.html", "/v2": "ledger.html", "/v3": "control.html"}[path]
                    view = os.path.join(os.path.dirname(os.path.abspath(__file__)), "views", name)
                    if os.path.exists(view):
                        from .pointerlight import inject
                        with open(view, "r", encoding="utf-8") as fh:
                            return self._send(inject(fh.read()), "text/html; charset=utf-8")
                    return self._send("view missing: %s" % name, "text/plain; charset=utf-8", 404)
                if path == "/api/state":
                    return self._send(json.dumps(outer.state()))
                if path == "/voice":
                    # the claim intake first: this is the page a judge lands on
                    from .claim import page as claim_page
                    return self._send(claim_page(), "text/html; charset=utf-8")
                if path == "/voice/command":
                    # the voice front door to the monitor, second
                    from .voice import page as voice_page
                    return self._send(voice_page(), "text/html; charset=utf-8")
                if path in ("/demo", "/demo/record"):
                    # the console a judge can open with no credential, and the
                    # address a phone used to get a second page at. One page now:
                    # what it is, the call it is holding and its decision on the
                    # left, the hash chain on the right, one column on a phone.
                    if outer.demo is None:
                        from .demo import DemoSession
                        outer.demo = DemoSession().start()
                    from .console import render as render_console
                    return self._send(render_console(outer.demo.state()), "text/html; charset=utf-8")
                if path == "/api/bench/run":
                    # the bench, run here rather than quoted: every attack gets a
                    # fresh session, the benign set runs as one session, and the
                    # numbers that come back are from this run only
                    if not outer.bench_lock.acquire(blocking=False):
                        return self._send(json.dumps({"ok": False, "why": "a run is already going"}),
                                          "application/json; charset=utf-8", 429)
                    try:
                        from .bench import run as bench_run
                        result = bench_run()
                        result["ok"] = True
                        result["ran_at"] = int(time.time())
                        outer.bench_last = result
                        return self._send(json.dumps(result), "application/json; charset=utf-8")
                    except Exception as exc:
                        return self._send(json.dumps({"ok": False, "why": "%s: %s" % (type(exc).__name__, exc)}),
                                          "application/json; charset=utf-8")
                    finally:
                        outer.bench_lock.release()
                if path == "/api/demo/state":
                    if outer.demo is None:
                        from .demo import DemoSession
                        outer.demo = DemoSession().start()
                    return self._send(json.dumps(outer.demo.state()))
                if path == "/graph":
                    declared = sorted(outer.playground.facts()["tools"]) if outer.playground else \
                        ["fs.read", "fs.write", "http.fetch", "mail.send"]
                    return self._send(render_graph(declared), "text/html; charset=utf-8")
                if path == "/play":
                    if not outer.playground:
                        return self._send("the playground needs a signed manifest", "text/plain; charset=utf-8", 503)
                    return self._send(render_play(outer.playground.facts(), training_sample()),
                                      "text/html; charset=utf-8")
                if path == "/health":
                    return self._send(json.dumps({"ok": True}))
                if path == "/robots.txt":
                    # a crawler asks for this before it reads anything; a 401 here
                    # reads as a locked site rather than a public story
                    return self._send("User-agent: *\nAllow: /\n", "text/plain; charset=utf-8")
                if path == "/favicon.ico":
                    # a browser asks for this before anyone reads a word; answering
                    # with a 401 puts a password box on the story, so it is public
                    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "favicon.png")
                    if os.path.exists(icon):
                        with open(icon, "rb") as fh:
                            return self._send(fh.read(), "image/png")
                    self.send_response(204)
                    self.send_header("content-length", "0")
                    self.end_headers()
                    return
                if path == "/demo.mp4":
                    demo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "failsafe-demo.mp4")
                    if os.path.exists(demo):
                        with open(demo, "rb") as fh:
                            return self._send(fh.read(), "video/mp4")
                    return self._send(json.dumps({"error": "not found"}), code=404)
                if path.startswith("/site/"):
                    # the page's own art and fonts, and nothing else: no directory
                    # listing, no traversal, no file outside the site directory
                    rel = path[len("/site/"):]
                    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
                    full = os.path.realpath(os.path.join(root, rel))
                    if full.startswith(os.path.realpath(root) + os.sep) and os.path.isfile(full):
                        ext = os.path.splitext(full)[1].lower()
                        kind = {".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml",
                                ".woff2": "font/woff2", ".css": "text/css", ".ico": "image/x-icon",
                                ".mp4": "video/mp4", ".webm": "video/webm",
                                ".webp": "image/webp",
                                ".wav": "audio/wav",
                                ".html": "text/html; charset=utf-8"}.get(ext)
                        if kind:
                            with open(full, "rb") as fh:
                                return self._send(fh.read(), kind)
                    return self._send(json.dumps({"error": "not found"}), code=404)
                return self._send(json.dumps({"error": "not found"}), code=404)
              except Exception as exc:
                import traceback
                return self._send(traceback.format_exc(), "text/plain; charset=utf-8", 500)

            def do_POST(self):
                if self._gate():
                    return
                length = int(self.headers.get("content-length") or 0)
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                except ValueError:
                    body = {}
                path = self.path.split("?")[0]
                try:
                    if path == "/api/approve":
                        return self._send(json.dumps(outer.approve(body.get("request_id"))))
                    if path == "/api/deny":
                        return self._send(json.dumps(outer.deny(body.get("request_id"))))
                    if path == "/capture":
                        index = 0
                        if "?" in self.path:
                            for part in self.path.split("?", 1)[1].split("&"):
                                if part.startswith("i="):
                                    index = int(part[2:] or 0)
                        if outer.capture_dir:
                            with open(os.path.join(outer.capture_dir, "f%04d.png" % index), "wb") as fh:
                                fh.write(raw)
                            outer.captured += 1
                        return self._send(json.dumps({"ok": True}))
                    if path == "/captured":
                        return self._send(json.dumps({"ok": True, "frames": outer.captured}))
                    if path == "/api/voice":
                        # speech in, one capability call out, decided by the live monitor
                        from . import voice
                        doc = {}
                        if outer.manifest_path and os.path.exists(outer.manifest_path):
                            try:
                                with open(outer.manifest_path, "r", encoding="utf-8") as fh:
                                    doc = json.load(fh)
                            except (OSError, ValueError):
                                doc = {}
                        if not outer.socket_path:
                            return self._send(json.dumps({"ok": False, "error": "no monitor is running"}))
                        run_dir = os.environ.get("FAILSAFE_RUN_DIR") or "/tmp/failsafe-web"
                        root = os.path.join(run_dir, "run", "root")
                        samples = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "voice")
                        client = MonitorClient(outer.socket_path, timeout=30.0)
                        return self._send(json.dumps(voice.handle(
                            body, client, doc, root, outer.ledger_path, samples)))
                    if path == "/api/claim":
                        # one caller turn: hear it, fill the claim, say the next thing
                        from . import claim
                        doc = {}
                        if outer.manifest_path and os.path.exists(outer.manifest_path):
                            try:
                                with open(outer.manifest_path, "r", encoding="utf-8") as fh:
                                    doc = json.load(fh)
                            except (OSError, ValueError):
                                doc = {}
                        if not outer.socket_path:
                            return self._send(json.dumps({"ok": False, "error": "no monitor is running"}))
                        client = MonitorClient(outer.socket_path, timeout=30.0)
                        return self._send(json.dumps(claim.turn(body, client, doc, outer.ledger_path)))
                    if path == "/api/classify":
                        if not outer.playground:
                            return self._send(json.dumps({"error": "the playground is not configured"}), code=503)
                        ip = (self.headers.get("x-forwarded-for") or "").split(",")[0].strip() \
                            or (self.client_address[0] if self.client_address else "unknown")
                        code, payload = outer.playground.classify(
                            body.get("tool"), body.get("args") or {}, body.get("note") or "", ip)
                        return self._send(json.dumps(payload), code=code)
                    if path == "/api/demo/act":
                        if outer.demo is None:
                            return self._send(json.dumps({"ok": False, "why": "no demo running"}), code=404)
                        decision = "approve"
                        if "?" in self.path:
                            for part in self.path.split("?", 1)[1].split("&"):
                                if part.startswith("d="):
                                    decision = "deny" if part[2:] == "deny" else "approve"
                        return self._send(json.dumps(outer.demo.act(body.get("request_id"), decision)))
                    if path == "/api/revoke":
                        return self._send(json.dumps(outer.revoke(body.get("reason") or "the operator withdrew the key")))
                except Exception as exc:
                    return self._send(json.dumps({"ok": False, "error": str(exc)}), code=500)
                return self._send(json.dumps({"error": "not found"}), code=404)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer((self.host, port), Handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        # open the demo session at boot, so the briefing Prune writes for it is
        # already on the card by the time the first visitor arrives
        def warm():
            try:
                if self.demo is None:
                    from .demo import DemoSession
                    self.demo = DemoSession().start()
            except Exception:
                pass
        threading.Thread(target=warm, daemon=True).start()
        if self.tail is not None:
            def follow():
                while True:
                    try:
                        self.tail.read()
                    except Exception:
                        pass
                    time.sleep(0.10)
            threading.Thread(target=follow, daemon=True).start()
        return self

    @property
    def port(self):
        return self.httpd.server_address[1]

    @property
    def url(self):
        return "http://127.0.0.1:%d/" % self.port

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    # -- state ---------------------------------------------------------
    def _manifest_facts(self):
        if not self.manifest_path or not os.path.exists(self.manifest_path):
            return {}
        with open(self.manifest_path, "rb") as fh:
            raw = fh.read()
        from .canonical import sha256_hex
        try:
            doc = json.loads(raw.decode("utf-8"))
        except ValueError:
            doc = {}
        subj = doc.get("subject")
        if isinstance(subj, dict):
            subj = subj.get("id", "")
        iss = doc.get("issuer")
        if isinstance(iss, dict):
            iss = iss.get("id", "")
        return {"sha256": sha256_hex(raw), "subject": subj or "", "issuer": iss or ""}

    def _monitor(self):
        if not self.socket_path:
            return None
        return MonitorClient(self.socket_path, timeout=4.0)

    def state(self):
        events = self.tail.read() if self.tail else []
        status, pending = {}, []
        client = self._monitor()
        if client is not None:
            try:
                status = client._send({"control": "status"})
                pending = client._send({"control": "approvals"}).get("pending", [])
            except Exception:
                status = {}
        facts = self._manifest_facts()
        state = status.get("state") or (self.tail.state if self.tail else "running")
        if status.get("state") == "revoked":
            state = "revoked"
        return {
            "events": events,
            "t0": (events[0]["at"] if events else 0),
            "manifest": facts,
            "subject": facts.get("subject") or status.get("subject") or "",
            "session": status.get("session") or "",
            "ledger": {"entries": status.get("ledger_seq") or (events[-1]["seq"] if events else 0),
                       "ok": bool(status.get("ledger_ok", True))},
            "state": state,
            "pending": pending,
        }

    # -- actions -------------------------------------------------------
    def approve(self, request_id):
        client = self._monitor()
        if client is None:
            return {"ok": False, "error": "no monitor"}
        pending = client._send({"control": "approvals"}).get("pending", [])
        if not request_id and len(pending) == 1:
            request_id = pending[0].get("request_id")
        item = next((p for p in pending if p.get("request_id") == request_id), None)
        if item is None:
            return {"ok": False, "error": "no such pending request"}
        from .harness import read_seed
        seed = read_seed(self.operator_key)
        grant = build_grant(seed, item, ttl_seconds=120)
        reply = client._send({"control": "approve", "grant": grant})
        return {"ok": bool(reply.get("accepted")), "reply": reply}

    def deny(self, request_id):
        client = self._monitor()
        if client is None:
            return {"ok": False, "error": "no monitor"}
        if not request_id:
            waiting = client._send({"control": "approvals"}).get("pending", [])
            if len(waiting) == 1:
                request_id = waiting[0].get("request_id")
        reply = client._send({"control": "deny_approval", "request_id": request_id})
        return {"ok": bool(reply.get("accepted")), "reply": reply}

    def revoke(self, reason):
        client = self._monitor()
        if client is None:
            return {"ok": False, "error": "no monitor"}
        from . import ed25519
        from .canonical import canonical
        from .harness import read_seed
        from .manifest import now_utc
        notice = {
            "subject": self.state().get("subject") or "agent:sandbox-1",
            "reason": reason,
            "issued_at": now_utc().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "nonce": os.urandom(8).hex(),
        }
        notice["sig"] = ed25519.sign(read_seed(self.operator_key), canonical(notice)).hex()
        reply = client.revoke(notice)
        return {"ok": bool(reply.get("accepted")), "reply": reply}

    # -- replay --------------------------------------------------------
    def replay_page(self, ms):
        data = dict(self.replay_data or {})
        data["pending"] = []
        return page_html(CSS % {"mono": MONO, "disp": DISP}, BODY, data, "replay")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="failsafe keyui", description="the key, driven by a live monitor")
    parser.add_argument("--socket", help="monitor socket")
    parser.add_argument("--ledger", help="monitor ledger")
    parser.add_argument("--manifest", help="signed manifest")
    parser.add_argument("--operator-key", help="operator seed, for signing a turn")
    parser.add_argument("--operator-key-id", default="fk-operator-1")
    parser.add_argument("--replay", help="serve a recorded run instead of a live monitor")
    parser.add_argument("--port", type=int, default=8770)
    args = parser.parse_args(argv)
    server = KeyServer(args.socket, args.ledger, args.manifest, args.operator_key,
                       args.operator_key_id, args.replay, args.port).start()
    print("key ui      %s" % server.url, flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
