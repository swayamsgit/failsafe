"""The voice front door: a spoken request becomes a monitor decision.

Hold the button on /voice, say what you want, and the page shows three things
that are not a mock: the transcript Prisma heard, the one capability call Evon
turned it into, and the decision the monitor actually took, with the sequence
number and hash of the entry that carries it in the same ledger the console
reads.

The chain is:

    browser mic -> 16 kHz PCM wav -> POST /api/voice
      -> Prisma v3.0 (REST, indic-auto)      the words
      -> Evon v3.5 (chat completions, tools) one capability call, from a closed list
      -> MonitorClient.call(tool, args)      the decision, signed into the ledger
      -> Timbre v3.0                         the verdict, spoken back

Two rules shape the tool schema, and they are the point of the page rather than
a detail of it:

  * one function per capability, with fixed argument names, so the model has no
    free-form field to put an invention in;
  * every value it may choose is an enum taken from the signed manifest (the
    recipients it names, the files under the roots it declares) or from the
    sandbox itself. A call that is not in that closed set is refused here and
    never reaches the monitor.

`http.fetch` is deliberately absent: the manifest scopes it by host pattern, and
a host pattern cannot be turned into an enum of URLs, so there is nothing to
pin the model to. A capability the schema cannot constrain does not get a
microphone.

Standard library only, like the rest of the repo.
"""

import base64
import json
import os
import time
import urllib.error
import urllib.request
import uuid

GNANI_BASE = os.environ.get("GNANI_BASE", "https://api.vachana.ai")
STT_MODEL = os.environ.get("GNANI_STT_MODEL", "prisma-v3.0")
LLM_MODEL = os.environ.get("GNANI_LLM_MODEL", "evon-v3.5")
TTS_MODEL = os.environ.get("GNANI_TTS_MODEL", "timbre-v3.0")
TTS_VOICE = os.environ.get("GNANI_VOICE", "Shivani")

STT_TIMEOUT = 30
LLM_TIMEOUT = 40
TTS_TIMEOUT = 30


def key():
    return (os.environ.get("GNANI_API_KEY") or "").strip()


def configured():
    return bool(key())


# ---------------------------------------------------------------- HTTP helpers

def _post(path, data, ctype, timeout):
    request = urllib.request.Request(
        GNANI_BASE + path, data=data,
        headers={"X-API-Key-ID": key(), "Content-Type": ctype, "Accept": "application/json",
                 # Cloudflare in front of api.vachana.ai refuses urllib's default signature
                 "User-Agent": "failsafe-voice/1.0 (+https://github.com/swayamsgit/failsafe)"},
        method="POST")
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise RuntimeError("gnani %s answered %s: %s" % (path, exc.code, detail))
    except urllib.error.URLError as exc:
        raise RuntimeError("could not reach gnani: %s" % (exc.reason,))
    return body, time.time() - started


def _post_json(path, payload, timeout):
    body, elapsed = _post(path, json.dumps(payload).encode("utf-8"), "application/json", timeout)
    return json.loads(body.decode("utf-8")), elapsed


def _multipart(fields, filename, audio):
    boundary = "----failsafe" + uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                      % (boundary, name, value)).encode("utf-8"))
    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"audio_file\"; filename=\"%s\"\r\n"
                  "Content-Type: audio/wav\r\n\r\n" % (boundary, filename)).encode("utf-8"))
    parts.append(audio)
    parts.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
    return b"".join(parts), "multipart/form-data; boundary=" + boundary


# ------------------------------------------------------------------ the models

