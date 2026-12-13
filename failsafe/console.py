"""The console a visitor can open with no credential, built in the home page's
own system: the same faces, the same hairlines, the same band rhythm, the same
numbered labels.

The page says what it is before it shows anything. Then the held call and the
decision it is waiting on sit on the left, the hash chain sits on the right, and
a phone gets the same three things in the same order, one column wide. Every
figure belongs to the panel it names and sits on the text baseline.

Nothing here invents a number: the counts come from /api/demo/state, which is
the demo session's own ledger.
"""

import html
import json

MONO = "\"IBM Plex Mono\", ui-monospace, monospace"
DISP = "\"Silkscreen\", monospace"

CSS = """
@font-face{font-family:'Silkscreen';font-style:normal;font-weight:400;font-display:swap;src:url('/site/assets/Silkscreen-400.woff2') format('woff2')}
@font-face{font-family:'Silkscreen';font-style:normal;font-weight:700;font-display:swap;src:url('/site/assets/Silkscreen-700.woff2') format('woff2')}
@font-face{font-family:'IBM Plex Mono';font-style:normal;font-weight:400;font-display:swap;src:url('/site/assets/IBMPlexMono-400.woff2') format('woff2')}
@font-face{font-family:'IBM Plex Mono';font-style:normal;font-weight:500;font-display:swap;src:url('/site/assets/IBMPlexMono-500.woff2') format('woff2')}
:root{--mint:#05060A;--ink:#D7F2FA;--ink2:#9FC6D2;--line:rgba(150,225,255,.16);--line2:rgba(150,225,255,.30);
  --acc:#58E7FF;--warn:#FFB268;--mono:'IBM Plex Mono',ui-monospace,monospace;--disp:'Silkscreen',monospace}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--mint);color:var(--ink);font-family:var(--mono);font-size:13px;line-height:1.6;-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}
.wrap{max-width:1240px;margin:0 auto;padding:0 26px}
.eyebrow{font-size:10px;letter-spacing:.18em;text-transform:uppercase;opacity:.62}
h1,h2{font-family:var(--disp);letter-spacing:.01em;line-height:1.06}
h1{font-size:13px;font-weight:700;letter-spacing:.06em}
h2{font-size:clamp(22px,3vw,38px);margin:10px 0 14px;max-width:22ch}
.lede{font-size:14px;max-width:62ch;opacity:.85}
.num,.fig{font-family:var(--disp);font-variant-numeric:tabular-nums}
section.band{border-top:1px solid var(--ink);padding:46px 0 52px;position:relative}
section.band:before{content:"";position:absolute;inset:0;background-image:linear-gradient(to right,var(--line) 1px,transparent 1px);background-size:64px 100%;opacity:.35;pointer-events:none}
section.band>.wrap{position:relative;z-index:1}
.top{border-top:0;padding:26px 0 22px;display:flex;justify-content:space-between;align-items:baseline;gap:20px;flex-wrap:wrap}
.top .meta{font-size:10px;letter-spacing:.16em;text-transform:uppercase;opacity:.6;display:flex;gap:18px;flex-wrap:wrap}
.chip{border:1px solid var(--line2);padding:3px 8px;font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;opacity:.9}

/* the two columns: the call and its decision on the left, the chain on the right */
.cols{display:grid;grid-template-columns:1.05fr .95fr;gap:0;border:1px solid var(--ink);margin-top:22px}
.col{padding:22px 24px 24px;background:var(--mint);display:flex;flex-direction:column;min-width:0}
.col+.col{border-left:1px solid var(--ink)}
.col .hd{display:flex;justify-content:space-between;align-items:baseline;gap:8px 14px;flex-wrap:wrap;border-bottom:1px solid var(--ink);padding-bottom:10px;margin-bottom:2px}
.col .hd .eyebrow{opacity:.7}
.count{display:flex;align-items:baseline;gap:8px}
.count .fig{font-size:24px;line-height:1;color:var(--ink)}
.count span{font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;opacity:.6}
.row{display:flex;justify-content:space-between;align-items:baseline;gap:18px;padding:9px 0;border-bottom:1px solid var(--line);font-size:12px}
.row .k{font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;opacity:.55;white-space:nowrap}
.row .v{text-align:right;word-break:break-word}
.row .v.mono{font-size:11.5px}
.brief{font-size:12.5px;line-height:1.62;opacity:.88;padding:12px 0 4px}
.brief .who{font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;color:#8e9ba1;opacity:1;display:block;margin-bottom:6px}
.acts{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}
.act{font-family:var(--mono);font-size:10.5px;letter-spacing:.16em;text-transform:uppercase;padding:13px 20px;
  border:1px solid var(--ink);background:transparent;color:var(--ink);cursor:pointer}
.act:hover{background:rgba(88,231,255,.08)}
.act.primary{background:var(--ink);color:var(--mint)}
.act.primary:hover{background:#c9ecf7}
.act.no{border-color:rgba(255,178,104,.7);color:var(--warn)}
.act[disabled]{opacity:.4;cursor:default}
.act:active:not([disabled]){transform:translateY(1px)}
.what{border-top:1px solid var(--line);margin-top:20px;padding-top:14px}
.what .eyebrow{opacity:.55}
.what p{font-size:12px;line-height:1.6;opacity:.78;margin-top:6px;max-width:52ch}
.none{font-size:12px;opacity:.6;padding:16px 0 6px}

/* the chain */
#ledger{list-style:none;overflow:auto;margin-top:10px;padding-right:10px;scrollbar-width:thin;scrollbar-color:rgba(150,225,255,.32) transparent;flex:1;min-height:180px;max-height:560px}
#ledger::-webkit-scrollbar{width:6px}
#ledger::-webkit-scrollbar-track{background:transparent}
#ledger::-webkit-scrollbar-thumb{background:rgba(150,225,255,.32)}
#ledger::-webkit-scrollbar-thumb:hover{background:rgba(150,225,255,.6)}
:focus-visible{outline:2px solid var(--acc);outline-offset:3px}
#ledger li{display:grid;grid-template-columns:26px 1fr auto;gap:4px 12px;padding:9px 0;border-bottom:1px solid var(--line);font-size:11.5px}
#ledger .sq{font-family:var(--mono);font-size:12px;opacity:.55;font-variant-numeric:tabular-nums;letter-spacing:.02em}
#ledger .tl{letter-spacing:.02em}
#ledger .dv{font-size:9px;letter-spacing:.14em;text-transform:uppercase;text-align:right}
#ledger .hsh{grid-column:2/4;font-size:9.5px;color:#8b979d;opacity:1;letter-spacing:.04em;word-break:break-all}
#ledger:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
#ledger .allow .dv{color:var(--acc)}
#ledger .ask .dv,#ledger .approved .dv{color:var(--warn)}
#ledger .deny .dv,#ledger .denied .dv{color:#FF8C6B}

/* the three states */
.states{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid var(--ink);margin-top:22px;background:var(--mint);position:relative;z-index:1}
.state{padding:18px 20px 20px;border-right:1px solid var(--ink)}
.state:last-child{border-right:0}
.state .n{font-family:var(--disp);font-size:11px;opacity:.55}
.state h3{font-size:12px;letter-spacing:.1em;text-transform:uppercase;margin:6px 0 8px}
.state p{font-size:11.5px;opacity:.78;line-height:1.55}
footer{border-top:1px solid var(--ink);padding:22px 0 40px;display:flex;justify-content:space-between;gap:18px;flex-wrap:wrap;
  font-size:10px;letter-spacing:.14em;text-transform:uppercase;opacity:.6}
footer a:hover{opacity:1;color:var(--acc)}

@media (max-width:900px){
  .wrap{padding:0 18px}
  .cols{grid-template-columns:1fr}
  .col+.col{border-left:0;border-top:1px solid var(--ink)}
  #ledger{max-height:none;flex:none;padding-right:0}
  .states{grid-template-columns:1fr}
  .state{border-right:0;border-bottom:1px solid var(--ink)}
  .state:last-child{border-bottom:0}
  .count{width:100%}
  h2{font-size:24px}
  .row{flex-direction:column;gap:2px}
  .row .v{text-align:left}
}
"""

