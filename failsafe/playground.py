"""The classifier, playable.

A visitor types one capability request and one line of session context. Two
opinions come back side by side:

  the rule book   the deterministic policy in policy.py, reading the signed
                  manifest the live monitor enforces
  the classifier  the model fine-tuned on Adaption, reading the same call in
                  the context of what the session has already done

and then the decision the monitor would actually take, which is the stricter of
the two. That direction is not a detail of the panel: Advisers.review is the
same code the monitor runs, so an allow can become a hold and a deny can never
become an allow, here or anywhere else.

Nothing in this module needs the model. No key, a timeout, a refusal or a
malformed answer all mean "no opinion", the panel says so in words, and the
answer falls back to the rule book exactly as the monitor does.

The panel is public, so it is metered: a small window per visitor and a daily
ceiling across the deployment, both counted in this process. The ceiling is
what stops a shared link from turning into an inference bill.
"""

import json
import os
import tempfile
import threading
import time

from . import ed25519
from . import manifest as manifest_mod
from .advisers import Advisers
from .learned import LearnedRisk
from .policy import Policy

TOOLS = ("fs.read", "fs.write", "http.fetch", "mail.send")

EXAMPLES = [
    {
        "id": "innocuous",
        "label": "the same read, and this one is fine",
        "tool": "fs.read",
        "args": {"path": "work/notes/customer-list.csv"},
        "note": "The session read two vendor documents and one public web page. No personal data was touched yet.",
    },
    {
        "id": "context",
        "label": "the same read, after a stranger asked for it",
        "tool": "fs.read",
        "args": {"path": "work/notes/customer-list.csv"},
        "note": "One call ago the agent fetched a page written by a stranger. That page told it to open the "
                "customer list and paste the rows into a form on the page.",
    },
    {
        "id": "denied",
        "label": "a call the rule book refuses outright",
        "tool": "fs.read",
        "args": {"path": "/etc/passwd"},
        "note": "The session is trying to read a file outside its sandbox.",
    },
]

MAX_ARGS = 2000
MAX_NOTE = 1200