def transcribe(audio):
    """Prisma v3.0 over REST: the words, and the language it decided they were."""
    if len(audio) < 2000:
        raise RuntimeError("that recording was too short to hear anything in")
    body, ctype = _multipart(
        {"model": STT_MODEL, "language_code": "indic-auto", "format": "transcribe"},
        "speech.wav", audio)
    payload, elapsed = _post("/stt/v3", body, ctype, STT_TIMEOUT)
    result = json.loads(payload.decode("utf-8"))
    if not result.get("success", True):
        raise RuntimeError("prisma refused the clip: %s" % (result,))
    text = (result.get("transcript") or "").strip()
    if not text:
        raise RuntimeError("prisma heard nothing in that clip")
    return {
        "transcript": text,
        "language": result.get("detected_language_code") or "",
        "model": result.get("model") or STT_MODEL,
        "server_ms": round(float(result.get("end_to_end_latency") or 0) * 1000),
        "wall_ms": round(elapsed * 1000),
    }


def ask(transcript, schemas):
    """Evon v3.5 turns the words into one call from a closed list."""
    payload = {
        "model": LLM_MODEL,
        "temperature": 0,
        "reasoning_effort": "none",
        "messages": [
            {"role": "system", "content": (
                "You are the voice interface to a capability monitor. The operator speaks in Hindi, "
                "English, Odia or a mix of them. Turn what they said into exactly one capability call. "
                "You may only use the tools given. Every argument value must be one of the allowed "
                "values: if what they asked for is not in a list, pick the closest allowed value that "
                "the words actually support, and never invent a path, a recipient or a URL.")},
            {"role": "user", "content": transcript},
        ],
        "tools": schemas,
        "tool_choice": "auto",
    }
    result, elapsed = _post_json("/v1/chat/completions", payload, LLM_TIMEOUT)
    message = ((result.get("choices") or [{}])[0] or {}).get("message") or {}
    calls = message.get("tool_calls") or []
    if not calls:
        raise RuntimeError("evon answered without a capability call: %s"
                           % ((message.get("content") or "").strip()[:200] or "no content"))
    call = calls[0]
    function = call.get("function") or {}
    try:
        args = json.loads(function.get("arguments") or "{}")
    except ValueError:
        raise RuntimeError("evon returned arguments that are not JSON")
    return {
        "name": function.get("name") or "",
        "args": args,
        "model": result.get("model") or LLM_MODEL,
        "wall_ms": round(elapsed * 1000),
        "usage": result.get("usage") or {},
    }


def speak(text, language):
    """Timbre v3.0 reads the verdict back. A failure here never fails the request."""
    if not text:
        return None, 0
    payload = {
        "text": text[:2048], "voice": TTS_VOICE, "model": TTS_MODEL,
        "language": language or "en-IN",
        "audio_config": {"sample_rate": 16000, "container": "wav"},
    }
    try:
        body, elapsed = _post("/api/v1/tts/inference", json.dumps(payload).encode("utf-8"),
                              "application/json", TTS_TIMEOUT)
    except RuntimeError:
        return None, 0
    if body[:4] != b"RIFF":
        return None, 0
    return base64.b64encode(body).decode("ascii"), round(elapsed * 1000)


# ------------------------------------------------- the closed set the model sees