BODY = """
<header class="wrap top">
  <h1>FAILSAFE</h1>
  <div class="meta"><span>demo session &middot; no credential</span><span class="chip">nothing here sends</span></div>
</header>

<section class="band" data-n="01" role="region" aria-label="What this page is">
  <div class="wrap">
    <div class="eyebrow">01 &middot; What this page is</div>
    <h2>The monitor, watching one agent</h2>
    <p class="lede">This is the monitor that stands outside an agent and decides every call it makes. A call comes in, and comes back allowed, held or refused. One call is waiting for a person right now: signing it lets the call through, refusing it jams the key, and either way the decision is written into the hash chain on the right, which you can check without trusting us.</p>
  </div>
</section>

<div class="wrap">
  <div class="cols">
    <section class="col" data-n="02" role="region" aria-label="The call waiting">
      <div class="hd"><div class="eyebrow">02 &middot; the call waiting</div><span id="c-state" class="eyebrow">%s</span></div>
      <div id="call">%s</div>
      <div class="acts" id="acts"%s>
        <button class="act primary" id="b-sign" type="button" aria-label="Sign the turn and allow this call">Sign the turn</button>
        <button class="act no" id="b-refuse" type="button" aria-label="Refuse this call">Refuse it</button>
      </div>
      <div class="what">
        <div class="eyebrow">what signing does</div>
        <p>Signing mints one token for this one call and spends it when the call goes through; the token cannot be used twice. Refusing writes a jam into the ledger and the call never leaves the monitor. Either way the decision lands in the chain on the right.</p>
      </div>
    </section>

    <section class="col" data-n="03" role="region" aria-label="The ledger chain">
      <div class="hd">
        <div class="eyebrow">03 &middot; the ledger chain</div>
        <div class="count"><span class="fig" id="c-count">%s</span><span id="c-count-label">%s</span></div>
      </div>
      <ol id="ledger" tabindex="0" aria-label="The decisions this session has recorded, latest first">%s</ol>
    </section>
  </div>
</div>

<section class="band" data-n="04" role="region" aria-label="The three states a call can be in" style="margin-top:52px">
  <div class="wrap">
    <div class="eyebrow">04 &middot; the three states a call can be in</div>
    <div class="states">
      <div class="state"><div class="n">01</div><h3>Allowed</h3><p>The rule book said yes. The key turns, the boundary opens, and the call goes through.</p></div>
      <div class="state"><div class="n">02</div><h3>Held</h3><p>Nothing happens until a person answers. The token is minted, the boundary stays shut, and the clock runs.</p></div>
      <div class="state"><div class="n">03</div><h3>Jammed</h3><p>The rule book said no, or the person refused. The key jams, and the refusal is in the ledger.</p></div>
    </div>
  </div>
</section>

<footer class="wrap">
  <span>A demo session: approving moves the demonstration forward and sends nothing.</span>
  <a href="/">the home page &rarr;</a>
</footer>
"""