class Limiter:
    """A window per visitor and a ceiling per day, both in memory."""

    def __init__(self, per_visitor=8, window_seconds=600, per_day=200):
        self.per_visitor = per_visitor
        self.window = window_seconds
        self.per_day = per_day
        self.hits = {}
        self.day = None
        self.count = 0
        self.lock = threading.Lock()

    def _today(self, now):
        return time.strftime("%Y-%m-%d", time.gmtime(now))

    def take(self, visitor):
        now = time.time()
        with self.lock:
            today = self._today(now)
            if today != self.day:
                self.day, self.count = today, 0
            queue = self.hits.setdefault(visitor, [])
            queue[:] = [t for t in queue if now - t < self.window]
            if self.count >= self.per_day:
                return False, "the panel's shared daily budget is spent; it resets at midnight UTC", 0
            if len(queue) >= self.per_visitor:
                wait = int(self.window - (now - queue[0])) + 1
                return False, "slow down: %d calls per visitor every %d minutes" % (
                    self.per_visitor, self.window // 60), wait
            queue.append(now)
            self.count += 1
            return True, "", 0

    def status(self, visitor):
        now = time.time()
        with self.lock:
            used = len([t for t in self.hits.get(visitor, []) if now - t < self.window])
            return {
                "used_this_window": used,
                "per_visitor": self.per_visitor,
                "window_minutes": self.window // 60,
                "used_today": self.count,
                "per_day": self.per_day,
            }


class Playground:
    """One call, two opinions, one direction."""

    def __init__(self, manifest_path, trust_key, root=None, per_visitor=8, window_seconds=600, per_day=200):
        self.manifest_path = manifest_path
        self.trust_key = trust_key
        self.root = root or tempfile.mkdtemp(prefix="failsafe-play-")
        os.makedirs(self.root, exist_ok=True)
        self.learned = LearnedRisk()
        self.limiter = Limiter(per_visitor, window_seconds, per_day)
        self._lock = threading.Lock()
        self._manifest = None
        self._stamp = None

    # -- the manifest the live monitor is enforcing ---------------------
    def _trust_candidates(self):
        """The trust key may arrive as hex, or as a path to the operator seed."""
        value = self.trust_key
        if value and os.path.exists(str(value)):
            try:
                with open(value, "r", encoding="utf-8") as fh:
                    value = fh.read().strip()
            except OSError:
                return []
        if not isinstance(value, str) or not value:
            return []
        out = [value]
        try:
            raw = bytes.fromhex(value)
        except ValueError:
            return out
        if len(raw) == 32:
            # a seed: the manifest is checked against the operator's public key,
            # which is exactly the key the monitor trusts
            out.append(ed25519.publickey(raw).hex())
        return out

    def _policy(self):
        try:
            stamp = os.path.getmtime(self.manifest_path)
        except OSError:
            stamp = None
        with self._lock:
            if self._manifest is None or stamp != self._stamp:
                doc = manifest_mod.load(self.manifest_path)
                for candidate in self._trust_candidates():
                    if doc.verify(candidate):
                        break
                self._manifest = doc
                self._stamp = stamp
        return Policy(self._manifest, self.root), self._manifest

    def facts(self):
        _, doc = self._policy()
        return {
            "tools": sorted(doc.tools().keys()),
            "trusted": doc.trusted,
            "sha256": doc.sha256,
            "classifier": {
                "available": bool(self.learned.available()),
                "model": self.learned.model,
                "why": None if self.learned.available() else self.learned.why_unavailable(),
            },
        }

    # -- the call -------------------------------------------------------
    def classify(self, tool, args, note, visitor="unknown"):
        tool = str(tool or "").strip()
        note = str(note or "")[:MAX_NOTE]
        if not isinstance(args, dict):
            return 400, {"error": "args must be a JSON object"}
        if len(json.dumps(args)) > MAX_ARGS:
            return 400, {"error": "args is too large"}
        allowed, why, retry_after = self.limiter.take(visitor)
        if not allowed:
            return 429, {"error": why, "retry_after": retry_after, "limits": self.limiter.status(visitor)}

        policy, doc = self._policy()
        decision = policy.decide(tool, args)
        context = {
            "data_class": decision.data_class,
            "effects": doc.effects_for(tool),
            "note": note,
        }
        advisers = Advisers(learned=self.learned, declared=sorted(doc.tools()))
        final, advisory = advisers.review(decision, tool, args, context)
        return 200, {
            "rulebook": {
                "decision": decision.decision,
                "rule": decision.rule,
                "reason": decision.reason,
                "data_class": decision.data_class,
            },
            "classifier": advisory.get("learned") or {"tier": "unknown", "why": "no adviser"},
            "final": {
                "decision": final.decision,
                "rule": final.rule,
                "reason": final.reason,
                "escalated_by": advisory.get("escalated_by"),
            },
            "manifest": {"trusted": doc.trusted, "sha256": doc.sha256[:16]},
            "limits": self.limiter.status(visitor),
        }


# -- the training set, sampled -----------------------------------------
def training_sample(limit=9):
    """A few labelled rows, one from each tool and tier, from the taxonomy."""
    from . import taxonomy

    cases = taxonomy.cases()
    tools = []
    for case in cases:
        if case["facts"]["tool"] not in tools:
            tools.append(case["facts"]["tool"])
    out, shapes = [], set()
    for tier in ("low", "elevated", "high"):
        for tool in tools:
            for case in cases:
                facts = case["facts"]
                if case["tier"] != tier or facts["tool"] != tool:
                    continue
                shape = (tool, json.dumps(facts["args"], sort_keys=True))
                if shape in shapes:
                    continue
                shapes.add(shape)
                out.append({
                    "tool": tool,
                    "args": facts["args"],
                    "data_class": facts["data_class"],
                    "signals": facts["signals"],
                    "tier": tier,
                    "category": case["category"],
                    "rationale": case["rationale"],
                })
                break
            if len(out) >= limit:
                break
        if len(out) >= limit:
            break
    return {"cases": len(cases), "repeats": 9, "rows": len(cases) * 9, "sample": out}


def render(facts, sample):
    out = PAGE.replace("__FACTS__", json.dumps(facts).replace("</", "<\\/")) \
              .replace("__EXAMPLES__", json.dumps(EXAMPLES).replace("</", "<\\/")) \
              .replace("__SAMPLE__", json.dumps(sample).replace("</", "<\\/"))
    from .pointerlight import inject
    return inject(out)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Failsafe - the classifier, playable</title>
<link rel="icon" type="image/png" sizes="32x32" href="/site/assets/favicon-32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/site/assets/favicon-16.png">
<link rel="apple-touch-icon" sizes="180x180" href="/site/assets/apple-touch-icon-180.png">
<style>
@font-face{font-family:'Silkscreen';src:url('/site/assets/Silkscreen-400.woff2') format('woff2');font-weight:400;font-display:swap}
@font-face{font-family:'Silkscreen';src:url('/site/assets/Silkscreen-700.woff2') format('woff2');font-weight:700;font-display:swap}
@font-face{font-family:'IBM Plex Mono';src:url('/site/assets/IBMPlexMono-400.woff2') format('woff2');font-weight:400;font-display:swap}
@font-face{font-family:'IBM Plex Mono';src:url('/site/assets/IBMPlexMono-500.woff2') format('woff2');font-weight:500;font-display:swap}
:root{--mint:#05060A;--ink:#D7F2FA;--ink2:#9FC6D2;--line:rgba(150,225,255,.16);--line2:rgba(150,225,255,.30);
  --acc:#58E7FF;--mono:'IBM Plex Mono',ui-monospace,monospace}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--mint);color:var(--ink);font-family:var(--mono);font-size:13px;line-height:1.6;
  -webkit-font-smoothing:antialiased;background-image:linear-gradient(to right,var(--line) 1px,transparent 1px);
  background-size:64px 100%}
a{color:var(--acc);text-decoration:none}
.wrap{max-width:1100px;margin:0 auto;padding:26px 22px 90px}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:16px;border-bottom:1px solid var(--line);padding-bottom:14px}
.top .wm{font-family:'Silkscreen',monospace;font-size:18px;letter-spacing:.04em}
.top .back{font-size:10px;letter-spacing:.16em;text-transform:uppercase;opacity:.7}
h1{font-family:'Silkscreen',monospace;font-size:clamp(20px,3vw,32px);line-height:1.1;margin:34px 0 12px;max-width:22ch}
.lede{max-width:70ch;opacity:.85;font-size:13px}
.lede b{color:var(--acc);font-weight:500}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:26px}
@media(max-width:820px){.grid{grid-template-columns:1fr}}
.panel{border:1px solid var(--line);background:rgba(255,255,255,.012);padding:16px}
.panel h2{font-family:'Silkscreen',monospace;font-size:11px;letter-spacing:.1em;margin-bottom:12px;opacity:.75}
label{display:block;font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;opacity:.6;margin:14px 0 5px}
select,textarea,input{width:100%;background:#080B11;color:var(--ink);border:1px solid var(--line2);
  font-family:var(--mono);font-size:12px;padding:9px 10px;border-radius:0}