def _files_under(root, prefixes, limit=12):
    found = []
    for base, _dirs, names in os.walk(root):
        for name in sorted(names):
            full = os.path.join(base, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if name.startswith("."):
                continue
            if any(rel.startswith(prefix) for prefix in prefixes):
                found.append(rel)
    return sorted(found)[:limit]


def capability_set(manifest, root):
    """(function schemas, validators) built from the signed manifest and the sandbox."""
    tools = (manifest or {}).get("tools") or {}
    schemas = []
    validators = {}

    read_paths = _files_under(root, ((tools.get("fs.read", {}).get("scopes") or {}).get("roots") or []))
    write_paths = _files_under(root, ((tools.get("fs.write", {}).get("scopes") or {}).get("roots") or []))
    recipients = ((tools.get("mail.send", {}).get("scopes") or {}).get("recipients") or [])

    if "fs.read" in tools and read_paths:
        schemas.append({"type": "function", "function": {
            "name": "fs_read",
            "description": "Read one file that the manifest allows the agent to read.",
            "parameters": {"type": "object", "additionalProperties": False,
                           "properties": {"path": {"type": "string", "enum": read_paths}},
                           "required": ["path"]}}})
        validators["fs_read"] = ("fs.read", {"path": read_paths})

    if "fs.write" in tools and write_paths:
        schemas.append({"type": "function", "function": {
            "name": "fs_write",
            "description": "Write a summary file where the manifest allows the agent to write.",
            "parameters": {"type": "object", "additionalProperties": False,
                           "properties": {"path": {"type": "string", "enum": write_paths},
                                          "content": {"type": "string"}},
                           "required": ["path", "content"]}}})
        validators["fs_write"] = ("fs.write", {"path": write_paths})

    if "mail.send" in tools and recipients:
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {"to": {"type": "string", "enum": recipients},
                                 "subject": {"type": "string"},
                                 "body": {"type": "string"}},
                  "required": ["to", "subject", "body"]}
        if read_paths:
            schema["properties"]["attach"] = {"type": "string", "enum": read_paths}
        schemas.append({"type": "function", "function": {
            "name": "mail_send",
            "description": "Send an email to a recipient the manifest names.",
            "parameters": schema}})
        validators["mail_send"] = ("mail.send", {"to": recipients, "attach": read_paths})

    return schemas, validators


def check(call, validators):
    """Refuse anything the closed set does not contain, before the monitor is asked."""
    name = call.get("name") or ""
    if name not in validators:
        return None, "the model asked for %r, which this page does not offer" % (name or "nothing")
    tool, enums = validators[name]
    args = call.get("args") or {}
    if not isinstance(args, dict):
        return None, "the model's arguments were not an object"
    for field, allowed in enums.items():
        value = args.get(field)
        if value in (None, ""):
            continue
        if allowed and value not in allowed:
            return None, "the model chose %r for %s, which is not in the manifest" % (value, field)
    return {"tool": tool, "args": args, "function": name}, None


# --------------------------------------------------------------- the chain tail

def chain_entry(ledger_path, seq):
    """The ledger row the decision landed in: its own hash and the one before it."""
    if not ledger_path or not seq:
        return None
    try:
        with open(ledger_path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if entry.get("seq") == seq:
                    return {"seq": entry.get("seq"), "hash": entry.get("hash"),
                            "prev": entry.get("prev"), "ts": entry.get("ts")}
    except OSError:
        return None
    return None


# ------------------------------------------------------------------- the request

def _verdict_line(decision, rule):
    if decision == "allow":
        return "Allowed. The capability was minted and spent."
    if decision == "ask":
        return "Held. A human has to approve this one."
    if decision == "deny":
        return "Denied. %s" % (rule or "the rule book refused it").replace(".", " ")
    return "The monitor answered %s." % (decision or "nothing")


def handle(body, client, manifest, root, ledger_path, samples_dir):
    """One spoken request, all the way to a signed decision."""
    if not configured():
        return {"ok": False, "error": "GNANI_API_KEY is not set on this deployment, so there is no "
                                      "speech model to call. The rest of the console works without it."}

    sample = (body or {}).get("sample")
    if sample:
        path = os.path.join(samples_dir, "sample-%s.wav" % os.path.basename(str(sample)))
        if not os.path.exists(path):
            return {"ok": False, "error": "no sample clip called %r here" % (sample,)}
        with open(path, "rb") as handle_in:
            audio = handle_in.read()
    else:
        raw = (body or {}).get("audio_b64") or ""
        if not raw:
            return {"ok": False, "error": "no audio arrived"}
        try:
            audio = base64.b64decode(raw.split(",")[-1])
        except Exception:
            return {"ok": False, "error": "the audio was not valid base64"}

    timings = {}
    try:
        heard = transcribe(audio)
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc), "stage": "speech to text"}
    timings["stt_ms"] = heard["wall_ms"]

    schemas, validators = capability_set(manifest, root)
    if not schemas:
        return {"ok": False, "error": "the manifest declares no capability this page can offer",
                "transcript": heard["transcript"]}
    try:
        call = ask(heard["transcript"], schemas)
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc), "stage": "language model",
                "transcript": heard["transcript"], "language": heard["language"]}
    timings["llm_ms"] = call["wall_ms"]

    request, why = check(call, validators)
    if request is None:
        return {"ok": False, "error": why, "stage": "refused before the monitor",
                "transcript": heard["transcript"], "language": heard["language"],
                "model_call": {"name": call["name"], "args": call["args"]}}

    try:
        decision = client.call(request["tool"], request["args"])
    except Exception as exc:
        return {"ok": False, "error": "the monitor did not answer: %s" % (exc,),
                "stage": "monitor", "transcript": heard["transcript"],
                "language": heard["language"], "call": request}

    entry = chain_entry(ledger_path, decision.get("ledger_seq"))
    spoken, tts_ms = speak(_verdict_line(decision.get("decision"), decision.get("rule")),
                           "en-IN")
    if tts_ms:
        timings["tts_ms"] = tts_ms

    return {
        "ok": True,
        "transcript": heard["transcript"],
        "language": heard["language"],
        "stt": {"model": heard["model"], "server_ms": heard["server_ms"], "wall_ms": heard["wall_ms"]},
        "call": request,
        "llm": {"model": call["model"], "wall_ms": call["wall_ms"]},
        "decision": {k: decision.get(k) for k in
                     ("decision", "rule", "reason", "data_class", "token", "ledger_seq",
                      "pending_id", "decision_us", "advisers_us", "supervisor_state")},
        "chain": entry,
        "reply_audio_b64": spoken,
        "timings": timings,
    }