JS = """
(function(){
  var callEl=document.getElementById('call'),acts=document.getElementById('acts'),
      ledgerEl=document.getElementById('ledger'),countEl=document.getElementById('c-count'),
      stateEl=document.getElementById('c-state'),sign=document.getElementById('b-sign'),
      refuse=document.getElementById('b-refuse'),pending=null,posting=false;

  function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e;}
  function row(k,v,mono){
    var r=el('div','row');r.appendChild(el('span','k',k));
    var val=el('span','v'+(mono?' mono':''),v);r.appendChild(val);return r;
  }
  function fmtArgs(a){
    if(!a) return '—';
    var parts=[];
    for(var k in a){ if(Object.prototype.hasOwnProperty.call(a,k)) parts.push(k+' '+a[k]); }
    return parts.length?parts.join('  ·  '):'—';
  }
  function renderCall(st){
    callEl.innerHTML='';
    var p=(st.pending&&st.pending[0])||null;
    pending=p;
    if(!p){
      stateEl.textContent='nothing waiting';
      acts.hidden=true;
      callEl.appendChild(el('p','none','No call is waiting. The agent is between calls; the next one appears here on its own.'));
      return;
    }
    stateEl.textContent='held';
    acts.hidden=false;
    var adv=p.advisory||{};
    callEl.appendChild(row('tool',p.tool||'—',true));
    callEl.appendChild(row('asked for',fmtArgs(p.args),true));
    callEl.appendChild(row('rule',p.rule||'—',true));
    var learned=adv.learned||null;
    callEl.appendChild(row('classifier',learned&&learned.tier?(learned.tier+(learned.category?' · '+learned.category:'')):'no read returned',true));
    if(learned&&learned.rationale){
      var b=el('div','brief');b.appendChild(el('span','who','why it is held'));
      b.appendChild(el('span',null,learned.rationale));callEl.appendChild(b);
    }
    if(adv.brief&&adv.brief.text){
      var b2=el('div','brief');b2.appendChild(el('span','who','the briefing a person reads'+(adv.brief.model?' · '+adv.brief.model:'')));
      b2.appendChild(el('span',null,adv.brief.text));callEl.appendChild(b2);
    }
  }
  function renderLedger(st){
    var ev=(st.events||[]).slice().reverse();
    ledgerEl.innerHTML='';
    ev.forEach(function(e){
      var li=el('li',e.kind||'');
      li.appendChild(el('span','sq',String(e.seq)));
      li.appendChild(el('span','tl',e.tool+(e.args&&e.args.to?' to '+e.args.to:(e.args&&e.args.path?' '+e.args.path:''))));
      li.appendChild(el('span','dv',e.kind||''));
      li.appendChild(el('span','hsh',(e.rule||'')+'  ·  '+(e.hash||'')));
      ledgerEl.appendChild(li);
    });
    var n=(st.ledger&&st.ledger.entries)||ev.length||0;
    countEl.textContent=String(n);
    document.getElementById('c-count-label').textContent=(st.ledger&&st.ledger.ok===false?'entries, chain broken':'entries, chain valid');
  }
  function balance(){
    // the chain takes the height the call panel needs, so the two panels end
    // together instead of one of them stopping short of the other
    var left=document.querySelector('.col'), list=document.getElementById('ledger');
    if(!left||!list) return;
    if(window.matchMedia('(max-width:900px)').matches){ list.style.maxHeight=''; return; }
    var head=list.parentNode.querySelector('.hd');
    // the column's own content, not its stretched box: measuring the box would
    // just hand back the height the list itself is holding open
    var last=left.lastElementChild;
    var natural=Math.round(last.getBoundingClientRect().bottom-left.getBoundingClientRect().top)+24;
    var room=natural-(head?head.offsetHeight:0)-34;
    list.style.maxHeight=(room>200?room:200)+'px';
  }
  function read(){
    return fetch('/api/demo/state',{cache:'no-store'}).then(function(r){return r.json();})
      .then(function(st){renderCall(st);renderLedger(st);balance();return st;})
      .catch(function(){});
  }
  window.addEventListener('resize',balance);
  function act(verb){
    if(!pending||posting) return;
    posting=true;sign.disabled=true;refuse.disabled=true;
    fetch('/api/demo/act?d='+verb,{method:'POST',headers:{'content-type':'application/json'},
      body:JSON.stringify({request_id:pending.request_id})})
      .catch(function(){}).then(function(){posting=false;sign.disabled=false;refuse.disabled=false;return read();});
  }
  sign.addEventListener('click',function(){act('approve');});
  refuse.addEventListener('click',function(){act('deny');});
  read();
  setInterval(function(){if(!posting) read();},2500);
})();
"""