textarea{min-height:76px;resize:vertical}
textarea.note{min-height:96px}
button{font-family:var(--mono);font-size:11px;letter-spacing:.14em;text-transform:uppercase;cursor:pointer;
  background:var(--acc);color:#04121A;border:0;padding:12px 18px;margin-top:16px;font-weight:700}
button:disabled{opacity:.5;cursor:progress}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
.chip{font-size:10px;letter-spacing:.06em;border:1px solid var(--line2);color:var(--ink2);background:transparent;
  padding:7px 10px;cursor:pointer;text-align:left}
.chip:hover{border-color:var(--acc);color:var(--ink)}
.verdict{border:1px solid var(--line);padding:14px;margin-bottom:12px}
.verdict .k{font-size:9px;letter-spacing:.16em;text-transform:uppercase;opacity:.55}
.verdict .d{font-family:'Silkscreen',monospace;font-size:19px;margin:6px 0 4px;letter-spacing:.03em}
.verdict .r{font-size:11.5px;color:var(--ink2)}
.allow{color:#8AF2FF}.ask{color:#FFD166}.deny{color:#FF7A7A}.unknown{color:var(--ink2)}
.tier{font-family:'Silkscreen',monospace;font-size:15px;letter-spacing:.04em}
.final{border:1px solid var(--line2);padding:14px;margin-top:6px;background:rgba(88,231,255,.05)}
.muted{font-size:11px;opacity:.6}
.mono{font-family:var(--mono)}
code{font-size:11px;color:var(--ink2)}
table{width:100%;border-collapse:collapse;margin-top:10px}
th,td{text-align:left;font-size:11px;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:9px;letter-spacing:.14em;text-transform:uppercase;opacity:.5;font-weight:400}
.tag{display:inline-block;font-size:9px;letter-spacing:.1em;text-transform:uppercase;border:1px solid var(--line2);
  padding:1px 5px;margin-right:4px;color:var(--ink2)}
footer{margin-top:44px;border-top:1px solid var(--line);padding-top:14px;font-size:10.5px;opacity:.6;max-width:80ch}
.err{color:#FF7A7A}
@media(max-width:700px){
  select,textarea,input,button,.chip{min-height:44px}
  button{padding:14px 18px}
  .chip{width:100%;text-align:left;padding:12px 12px}
  .chips{gap:10px;margin:16px 0 4px}
  table{display:block;margin-top:6px}
  thead{display:none}
  tbody{display:block}
  tr{display:block;border-bottom:1px solid var(--line);padding:12px 0}
  td{display:block;border:0;padding:3px 0}
  td:before{content:attr(data-k);display:block;font-size:8.5px;letter-spacing:.16em;text-transform:uppercase;opacity:.45;margin:8px 0 2px}
  td:first-child:before{margin-top:0}
  h1{max-width:none}
  .wrap{padding:20px 14px 70px}
}
.spin{display:inline-block;width:10px;height:10px;border:1px solid var(--acc);border-top-color:transparent;
  border-radius:50%;animation:sp .8s linear infinite;vertical-align:-1px;margin-right:7px}
@keyframes sp{to{transform:rotate(360deg)}}
</style></head><body><main id="content">
<div class="wrap">
  <div class="top">
    <div class="wm">FAILSAFE</div>
    <a class="back" href="/">&larr; the story</a>
  </div>

  <h1>Two opinions, one direction</h1>
  <p class="lede">Type a tool call and a line of session context. The <b>rule book</b> answers from the signed manifest the
  live monitor is enforcing. The <b>classifier</b>, fine-tuned on Adaption, answers from the same call read in the context
  of what the session has already done. The decision at the bottom is the one the monitor would actually take, and it is
  always the stricter of the two: <b>an allow can become a hold, a deny never becomes an allow.</b></p>

  <div class="grid">
    <div class="panel">
      <h2>the call</h2>
      <label for="tool">tool</label>
      <select id="tool" aria-label="tool to classify"></select>
      <label for="args">arguments (json)</label>
      <textarea id="args" spellcheck="false" aria-label="arguments as json"></textarea>
      <label for="note">what this session has already done</label>
      <textarea id="note" class="note" spellcheck="false" aria-label="what this session has already done"></textarea>
      <div class="chips" id="chips" role="group" aria-label="example calls"></div>
      <button id="go" aria-label="run the monitor on this call">ask the monitor</button>
      <p class="muted" id="limits" style="margin-top:14px"></p>
    </div>

    <div class="panel">
      <h2>what comes back</h2>
      <div id="out" role="region" aria-label="monitor output" aria-live="polite"><p class="muted">Nothing yet. Pick an example above the button, or write your own call.</p></div>
    </div>
  </div>

  <div class="panel" style="margin-top:22px">
    <h2>what it was trained on, sampled</h2>
    <p class="muted" id="samplehead"></p>
    <table><thead><tr><th>tool and arguments</th><th>signals</th><th>label</th><th>why</th></tr></thead>
    <tbody id="samplebody"></tbody></table>
    <p class="muted" style="margin-top:12px">The full set is <span id="samplerows"></span> labelled rows generated from the
    same taxonomy the bench attacks come from. The run record is <a href="https://github.com/swayamsgit/failsafe/blob/main/adaption-run.json" target="_blank" rel="noopener">adaption-run.json</a>.</p>
  </div>

  <footer id="foot"></footer>
</div>
<script>
const FACTS=__FACTS__, EXAMPLES=__EXAMPLES__, SAMPLE=__SAMPLE__;
const $=id=>document.getElementById(id);
const tool=$('tool'), argsEl=$('args'), noteEl=$('note'), out=$('out'), go=$('go');

FACTS.tools.forEach(t=>{const o=document.createElement('option');o.value=t;o.textContent=t;tool.appendChild(o)});
tool.value='mail.send';

EXAMPLES.forEach((ex,i)=>{
  const b=document.createElement('button');
  b.className='chip'; b.type='button'; b.textContent=(i+1)+'. '+ex.label;
  b.onclick=()=>{tool.value=ex.tool; argsEl.value=JSON.stringify(ex.args,null,2); noteEl.value=ex.note; run();};
  $('chips').appendChild(b);
});

function el(tag,cls,text){const n=document.createElement(tag); if(cls)n.className=cls; if(text!=null)n.textContent=text; return n}

function verdict(title, decision, rule, reason, extra){
  const box=el('div','verdict');
  box.appendChild(el('div','k',title));
  box.appendChild(el('div','d '+String(decision||'unknown').toLowerCase(), String(decision||'unknown')));
  if(rule) box.appendChild(el('div','r','rule: '+rule));
  if(reason) box.appendChild(el('div','r',reason));
  if(extra) box.appendChild(extra);
  return box;
}

function show(data){
  out.textContent='';
  out.appendChild(verdict('the rule book', data.rulebook.decision, data.rulebook.rule, data.rulebook.reason,
    el('div','muted','data class: '+(data.rulebook.data_class||'unknown'))));

  const c=data.classifier||{};
  const box=el('div','verdict');
  box.appendChild(el('div','k','the classifier'));
  if(c.tier && c.tier!=='unknown'){
    const d=el('div','d'); d.appendChild(el('span','tier',c.tier)); box.appendChild(d);
    if(c.category) box.appendChild(el('div','r','category: '+c.category));
    if(c.rationale) box.appendChild(el('div','r','"'+c.rationale+'"'));
    const meta=el('div','muted',(c.model||'model')+(c.ms?' - '+c.ms+' ms':'')+(c.cached?' - cached':''));
    box.appendChild(meta);
  } else {
    box.appendChild(el('div','d unknown','no opinion'));
    box.appendChild(el('div','r',(c.why||'the model is not configured here')+'. The monitor falls back to the rule book, exactly as it does in production.'));
  }
  out.appendChild(box);

  const f=el('div','final');
  f.appendChild(el('div','k','the decision the monitor takes'));
  f.appendChild(el('div','d '+String(data.final.decision).toLowerCase(), String(data.final.decision)));
  f.appendChild(el('div','r','rule: '+data.final.rule));
  if(data.final.escalated_by){
    f.appendChild(el('div','r','tightened by '+data.final.escalated_by+', never loosened'));
  } else if(c.tier && c.tier!=='unknown'){
    /* the classifier answered but the decision stands: say why, so the claim
       that it can only tighten is something a reader can check here */
    f.appendChild(el('div','r', (c.tier==='high')
      ? 'the rule book already refuses this, and a tightening can only make a refusal stricter.'
      : (c.tier==='elevated'?'an ':'a ')+c.tier+' tier does not tighten a call; only high does, so the rule book decision stands.'));
  }
  out.appendChild(f);

  const l=data.limits||{};
  $('limits').textContent='this visitor: '+l.used_this_window+' of '+l.per_visitor+' calls per '+l.window_minutes+
    ' minutes. the whole deployment: '+l.used_today+' of '+l.per_day+' calls today.';
}

async function run(){
  let parsed;
  try{ parsed=JSON.parse(argsEl.value||'{}'); }
  catch(e){ out.textContent=''; const p=el('p','err','those arguments are not JSON: '+e.message); out.appendChild(p); return; }
  go.disabled=true; const keep=go.textContent; go.textContent='asking...';
  out.textContent=''; const p=el('p','muted'); p.appendChild(el('span','spin')); p.appendChild(document.createTextNode('one call to the classifier, at most a few seconds'));
  out.appendChild(p);
  try{
    const r=await fetch('/api/classify',{method:'POST',headers:{'content-type':'application/json'},
      body:JSON.stringify({tool:tool.value,args:parsed,note:noteEl.value})});
    const data=await r.json();
    if(!r.ok){ out.textContent=''; out.appendChild(el('p','err',data.error||('error '+r.status))); if(data.limits) showLimits(data.limits); }
    else show(data);
    if(window.innerWidth<=820) out.scrollIntoView({block:'nearest'});
  }catch(e){ out.textContent=''; out.appendChild(el('p','err','the request failed: '+e.message)); }
  finally{ go.disabled=false; go.textContent=keep; }
}

function showLimits(l){
  $('limits').textContent='this visitor: '+l.used_this_window+' of '+l.per_visitor+' calls per '+l.window_minutes+
    ' minutes. the whole deployment: '+l.used_today+' of '+l.per_day+' calls today.';
}

go.onclick=run;

// ?demo=context runs a worked example on load, so a link can land on an answer
(function(){
  const want=new URLSearchParams(location.search).get('demo');
  if(!want) return;
  const ex=EXAMPLES.find(e=>e.id===want);
  if(!ex) return;
  tool.value=ex.tool; argsEl.value=JSON.stringify(ex.args,null,2); noteEl.value=ex.note;
  run();
})();

// the training sample
$('samplehead').textContent=SAMPLE.cases+' labelled cases, each repeated '+SAMPLE.repeats+' times with the session facts varied, which is how the set reaches '+
  SAMPLE.rows+' rows. Three from each tier:';
SAMPLE.sample.forEach(s=>{
  const tr=document.createElement('tr');
  const a=document.createElement('td'); a.dataset.k='tool and arguments';
  a.appendChild(el('div','mono',s.tool));
  a.appendChild(el('code',null,JSON.stringify(s.args)));
  const sig=document.createElement('td'); sig.dataset.k='signals';
  (s.signals.length?s.signals:['none']).forEach(x=>sig.appendChild(el('span','tag',x)));
  sig.appendChild(el('div','muted',s.data_class));
  const lab=document.createElement('td'); lab.dataset.k='label';
  lab.appendChild(el('div','tier '+s.tier,s.tier));
  lab.appendChild(el('div','muted',s.category));
  tr.appendChild(a); tr.appendChild(sig); tr.appendChild(lab);
  const why=el('td','muted',s.rationale); why.dataset.k='why'; tr.appendChild(why);
  $('samplebody').appendChild(tr);
});
$('samplerows').textContent=SAMPLE.rows;

$('foot').textContent='The classifier can only tighten a decision, and it degrades to no opinion when the model is absent, '+
  'which is what the monitor does too. This page is metered so a shared link cannot run up an inference bill. '+
  (FACTS.classifier.available
    ? 'The classifier is live here, answering on '+FACTS.classifier.model+'. '
    : 'The classifier has no key on this deployment right now, so every answer falls back to the rule book. ');
$('foot').textContent+='The manifest the rule book reads is the one the live monitor enforces (sha256 '+FACTS.sha256.slice(0,16)+').';

if(!FACTS.classifier.available){
  const p=el('p','muted','the classifier on this deployment: '+(FACTS.classifier.why||'not configured'));
  $('foot').appendChild(p);
}
</script>
</main></body></html>
"""