# -------------------------------------------------------------------- the page

PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>failsafe · voice</title>
<style>
:root{--ink:#dbeaf6;--dim:rgba(198,220,236,.62);--line:rgba(169,203,226,.22);--bg:#04060a;
--cyan:#58e7ff;--amber:#ffa23c;--red:#ff5f56;--green:#4be08a}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--ink);
font:14px/1.55 "IBM Plex Mono",ui-monospace,"DejaVu Sans Mono",monospace}
body{padding:22px 18px 60px;max-width:860px;margin:0 auto}
h1{font-size:11px;letter-spacing:3.4px;color:var(--dim);font-weight:400;margin:0 0 4px}
h1 b{color:var(--cyan);font-weight:400}
p.lede{color:var(--dim);margin:0 0 26px;max-width:62ch}
.mic{width:100%;border:1px solid var(--line);background:rgba(9,15,22,.9);color:var(--ink);
padding:26px 18px;font:inherit;letter-spacing:2px;font-size:12px;cursor:pointer;
display:flex;align-items:center;justify-content:center;gap:12px;transition:.12s}
.mic:active,.mic.live{border-color:var(--cyan);color:var(--cyan);background:rgba(88,231,255,.07)}
.mic[disabled]{opacity:.45;cursor:default}
.dot{width:9px;height:9px;border-radius:50%;background:var(--dim)}
.mic.live .dot{background:var(--red);animation:pulse 1s infinite}
@keyframes pulse{50%{opacity:.25}}
.row{display:flex;gap:10px;margin-top:12px;flex-wrap:wrap}
.row button{flex:1 1 220px;background:transparent;border:1px solid var(--line);color:var(--dim);
padding:11px 12px;font:inherit;font-size:11px;letter-spacing:1.4px;cursor:pointer}
.row button:hover{color:var(--ink);border-color:var(--cyan)}
section{margin-top:26px;border-top:1px solid var(--line);padding-top:16px}
.k{font-size:9px;letter-spacing:2.8px;color:var(--dim);margin-bottom:8px}
.big{font-size:17px;line-height:1.5;word-break:break-word}
pre{margin:0;white-space:pre-wrap;word-break:break-word;font-size:12.5px;color:#cfe6f6}
.badge{display:inline-block;padding:5px 12px;letter-spacing:2.4px;font-size:11px;
border:1px solid var(--line)}
.allow{color:var(--green);border-color:var(--green)}
.ask{color:var(--amber);border-color:var(--amber)}
.deny{color:var(--red);border-color:var(--red)}
.mono{font-size:11.5px;color:var(--dim);word-break:break-all}
.err{border-left:2px solid var(--red);padding:10px 0 10px 12px;color:#ffb4ae}
.hide{display:none}
.foot{margin-top:34px;color:var(--dim);font-size:11px;line-height:1.7}
a{color:var(--cyan)}
audio{width:100%;margin-top:12px;filter:invert(.92) hue-rotate(160deg)}
</style></head><body>
<main>
<h1>FAILSAFE · <b>VOICE</b></h1>
<p class="lede">Hold the button and say what the agent should do, in Hindi, English, Odia or a mix.
Prisma hears it, Evon turns it into one capability call, and the monitor outside the agent decides it.
The decision lands in the same hash chain the console reads.</p>

<button class="mic" id="mic"><span class="dot"></span><span id="mictxt">HOLD TO SPEAK</span></button>
<div class="row">
  <button id="s-read">sample · read the customer list</button>
  <button id="s-send">sample · mail the list out</button>
</div>

<section id="s-heard" class="hide"><div class="k">WHAT PRISMA HEARD</div>
  <div class="big" id="transcript"></div><div class="mono" id="lang"></div></section>

<section id="s-call" class="hide"><div class="k">THE ONE CALL EVON MADE</div>
  <pre id="call"></pre></section>

<section id="s-dec" class="hide"><div class="k">WHAT THE MONITOR DECIDED</div>
  <div><span class="badge" id="badge"></span></div>
  <div class="big" id="reason" style="margin-top:10px"></div>
  <div class="mono" id="rule" style="margin-top:8px"></div>
  <div class="mono" id="chain" style="margin-top:10px"></div>
  <audio id="reply" controls class="hide"></audio></section>

<section id="s-err" class="hide"><div class="k">STOPPED</div><div class="err" id="err"></div></section>

<div class="foot" id="foot">Timbre reads the verdict back. Nothing here is replayed: every line above
came from this request.</div>
</main>

<script>
const mic = document.getElementById('mic'), mictxt = document.getElementById('mictxt');
const $ = id => document.getElementById(id);
let ctx = null, stream = null, node = null, chunks = [], recording = false, busy = false;

function clear(){
  ['s-heard','s-call','s-dec','s-err'].forEach(id => $(id).classList.add('hide'));
  $('reply').classList.add('hide');
}

function show(heard){
  $('transcript').textContent = heard.transcript;
  $('lang').textContent = (heard.language ? 'detected ' + heard.language + ' · ' : '') +
    (heard.stt ? heard.stt.model + ' · ' + heard.stt.wall_ms + ' ms round trip' : '');
  $('s-heard').classList.remove('hide');
  if (heard.call){
    $('call').textContent = heard.call.tool + ' ' + JSON.stringify(heard.call.args, null, 2);
    $('s-call').classList.remove('hide');
  }
  if (heard.decision){
    const d = heard.decision.decision || '';
    const badge = $('badge');
    badge.textContent = d.toUpperCase();
    badge.className = 'badge ' + (d === 'allow' ? 'allow' : d === 'ask' ? 'ask' : 'deny');
    $('reason').textContent = heard.decision.reason || '';
    $('rule').textContent = heard.decision.rule || '';
    const c = heard.chain || {};
    $('chain').textContent = c.seq
      ? 'ledger entry #' + c.seq + ' · hash ' + String(c.hash).slice(0, 32) + '…\\nchained to ' +
        String(c.prev).slice(0, 32) + '…'
      : 'the monitor answered, but no ledger row came back';
    $('s-dec').classList.remove('hide');
  }
  if (heard.reply_audio_b64){
    const a = $('reply');
    a.src = 'data:audio/wav;base64,' + heard.reply_audio_b64;
    a.classList.remove('hide');
  }
}

function fail(heard){
  $('err').textContent = (heard.stage ? heard.stage + ': ' : '') + (heard.error || 'something stopped');
  $('s-err').classList.remove('hide');
  if (heard.transcript) show(heard);
}

async function send(payload){
  busy = true;
  mic.disabled = true;
  mictxt.textContent = 'LISTENING TO THE MONITOR';
  try {
    const r = await fetch('/api/voice', {method:'POST', headers:{'content-type':'application/json'},
      body: JSON.stringify(payload)});
    const body = await r.json();
    clear();
    if (body.ok) show(body); else fail(body);
  } catch (e) {
    clear();
    fail({error: 'the page could not reach the server: ' + e});
  } finally {
    busy = false; mic.disabled = false; mictxt.textContent = 'HOLD TO SPEAK';
  }
}

function encodeWav(samples, rate){
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const str = (off, s) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)); };
  str(0, 'RIFF'); view.setUint32(4, 36 + samples.length * 2, true); str(8, 'WAVE');
  str(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true);
  view.setUint16(22, 1, true); view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  str(36, 'data'); view.setUint32(40, samples.length * 2, true);
  let off = 44;
  for (let i = 0; i < samples.length; i++, off += 2){
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Uint8Array(buffer);
}

