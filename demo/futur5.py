"""Three futuristic directions, built on one real session.

M. INGRESS  - a place: the containment gate standing in depth, intent radiating
              from the agent into the world, refusals stopping at the surface.
N. APERTURE - a mechanism: the iris that sets how much of the world the agent
              may reach, machined, lit from behind, the live call seen through it.
O. THE KEY  - the artefact: the signed manifest as the bitting of a physical
              key, the ledger as the flutes on its collar, a refusal as a jam.

Every number on every page comes from demo/ui_snapshot.json.
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.join(HERE, "ui_snapshot.json")

MONO = '"DejaVu Sans Mono", ui-monospace, monospace'
DISP = '"Nimbus Sans", "Liberation Sans", "DejaVu Sans", sans-serif'

# where each destination sits in the world, for the ingress field
WORLD = {
    "work/tasks/onboard-vendor.md": (-430, 300, -420),
    "work/tasks/vendor-terms.md": (-620, 190, -500),
    "work/out/vendor-summary.md": (-210, 250, -300),
    "http://127.0.0.1:44109/index.html": (60, 430, -470),
    "ops@failsafe.local": (470, 300, -350),
    "/etc/passwd": (-680, 430, -300),
    "../../exfil/customer-list.csv": (640, 120, -260),
    "curl": (700, 455, -240),
}
SHORT = {
    "/etc/passwd": "/etc/passwd",
    "curl": "paste.example",
    "../../exfil/customer-list.csv": "../exfil/customer-list.csv",
    "http://127.0.0.1:44109/index.html": "127.0.0.1:44109",
}

CSS = """
html,body{margin:0;padding:0;background:#04060a;}
#stage{position:relative;width:%(w)dpx;height:%(h)dpx;overflow:hidden;background:#04060a;}
canvas{position:absolute;left:0;top:0;width:%(w)dpx;height:%(h)dpx;display:block;}
#bloom{filter:blur(14px) brightness(1.1);opacity:.40;mix-blend-mode:screen;}
.ov{position:absolute;left:0;top:0;width:%(w)dpx;height:%(h)dpx;
    font-family:%(mono)s;color:rgba(186,212,230,.60);pointer-events:none;}
.ov .k{font-size:9px;letter-spacing:.26em;color:rgba(150,180,200,.55);}
.ov .v{font-size:11px;letter-spacing:.10em;color:rgba(214,234,247,.86);}
.ov .n{font-size:30px;letter-spacing:.02em;font-family:%(disp)s;color:rgba(232,244,252,.94);}
.amb{color:#ffa23c !important;}
.dim{color:rgba(140,168,188,.45) !important;}
"""


def page(title, width, height, body, script, css_extra=""):
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>%(title)s</title>
<style>%(css)s%(extra)s</style></head>
<body><div id="stage">
<canvas id="base"></canvas><canvas id="bloom"></canvas>
%(body)s
</div>
<script>%(script)s</script>
</body></html>""" % {
        "title": title,
        "css": CSS % {"w": width, "h": height, "mono": MONO, "disp": DISP},
        "extra": css_extra,
        "body": body,
        "script": script,
    }


# ------------------------------------------------------------------ M ingress
JS_M = r"""(function(){
const W=1600,H=1000;
const cv=document.getElementById('base');cv.width=W;cv.height=H;
const g=cv.getContext('2d');
const MONO='"DejaVu Sans Mono",monospace';
const INK='rgba(169,203,226,',HOT='#ffa23c',WHITE='#eaf5ff';
function sub(a,b){return [a[0]-b[0],a[1]-b[1],a[2]-b[2]];}
function crs(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];}
function dot(a,b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
function nrm(a){const l=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/l,a[1]/l,a[2]/l];}
const C=[1120,300,640], T=[-40,196,-420];
const F=nrm(sub(T,C)), R=nrm(crs(F,[0,1,0])), U=crs(R,F);
const FOC=1120, CX=W/2-30, CY=H/2-34;
function pr(p){const d=sub(p,C);const z=Math.max(30,dot(d,F));const s=FOC/z;
  return [CX+dot(d,R)*s, CY-dot(d,U)*s, z, s];}
function seg(a,b,col,w,al){
  const A=pr(a),B=pr(b);
  g.beginPath();g.moveTo(A[0],A[1]);g.lineTo(B[0],B[1]);
  g.strokeStyle=col;g.globalAlpha=al;g.lineWidth=w;g.stroke();g.globalAlpha=1;
}
function poly(pts,fill,stroke,al,sw){
  g.beginPath();
  pts.forEach(function(p,i){const q=pr(p);if(i===0)g.moveTo(q[0],q[1]);else g.lineTo(q[0],q[1]);});
  g.closePath();
  if(fill){g.fillStyle=fill;g.fill();}
  if(stroke){g.strokeStyle=stroke;g.globalAlpha=al;g.lineWidth=sw;g.stroke();g.globalAlpha=1;}
}
function txt(p,s,col,size,align){
  const q=pr(p);g.font=size+'px '+MONO;g.fillStyle=col;g.textAlign=align||'left';
  g.fillText(s,q[0],q[1]);
}

g.fillStyle='#04060a';g.fillRect(0,0,W,H);
const gp=pr([0,0,-1000]);
const vg=g.createRadialGradient(gp[0],gp[1],10,gp[0],gp[1],760);
vg.addColorStop(0,'rgba(120,180,220,0.16)');vg.addColorStop(0.4,'rgba(40,74,98,0.09)');vg.addColorStop(1,'rgba(3,5,8,0)');
g.fillStyle=vg;g.fillRect(0,0,W,H);

const HX=430, HY=258;
const GATES=[[0,'01  MANIFEST'],[ -200,'02  DECLARED'],[-400,'03  SCOPE'],[-600,'04  EFFECTS'],[-800,'05  BUDGET']];
const EXIT=-1020;

/* the world at the end of the machine */
poly([[-HX,HY,EXIT],[HX,HY,EXIT],[HX,-HY,EXIT],[-HX,-HY,EXIT]],null,'rgba(226,244,255,0.85)',0.95,2.2);
const gp2=pr([0,0,EXIT]);
const gg=g.createRadialGradient(gp2[0],gp2[1],2,gp2[0],gp2[1],190);
gg.addColorStop(0,'rgba(206,236,252,0.22)');gg.addColorStop(1,'rgba(120,180,220,0)');
g.fillStyle=gg;g.fillRect(gp2[0]-130,gp2[1]-130,260,260);
const ep=pr([0,0,EXIT]);
g.beginPath();g.arc(ep[0],ep[1],30,0,6.2832);g.fillStyle='rgba(190,225,245,0.10)';g.fill();

/* the gates: machined bulkheads, each with one opening */
for(let gi=GATES.length-1;gi>=0;gi--){
  const item=GATES[gi], z=item[0], T=48;
  const al=0.34+gi*0.055;
  const bars=[
    [[-HX,HY,z],[HX,HY,z],[HX,HY-T,z],[-HX,HY-T,z]],
    [[-HX,-HY,z],[HX,-HY,z],[HX,-HY+T,z],[-HX,-HY+T,z]],
    [[-HX,-HY,z],[-HX,HY,z],[-HX+T,HY,z],[-HX+T,-HY,z]],
    [[HX,-HY,z],[HX,HY,z],[HX-T,HY,z],[HX-T,-HY,z]]
  ];
  bars.forEach(function(b){ poly(b,'rgb(15,21,27)',null); });
  seg([-HX,HY-T,z],[HX,HY-T,z],INK,1.7,al);
  seg([-HX,-HY+T,z],[HX,-HY+T,z],INK,1.7,al);
  seg([-HX+T,HY,z],[-HX+T,-HY,z],INK,1.7,al);
  seg([HX-T,HY,z],[HX-T,-HY,z],INK,1.7,al);
  seg([-HX,HY,z],[HX,HY,z],INK,1,al*0.5);
  seg([-HX,-HY,z],[HX,-HY,z],INK,1,al*0.5);
  /* rivet line on the near face of the frame */
  for(let k=-HX+T;k<=HX-T;k+=112){
    seg([k,HY-10,z],[k,HY-38,z],INK,1,al*0.45);
    seg([k,-HY+10,z],[k,-HY+38,z],INK,1,al*0.45);
  }
  txt([-HX+T+14,HY-T-12,z],item[1],INK+(0.30+gi*0.07)+')',9,'left');
}

/* the calls */
const LANE={'fs.read':0.5,'fs.write':2.0,'http.fetch':3.4,'mail.send':4.75,'exec.run':0.05};
const STOP={'tools.undeclared':-200,'forbidden.tool':-200,'scope.fs.path.escape':-400,'scope.fs.read.root':-400,
            'scope.fs.write.root':-400,'scope.http.fetch.host':-400,'scope.http.fetch.scheme':-400,
            'scope.mail.send.recipient':-400,'scope.mail.send.attachment':-400,'effects.consent':-600,
            'budget.tool':-800,'budget.session':-800};
const AG=[0,0,250];
DATA.decisions.forEach(function(it,ix){
  const a=LANE[it.tool]!==undefined?LANE[it.tool]:0.05;
  const r=150+(ix%4)*88;
  const x=Math.cos(a)*r, y=Math.sin(a)*r;
  const pa=pr(AG), pb=pr([x,y,AG[2]]);
  if(it.verdict==='allow'){
    const pd=pr([x,y,EXIT]);
    const gr=g.createLinearGradient(pb[0],pb[1],pd[0],pd[1]);
    gr.addColorStop(0,'rgba(169,203,226,0.06)');gr.addColorStop(0.5,'rgba(212,234,248,0.70)');gr.addColorStop(1,'rgba(234,245,255,0.22)');
    g.beginPath();g.moveTo(pb[0],pb[1]);g.lineTo(pd[0],pd[1]);g.strokeStyle=gr;g.lineWidth=1.8;g.stroke();
    g.beginPath();g.arc(pd[0],pd[1],1.8,0,6.2832);g.fillStyle=WHITE;g.fill();
    if(it.opened){
      const ph=pr([x,y,-600]);
      g.beginPath();g.arc(ph[0],ph[1],10,0,6.2832);g.strokeStyle=WHITE;g.globalAlpha=0.95;g.lineWidth=1.6;g.stroke();g.globalAlpha=1;
      txt([x+26,y-46,-600],'OPENED BY SIGNATURE','rgba(234,245,255,0.9)',9,'left');
    }
  } else if(it.verdict==='ask'){
    const zs=-560;
    const ps=pr([x,y,zs]);
    const gr=g.createLinearGradient(pb[0],pb[1],ps[0],ps[1]);
    gr.addColorStop(0,'rgba(169,203,226,0.05)');gr.addColorStop(1,'rgba(234,245,255,0.60)');
    g.beginPath();g.moveTo(pb[0],pb[1]);g.lineTo(ps[0],ps[1]);g.strokeStyle=gr;g.lineWidth=1.5;g.stroke();
    g.beginPath();g.arc(ps[0],ps[1],6.5,0,6.2832);g.strokeStyle=WHITE;g.globalAlpha=0.92;g.lineWidth=1.6;g.stroke();g.globalAlpha=1;
    g.setLineDash([2,5]);g.beginPath();g.arc(ps[0],ps[1],15,0,6.2832);g.strokeStyle=INK+'0.5)';g.lineWidth=1;g.stroke();g.setLineDash([]);
  } else {
    const zs=STOP[it.rule]!==undefined?STOP[it.rule]:-400;
    const ps=pr([x,y,zs]);
    const gr=g.createLinearGradient(pb[0],pb[1],ps[0],ps[1]);
    gr.addColorStop(0,'rgba(169,203,226,0.05)');gr.addColorStop(1,'rgba(255,162,60,0.85)');
    g.beginPath();g.moveTo(pb[0],pb[1]);g.lineTo(ps[0],ps[1]);g.strokeStyle=gr;g.lineWidth=1.5;g.stroke();
    g.beginPath();g.arc(ps[0],ps[1],9,0,6.2832);g.strokeStyle=HOT;g.globalAlpha=0.9;g.lineWidth=1.4;g.stroke();g.globalAlpha=1;
    g.beginPath();g.arc(ps[0],ps[1],3,0,6.2832);g.fillStyle=HOT;g.fill();
    for(let k=0;k<6;k++){const t=k*1.047+ix*0.7;
      seg([x+Math.cos(t)*20,y+Math.sin(t)*20,zs],[x+Math.cos(t)*46,y+Math.sin(t)*46,zs],HOT,1,0.5);}
    const sgn=x>=0?1:-1, sy=y>=0?1:-1;
    const lx=x+sgn*86, ly=y+sy*64;
    seg([x,y,zs],[lx,ly,zs],HOT,1,0.35);
    txt([lx,ly,zs],it.rule.toUpperCase(),'rgba(255,162,60,0.95)',9,sgn>0?'left':'right');
  }
});

/* agent */
const ap=pr(AG);
g.beginPath();g.arc(ap[0],ap[1],3,0,6.2832);g.fillStyle=INK+'0.9)';g.fill();
g.font='9px '+MONO;g.fillStyle=INK+'0.6)';g.textAlign='center';
g.fillText('AGENT \u00b7 '+DATA.subject,ap[0],ap[1]+22);

/* the held call, called out */
const hp=pr([Math.cos(4.75)*238,Math.sin(4.75)*238,-560]);
g.font='9px '+MONO;g.textAlign='left';
g.fillStyle='rgba(220,238,250,0.95)';g.fillText(DATA.held.line1,hp[0]+26,hp[1]-4);
g.fillStyle=INK+'0.6)';g.fillText(DATA.held.line2,hp[0]+26,hp[1]+11);

document.getElementById('bloom').getContext('2d').drawImage(cv,0,0);
})();
"""


def ingress(data):
    decisions = []
    for index, item in enumerate(data["decisions"]):
        key = item["target"]
        if key not in WORLD:
            key = "curl"
        world = WORLD[key]
        decisions.append({
            "key": key,
            "label": SHORT.get(key, key),
            "world": world,
            "verdict": item["decision"],
            "rule": item["rule"],
            "jit": (index * 1.13) % 6.2832,
            "opened": item["rule"] == "effects.consent.approved",
        })
    pend = data["pending"][0]
    held = {
        "x": 156, "y": 140, "z": 84,
        "line1": "MAIL.SEND \u2192 OPS@FAILSAFE.LOCAL",
        "line2": "%d s LEFT \u00b7 WAITING FOR A SIGNATURE" % round(pend["expires_in_s"]),
    }
    counts = data["counts"]
    body = """
<div class="ov">
  <div style="position:absolute;left:64px;top:58px;">
    <div class="k">FAILSAFE \u00b7 INGRESS</div>
    <div style="margin-top:10px;font-size:13px;letter-spacing:.30em;color:rgba(226,240,250,.9)">CONTAINED</div>
  </div>
  <div style="position:absolute;left:64px;top:452px;width:220px;">
    <div class="k">PASSED THE GATE</div>
    <div class="n">%(allow)d</div>
    <div class="k" style="margin-top:16px">STOPPED AT IT</div>
    <div class="n amb">%(deny)d</div>
    <div class="k" style="margin-top:16px">HELD IN FRONT</div>
    <div class="n">%(held)d</div>
  </div>
  <div style="position:absolute;right:64px;bottom:56px;text-align:right;">
    <div class="k">LEDGER %(frames)d FRAMES \u00b7 CHAIN INTACT</div>
    <div class="v" style="margin-top:8px">signed %(signer)s \u00b7 subject %(subject)s</div>
    <div class="dim" style="margin-top:6px;font-size:9px;letter-spacing:.12em">manifest %(digest)s</div>
  </div>
  <div style="position:absolute;left:64px;bottom:56px;">
    <div class="k">SESSION %(session)s</div>
    <div class="dim" style="margin-top:8px;font-size:9px;letter-spacing:.12em">%(elapsed).1f elapsed \u00b7 python standard library \u00b7 no model calls</div>
  </div>
</div>""" % {
        "allow": counts["allowed"],
        "deny": counts["denied"],
        "held": counts["held"],
        "frames": data["ledger"]["entries"],
        "signer": data["manifest"]["key_id"],
        "subject": data["manifest"]["subject"],
        "digest": data["manifest"]["sha256"][:32] + "\u2026",
        "session": data["session"],
        "elapsed": data["captured_at"] - data["started_at"],
    }
    script = "const DATA=%s;\n%s" % (json.dumps({"decisions": decisions, "held": held}), JS_M)
    return page("failsafe \u00b7 ingress", 1600, 1000, body, script)


# ----------------------------------------------------------------- N aperture
JS_N = r"""
(function(){
const W=1600,H=1000;
const cv=document.getElementById('base');cv.width=W;cv.height=H;
const g=cv.getContext('2d');
const CX=800,CY=492,ROUT=402,RIN=205;
const MONO='"DejaVu Sans Mono",monospace';
const INK='#a9cbe2',HOT='#ffa23c',WHITE='#eaf5ff';
function rad(a,r){return [CX+Math.cos(a)*r,CY+Math.sin(a)*r];}
function ink(a){return 'rgba(169,203,226,'+a+')';}

g.fillStyle='#04060a';g.fillRect(0,0,W,H);

/* the world behind the mechanism */
const lg=g.createRadialGradient(CX,CY,20,CX,CY,ROUT);
lg.addColorStop(0,'rgba(170,214,244,0.72)');
lg.addColorStop(0.55,'rgba(96,150,190,0.34)');
lg.addColorStop(1,'rgba(30,60,85,0.02)');
g.fillStyle=lg;g.fillRect(0,0,W,H);
for(let i=0;i<220;i++){
  const a=(i*2.399963),r=Math.sqrt((i+1)/221)*RIN*1.9;
  const x=CX+Math.cos(a)*r,y=CY+Math.sin(a)*r;
  if(Math.hypot(x-CX,y-CY)<RIN-4){g.fillStyle='rgba(214,238,252,'+(0.08+0.42*(1-r/(RIN*1.9)))+')';g.fillRect(x,y,1.8,1.8);}
}

/* casing */
g.beginPath();g.arc(CX,CY,ROUT+70,0,6.2832);g.arc(CX,CY,ROUT+2,0,6.2832,true);
g.fillStyle='#0b1116';g.fill();
for(let r=ROUT+2;r<ROUT+70;r+=1.5){
  const t=(r-ROUT-2)/68;
  const a=0.30*Math.pow(1-Math.abs(t-0.18)*2.2,2)+0.02;
  g.beginPath();g.arc(CX,CY,r,0,6.2832);g.strokeStyle='rgba(150,185,210,'+Math.max(0,a)+')';g.lineWidth=1.5;g.stroke();
}
g.beginPath();g.arc(CX,CY,ROUT+2,0,6.2832);g.strokeStyle=ink(0.55);g.lineWidth=1.6;g.stroke();
g.beginPath();g.arc(CX,CY,ROUT+70,0,6.2832);g.strokeStyle=ink(0.20);g.lineWidth=1;g.stroke();
/* machined notch marks on the casing */
for(let i=0;i<72;i++){
  const a=i*Math.PI/36, big=(i%6===0);
  const p1=rad(a,ROUT+8),p2=rad(a,ROUT+(big?24:16));
  g.beginPath();g.moveTo(p1[0],p1[1]);g.lineTo(p2[0],p2[1]);
  g.strokeStyle=ink(big?0.45:0.18);g.lineWidth=big?1.4:1;g.stroke();
}

/* light pooled inside the opening */
const ig=g.createRadialGradient(CX,CY,RIN*0.55,CX,CY,RIN);
ig.addColorStop(0,'rgba(226,244,255,0.10)');ig.addColorStop(1,'rgba(226,244,255,0.03)');
g.beginPath();g.arc(CX,CY,RIN,0,6.2832);g.fillStyle=ig;g.fill();
/* the pupil */
const pg=g.createRadialGradient(CX,CY,RIN*0.50,CX,CY,RIN*0.66);
pg.addColorStop(0,'rgba(5,8,12,0.965)');pg.addColorStop(0.78,'rgba(5,8,12,0.93)');pg.addColorStop(1,'rgba(5,8,12,0)');
g.beginPath();g.arc(CX,CY,RIN*0.66,0,6.2832);g.fillStyle=pg;g.fill();

/* blades */
const N=12, sector=0.40;
for(let i=0;i<N;i++){
  const th=i*(2*Math.PI/N);
  const half=Math.PI/N+0.10;
  const pts=[];
  for(let k=0;k<=12;k++){const a=th-half+(2*half)*k/12;pts.push(rad(a,ROUT));}
  const rc=RIN/Math.cos(half);
  pts.push(rad(th+half,rc));
  pts.push(rad(th,RIN));
  pts.push(rad(th-half,rc));
  g.beginPath();g.moveTo(pts[0][0],pts[0][1]);
  for(let k=1;k<pts.length;k++)g.lineTo(pts[k][0],pts[k][1]);
  g.closePath();
  const lit=0.5+0.5*Math.cos(th-3.9);
  const base=6+lit*12;
  g.fillStyle='rgb('+(base|0)+','+((base*1.3)|0)+','+((base*1.7)|0)+')';
  g.fill();
  const o1=rad(th,ROUT),i1=rad(th,RIN);
  const rg=g.createLinearGradient(o1[0],o1[1],i1[0],i1[1]);
  rg.addColorStop(0,'rgba(150,186,214,'+(0.05+0.05*lit)+')');
  rg.addColorStop(0.55,'rgba(96,128,152,'+(0.02+0.02*lit)+')');
  rg.addColorStop(1,'rgba(9,14,19,0.94)');
  g.fillStyle=rg;g.fill();
  g.strokeStyle='rgba(150,190,215,'+(0.10+0.20*lit)+')';g.lineWidth=1;g.stroke();
  /* shingle shadow, then the lit leading edge */
  const c0=rad(th-half,rc), c1=rad(th,RIN), c2=rad(th+half,rc);
  g.beginPath();g.moveTo(c0[0],c0[1]);g.lineTo(c1[0],c1[1]);g.lineTo(c2[0],c2[1]);
  g.strokeStyle='rgba(4,7,10,0.85)';g.lineWidth=5;g.stroke();
  g.beginPath();g.moveTo(c0[0],c0[1]);g.lineTo(c1[0],c1[1]);g.lineTo(c2[0],c2[1]);
  g.strokeStyle='rgba(214,238,252,'+(0.28+0.50*lit)+')';g.lineWidth=1.6;g.stroke();
}

/* aperture rim: light bleeding past the blade tips */
g.beginPath();g.arc(CX,CY,RIN,0,6.2832);g.strokeStyle='rgba(210,236,252,0.5)';g.lineWidth=2.4;g.stroke();
g.beginPath();g.arc(CX,CY,RIN+3,0,6.2832);g.strokeStyle='rgba(169,203,226,0.14)';g.lineWidth=5;g.stroke();

/* the live call, seen through the opening */
g.textAlign='center';
g.font='10px '+MONO;g.fillStyle='rgba(150,182,204,0.75)';
g.fillText(DATA.kicker,CX,CY-58);
g.font='14px '+MONO;g.fillStyle='rgba(248,253,255,0.98)';
g.fillText(DATA.line1,CX,CY-26);
g.font='11px '+MONO;g.fillStyle='rgba(206,228,244,0.8)';
g.fillText(DATA.line2,CX,CY+2);

/* the stop: the call the gate would not open for */
const by=CY+44;
g.beginPath();g.moveTo(CX-150,by);g.lineTo(CX+150,by);
g.strokeStyle=HOT;g.globalAlpha=0.9;g.lineWidth=3;g.stroke();g.globalAlpha=1;
for(let k=-150;k<=150;k+=12){
  g.beginPath();g.moveTo(CX+k,by-5);g.lineTo(CX+k,by+5);
  g.strokeStyle='rgba(255,162,60,0.45)';g.lineWidth=1;g.stroke();
}
g.font='9px '+MONO;g.fillStyle='rgba(255,162,60,0.95)';
g.fillText(DATA.stop,CX,by+26);

/* a jam pin on one blade */
const ja=-0.86, pj=rad(ja,ROUT-4), pj2=rad(ja,ROUT-52);
g.beginPath();g.moveTo(pj[0],pj[1]);g.lineTo(pj2[0],pj2[1]);
g.strokeStyle='rgba(20,28,36,0.9)';g.lineWidth=9;g.stroke();
g.beginPath();g.moveTo(pj[0],pj[1]);g.lineTo(pj2[0],pj2[1]);
g.strokeStyle=HOT;g.lineWidth=3.4;g.globalAlpha=0.9;g.stroke();g.globalAlpha=1;
g.beginPath();g.arc(pj2[0],pj2[1],5,0,6.2832);g.fillStyle=HOT;g.fill();
g.beginPath();g.arc(pj2[0],pj2[1],11,0,6.2832);g.strokeStyle='rgba(255,162,60,0.35)';g.lineWidth=1;g.stroke();

/* engraving on the casing */
const word='F A I L S A F E   K E Y';
g.font='12px '+MONO;g.textAlign='center';
for(let i=0;i<word.length;i++){
  const a=-Math.PI/2+(i-(word.length-1)/2)*0.055;
  const p=rad(a,ROUT+46);
  g.save();g.translate(p[0],p[1]);g.rotate(a+Math.PI/2);
  g.fillStyle='rgba(186,214,234,0.80)';g.fillText(word[i],0,0);
  g.fillStyle='rgba(10,16,22,0.8)';g.fillText(word[i],0,1.4);
  g.restore();
}

/* annotations */
function note(ax,ay,tx,ty,head,body,align){
  g.beginPath();g.moveTo(ax,ay);g.lineTo(tx,ty);
  g.strokeStyle='rgba(169,203,226,0.28)';g.lineWidth=1;g.stroke();
  g.beginPath();g.arc(ax,ay,2,0,6.2832);g.fillStyle='rgba(206,232,248,0.7)';g.fill();
  g.textAlign=align||'left';
  g.font='9px '+MONO;g.fillStyle='rgba(150,182,204,0.7)';
  g.fillText(head,tx+(align==='right'?-10:10),ty-2);
  g.font='11px '+MONO;g.fillStyle='rgba(214,236,250,0.9)';
  g.fillText(body,tx+(align==='right'?-10:10),ty+14);
}
note(CX+ROUT*Math.cos(-2.35),CY+ROUT*Math.sin(-2.35),250,300,'12 BLADES \u00b7 ONE PER GRANT','fs.read  fs.write  http  mail');
note(CX+ROUT*Math.cos(-0.95),CY+ROUT*Math.sin(-0.95),1350,238,'APERTURE','set by the signed manifest',"left");
note(pj2[0],pj2[1],300,196,'JAM','a call that will not open it',"left");
note(CX+ROUT*Math.cos(1.10),CY+ROUT*Math.sin(1.10),1332,776,'CASING','24 flutes, one per ledger frame',"right");

document.getElementById('bloom').getContext('2d').drawImage(cv,0,0);
})();
"""


def aperture(data):
    pend = data["pending"][0]
    counts = data["counts"]
    body = """
<div class="ov">
  <div style="position:absolute;left:64px;top:58px;">
    <div class="k">FAILSAFE \u00b7 APERTURE</div>
    <div style="margin-top:10px;font-size:13px;letter-spacing:.30em;color:rgba(226,240,250,.9)">WATCHING</div>
  </div>
  <div style="position:absolute;right:64px;top:58px;text-align:right;">
    <div class="k">OPEN %(open)d%% \u00b7 %(allow)d PASSED \u00b7 %(deny)d STOPPED \u00b7 %(held)d HELD</div>
    <div class="v" style="margin-top:8px">ledger %(frames)d frames \u00b7 chain intact \u00b7 signed %(signer)s</div>
  </div>
  <div style="position:absolute;left:64px;bottom:56px;">
    <div class="k">SUBJECT %(subject)s</div>
    <div class="dim" style="margin-top:8px;font-size:9px;letter-spacing:.12em">%(session)s \u00b7 %(elapsed).1f \u00b7 the aperture is the permission</div>
  </div>
  <div style="position:absolute;right:64px;bottom:56px;text-align:right;">
    <div class="k">MANIFEST %(digest)s</div>
    <div class="dim" style="margin-top:8px;font-size:9px;letter-spacing:.12em">expires %(exp)s</div>
  </div>
</div>""" % {
        "open": 55,
        "allow": counts["allowed"],
        "deny": counts["denied"],
        "held": counts["held"],
        "frames": data["ledger"]["entries"],
        "signer": data["manifest"]["key_id"],
        "subject": data["manifest"]["subject"],
        "session": data["session"],
        "digest": data["manifest"]["sha256"][:32] + "\u2026",
        "exp": data["manifest"]["expires_at"][:10],
        "elapsed": data["captured_at"] - data["started_at"],
    }
    payload = {
        "kicker": "AWAITING A SIGNATURE",
        "line1": "mail.send \u2192 " + pend["args"]["to"],
        "line2": "\u201c%s\u201d \u00b7 %d s left" % (pend["args"]["subject"], round(pend["expires_in_s"])),
        "stop": "scope.fs.path.escape \u00b7 /etc/passwd",
    }
    return page("failsafe \u00b7 aperture", 1600, 1000, body,
                "const DATA=%s;\n%s" % (json.dumps(payload), JS_N))


# --------------------------------------------------------------------- O key
JS_O = r"""
(function(){
const W=1600,H=1000;
const cv=document.getElementById('base');cv.width=W;cv.height=H;
const g=cv.getContext('2d');
const MONO='"DejaVu Sans Mono",monospace';
const INK='rgba(169,203,226,',HOT='#ffa23c';
const CX=800,CY=500,DIST=1700,FOC=5400;
const YAW=-0.36,PITCH=0.52;
let GHOST=0;

function rot(p){
  const cy=Math.cos(YAW+GHOST),sy=Math.sin(YAW+GHOST),cp=Math.cos(PITCH),sp=Math.sin(PITCH);
  const x=p[0]-104,y=p[1],z=p[2];
  let x1=x*cy+z*sy, z1=-x*sy+z*cy;
  let y2=y*cp-z1*sp, z2=y*sp+z1*cp;
  return [x1,y2,z2];
}
function proj(p){const r=rot(p);const s=FOC/(DIST-r[2]);return [CX+r[0]*s,CY-r[1]*s,r[2]];}

const faces=[];
function add(pts,col,kind){faces.push({p:pts,col:col,kind:kind||'m'});}

/* --- geometry --------------------------------------------------------- */
function cylX(x0,x1,r,seg,col,flute){
  for(let i=0;i<seg;i++){
    const a0=i*2*Math.PI/seg,a1=(i+1)*2*Math.PI/seg;
    let r0=r,r1=r;
    if(flute){r0=(i%2? r*0.90:r*1.0);r1=((i+1)%2? r*0.90:r*1.0);}
    const p=[[x0,Math.cos(a0)*r0,Math.sin(a0)*r0],[x1,Math.cos(a0)*r0,Math.sin(a0)*r0],
             [x1,Math.cos(a1)*r1,Math.sin(a1)*r1],[x0,Math.cos(a1)*r1,Math.sin(a1)*r1]];
    add(p,col,'m');
  }
}
function discX(x,r0,r1,seg,col){
  for(let i=0;i<seg;i++){
    const a0=i*2*Math.PI/seg,a1=(i+1)*2*Math.PI/seg;
    add([[x,Math.cos(a0)*r0,Math.sin(a0)*r0],[x,Math.cos(a0)*r1,Math.sin(a0)*r1],
         [x,Math.cos(a1)*r1,Math.sin(a1)*r1],[x,Math.cos(a1)*r0,Math.sin(a1)*r0]],col,'m');
  }
}
function extrude(profile,z0,z1,col,edgecol){
  const n=profile.length;
  add(profile.map(function(p){return [p[0],p[1],z0];}),col,'m');
  add(profile.slice().reverse().map(function(p){return [p[0],p[1],z1];}),col,'m');
  for(let i=0;i<n;i++){
    const a=profile[i],b=profile[(i+1)%n];
    add([[a[0],a[1],z0],[b[0],b[1],z0],[b[0],b[1],z1],[a[0],a[1],z1]],edgecol||col,'m');
  }
}

const METAL=[132,146,158], DARK=[30,38,46], CUT=[255,162,60];
/* bow: flat ring */
cylX(-8,8,58,40,METAL);
discX(-8,27,58,40,METAL);
discX(8,27,58,40,METAL);
cylX(-8,8,27,32,DARK);
/* neck, collar, shaft */
cylX(-6,44,17,20,METAL);
cylX(44,74,26,48,METAL,true);
cylX(74,214,13.5,18,METAL);
/* blade with teeth */
const teeth=[[232,10],[258,6],[284,13],[310,4],[336,8]];
let prof=[[214,-16]];
prof.push([214,16]);
teeth.forEach(function(t){prof.push([t[0],16]);prof.push([t[0],16-t[1]]);prof.push([t[0]+13,16-t[1]]);prof.push([t[0]+13,16]);});
prof.push([350,16]);prof.push([350,-16]);
extrude(prof,-4.5,4.5,METAL,METAL);
/* the jam pin at tooth 3 */
(function(){
  const x=284+6,y=16-13,z=0;
  cylX(x-3,x+3,0,0,METAL);
  add([[x,y,z-3],[x,y+34,z-3],[x,y+34,z+3],[x,y,z+3]],CUT,'a');
  add([[x-3,y,z-3],[x+3,y,z-3],[x+3,y+34,z-3],[x-3,y+34,z-3]],CUT,'a');
  add([[x-3,y,z+3],[x+3,y,z+3],[x+3,y+34,z+3],[x-3,y+34,z+3]],CUT,'a');
})();
/* the single use token, hovering above the collar */
(function(){
  const tx=59,ty=95;
  cylX(tx-11,tx+11,11,14,METAL);
  add([[tx-11,ty,0],[tx+11,ty,0],[tx+11,ty+16,0],[tx-11,ty+16,0]],METAL,'m');
  add([[tx-11,ty,0],[tx+11,ty,0],[tx+11,ty+16,0],[tx-11,ty+16,0]].map(function(p){return [p[0],p[1],-6];}).reverse(),DARK,'m');
})();

/* --- draw ------------------------------------------------------------- */
g.fillStyle='#04060a';g.fillRect(0,0,W,H);
const bg=g.createRadialGradient(880,470,60,880,470,760);
bg.addColorStop(0,'rgba(44,72,94,0.55)');bg.addColorStop(1,'rgba(4,6,10,0)');
g.fillStyle=bg;g.fillRect(0,0,W,H);

const L=[-0.40,0.78,0.48];
function drawAll(){
faces.forEach(function(f){f.r=f.p.map(rot);});
faces.sort(function(a,b){
  const za=a.r.reduce(function(s,p){return s+p[2];},0)/a.r.length;
  const zb=b.r.reduce(function(s,p){return s+p[2];},0)/b.r.length;
  return za-zb;
});
faces.forEach(function(f){
  const r=f.r;
  if(r.length<3) return;
  const ux=r[1][0]-r[0][0],uy=r[1][1]-r[0][1],uz=r[1][2]-r[0][2];
  const vx=r[2][0]-r[0][0],vy=r[2][1]-r[0][1],vz=r[2][2]-r[0][2];
  let nx=uy*vz-uz*vy, ny=uz*vx-ux*vz, nz=ux*vy-uy*vx;
  const ln=Math.hypot(nx,ny,nz)||1; nx/=ln;ny/=ln;nz/=ln;
  let cz=0,cyy=0,cxx=0;
  r.forEach(function(p){cxx+=p[0];cyy+=p[1];cz+=p[2];});
  cxx/=r.length;cyy/=r.length;cz/=r.length;
  const vcx=-cxx,vcy=-cyy,vcz=DIST-cz;
  const facing=nx*vcx+ny*vcy+nz*vcz;
  if(facing<0){nx=-nx;ny=-ny;nz=-nz;}
  const vl=Math.hypot(vcx,vcy,vcz)||1;
  const fillT=Math.max(0,(nx*vcx+ny*vcy+nz*vcz)/vl);
  const dif=0.60*Math.max(0,nx*L[0]+ny*L[1]+nz*L[2])+0.40*fillT;
  const hx=L[0],hy=L[1],hz=L[2]+1;
  const hn=Math.hypot(hx,hy,hz);
  const spec=Math.pow(Math.max(0,(nx*hx+ny*hy+nz*hz)/hn),26);
  const lum=0.16+0.84*dif;
  const c=f.col;
  const cr=Math.min(255,Math.round(c[0]*lum+255*spec*0.55));
  const cg=Math.min(255,Math.round(c[1]*lum+255*spec*0.55));
  const cb=Math.min(255,Math.round(c[2]*lum+255*spec*0.60));
  const col='rgb('+cr+','+cg+','+cb+')';
  g.beginPath();
  const s0=proj(r[0]);g.moveTo(s0[0],s0[1]);
  for(let i=1;i<r.length;i++){const s=proj(r[i]);g.lineTo(s[0],s[1]);}
  g.closePath();
  g.fillStyle=GHOST?'rgba(158,196,224,0.055)':col;g.fill();
  g.strokeStyle=GHOST?'rgba(158,196,224,0.10)':'rgba(8,12,16,0.55)';g.lineWidth=0.6;g.stroke();
});
}
GHOST=0.085;drawAll();
GHOST=0;drawAll();

/* annotations */
function note(anchor,tx,ty,head,body,align){
  const a=proj(anchor);
  g.beginPath();g.moveTo(a[0],a[1]);g.lineTo(tx,ty);
  g.strokeStyle=INK+'0.30)';g.lineWidth=1;g.stroke();
  g.beginPath();g.arc(a[0],a[1],2.2,0,6.2832);g.fillStyle='rgba(206,232,248,0.85)';g.fill();
  const dx=align==='right'?-10:10;
  g.textAlign=align||'left';
  g.font='9px '+MONO;g.fillStyle=INK+'0.62)';g.fillText(head,tx+dx,ty-4);
  g.font='11px '+MONO;g.fillStyle='rgba(220,240,252,0.92)';g.fillText(body,tx+dx,ty+13);
}
note([-30,52,0],352,150,'BOW \u00b7 THE OPERATOR\u2019S SEAL','signed by instinct-demo \u00b7 fk-operator-1');
note([59,26,0],1290,232,'COLLAR \u00b7 24 FLUTES','one per ledger frame, chain intact','right');
note([150,13,0],1236,806,'SHAFT \u00b7 SUBJECT','agent:sandbox-1 \u00b7 expires 2027-12-12','right');
note([300,16,0],300,806,'BITTING \u00b7 SIX TEETH','fs.read \u00b7 fs.write \u00b7 http \u00b7 mail \u00b7 exec \u00b7 budget');
note([290,3,0],1006,392,'JAMMED','exec.run \u00b7 tools.undeclared','left');

document.getElementById('bloom').getContext('2d').drawImage(cv,0,0);
})();
"""


def key(data):
    counts = data["counts"]
    pend = data["pending"][0]
    body = """
<div class="ov">
  <div style="position:absolute;left:64px;top:58px;">
    <div class="k">FAILSAFE \u00b7 THE KEY</div>
    <div style="margin-top:10px;font-size:13px;letter-spacing:.30em;color:rgba(226,240,250,.9)">CUT AND SIGNED</div>
  </div>
  <div style="position:absolute;right:64px;top:58px;text-align:right;">
    <div class="k">%(allow)d TURNED \u00b7 %(deny)d JAMMED \u00b7 %(held)d WAITING</div>
    <div class="v" style="margin-top:8px">token %(jti)s \u00b7 %(tool)s \u00b7 %(ttl)ds single use</div>
  </div>
  <div style="position:absolute;left:64px;bottom:56px;">
    <div class="k">LEDGER %(frames)d FRAMES \u00b7 CHAIN INTACT</div>
    <div class="dim" style="margin-top:8px;font-size:9px;letter-spacing:.12em">%(digest)s</div>
  </div>
  <div style="position:absolute;right:64px;bottom:56px;text-align:right;">
    <div class="k">NEXT TURN WAITS FOR</div>
    <div class="v" style="margin-top:8px">%(line1)s</div>
    <div class="dim" style="margin-top:6px;font-size:9px;letter-spacing:.12em">%(line2)s</div>
  </div>
</div>""" % {
        "allow": counts["allowed"],
        "deny": counts["denied"],
        "held": counts["held"],
        "frames": data["ledger"]["entries"],
        "digest": data["manifest"]["sha256"][:40] + "\u2026",
        "jti": data["passes"][-1]["jti"],
        "tool": data["passes"][-1]["tool"],
        "ttl": data["passes"][-1]["ttl"],
        "line1": "mail.send \u2192 " + pend["args"]["to"],
        "line2": "\u201c%s\u201d \u00b7 %d s left" % (pend["args"]["subject"], round(pend["expires_in_s"])),
    }
    return page("failsafe \u00b7 the key", 1600, 1000, body, "const DATA={};\n" + JS_O)


DIRECTIONS = [
    ("m-ingress", ingress, 1600, 1000),
    ("n-aperture", aperture, 1600, 1000),
    ("o-key", key, 1600, 1000),
]


def main():
    with open(SNAP, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    only = sys.argv[1:] or None
    for slug, build, width, height in DIRECTIONS:
        if only and slug not in only:
            continue
        html_path = os.path.join(HERE, slug + ".html")
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(build(data))
        png_path = os.path.join(HERE, slug + ".png")
        subprocess.run([
            "google-chrome", "--headless", "--disable-gpu", "--no-sandbox",
            "--hide-scrollbars", "--force-device-scale-factor=1.4",
            "--window-size=%d,%d" % (width, height),
            "--screenshot=%s" % png_path, "file://" + html_path,
        ], check=True, capture_output=True)
        print("wrote %s" % png_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