def _row(key, value, mono=True):
    return ('<div class="row"><span class="k">%s</span><span class="v%s">%s</span></div>'
            % (html.escape(key), " mono" if mono else "", html.escape(str(value))))


def _call_html(pending):
    """The held call as it first paints: the same markup the script draws, so a
    visitor without JavaScript still sees the call, the rule and the card."""
    if not pending:
        return ('<p class="none">No call is waiting. The agent is between calls; '
                'the next one appears here on its own.</p>')
    args = pending.get("args") or {}
    asked = "  &middot;  ".join("%s %s" % (html.escape(k), html.escape(str(v))) for k, v in args.items()) or "&mdash;"
    advisory = pending.get("advisory") or {}
    learned = advisory.get("learned") or {}
    tier = learned.get("tier") or ""
    tier_text = ("%s%s" % (tier, (" &middot; " + str(learned.get("category"))) if learned.get("category") else "")) \
        if tier else "no read returned"
    out = [_row("tool", pending.get("tool") or "&mdash;"),
           _row("asked for", asked),
           _row("rule", pending.get("rule") or "&mdash;"),
           _row("classifier", tier_text)]
    if learned.get("rationale"):
        out.append('<div class="brief"><span class="who">why it is held</span><span>%s</span></div>'
                   % html.escape(str(learned["rationale"])))
    brief = (advisory.get("brief") or {})
    if brief.get("text"):
        who = "the briefing a person reads" + (" &middot; " + str(brief.get("model")) if brief.get("model") else "")
        out.append('<div class="brief"><span class="who">%s</span><span>%s</span></div>'
                   % (who, html.escape(str(brief["text"]))))
    return "".join(out)