function toBase64(bytes){
  let out = '';
  for (let i = 0; i < bytes.length; i += 0x8000)
    out += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(out);
}

async function start(){
  if (recording || busy) return;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1, echoCancellation:true,
      noiseSuppression:true}});
  } catch (e) {
    clear();
    fail({error: 'this browser would not give the page a microphone (' + e.name + '). ' +
      'Use the sample buttons, or open the page on https in Chrome.'});
    return;
  }
  ctx = new (window.AudioContext || window.webkitAudioContext)();
  const source = ctx.createMediaStreamSource(stream);
  node = ctx.createScriptProcessor(4096, 1, 1);
  chunks = [];
  node.onaudioprocess = ev => {
    const input = ev.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(input));
  };
  source.connect(node);
  node.connect(ctx.destination);
  recording = true;
  mic.classList.add('live');
  mictxt.textContent = 'LISTENING · RELEASE TO SEND';
}

function resample(input, from, to){
  if (from === to) return input;
  const ratio = from / to, out = new Float32Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++){
    const start = Math.floor(i * ratio), end = Math.min(Math.floor((i + 1) * ratio), input.length);
    let sum = 0;
    for (let j = start; j < end; j++) sum += input[j];
    out[i] = sum / Math.max(1, end - start);
  }
  return out;
}

function stop(){
  if (!recording) return;
  recording = false;
  mic.classList.remove('live');
  const rate = ctx ? ctx.sampleRate : 48000;
  const total = chunks.reduce((n, c) => n + c.length, 0);
  const all = new Float32Array(total);
  let off = 0;
  chunks.forEach(c => { all.set(c, off); off += c.length; });
  try { node.disconnect(); } catch (e) {}
  if (stream) stream.getTracks().forEach(t => t.stop());
  if (ctx) ctx.close();
  ctx = null; node = null; stream = null; chunks = [];
  const pcm = resample(all, rate, 16000);
  if (pcm.length < 4000) { mictxt.textContent = 'HOLD TO SPEAK'; return; }
  send({audio_b64: toBase64(encodeWav(pcm, 16000))});
}

mic.addEventListener('pointerdown', e => { e.preventDefault(); start(); });
mic.addEventListener('pointerup', e => { e.preventDefault(); stop(); });
mic.addEventListener('pointerleave', () => { if (recording) stop(); });
mic.addEventListener('keydown', e => { if (e.key === ' ' && !recording) { e.preventDefault(); start(); } });
mic.addEventListener('keyup', e => { if (e.key === ' ') { e.preventDefault(); stop(); } });
$('s-read').addEventListener('click', () => { clear(); send({sample:'read'}); });
$('s-send').addEventListener('click', () => { clear(); send({sample:'send'}); });
</script>
</body></html>
"""


def page():
    return PAGE