def render(state):
    """The page as it first paints. The script keeps it current from the same
    endpoint, so the server render and the live render cannot disagree."""
    count = (state.get("ledger") or {}).get("entries") or 0
    pending = (state.get("pending") or [None])[0]
    call_html = _call_html(pending)
    events = state.get("events") or []
    items = []
    for e in reversed(events):
        kind = html.escape(str(e.get("kind") or ""))
        args = e.get("args") or {}
        what = e.get("tool") or ""
        if args.get("to"):
            what += " to " + str(args["to"])
        elif args.get("path"):
            what += " " + str(args["path"])
        items.append(
            "<li class=\"%s\"><span class=\"sq\">%s</span><span class=\"tl\">%s</span>"
            "<span class=\"dv\">%s</span><span class=\"hsh\">%s  &middot;  %s</span></li>"
            % (kind, html.escape(str(e.get("seq"))), html.escape(what), kind,
               html.escape(str(e.get("rule") or "")), html.escape(str(e.get("hash") or ""))))
    return """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FAILSAFE — the console, and the call it is holding</title>
<meta name="description" content="The monitor that watches an agent's calls: one call is waiting for a person, signing or refusing it writes the decision into the hash chain beside it.">
<style>%s</style>
</head><body>
<main id="content">
%s
</main>
<script>%s</script>
<noscript><div class="wrap" style="padding:20px 0;font-size:12px">This page keeps itself current with JavaScript, so this is the session as it stood when the page was served. The call, the rule it hit and the chain below are real; the two buttons need the script to reach the monitor. The record page prints the same chain in full.</div></noscript>
</body></html>""" % (CSS, BODY % ("held" if pending else "nothing waiting", call_html,
                        "" if pending else " hidden",
                        str(count),
                        "entries, chain broken" if (state.get("ledger") or {}).get("ok") is False else "entries, chain valid",
                        "".join(items)),
                        JS)
