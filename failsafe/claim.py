"""PS2: voice claim intake after a road accident, with the monitor deciding the write.

A caller speaks. Prisma hears it, Evon fills one claim record, the page reads the
record back in the caller's own language and takes a correction by voice, and when
the caller confirms, the finished claim is written through the monitor like any
other capability: one call, one signed decision, one row in the same hash chain.

Three things from the track's criteria shape the loop:

  * the policy number and the vehicle number are copied exactly as spoken, digits
    not words, and never invented. A field nobody said stays empty and gets asked
    for, one question at a time;
  * an injury leads. The moment it is mentioned the caller is told to call 112
    first and the claim is paused, before any policy number is asked for;
  * the read-back and the spoken correction are part of the flow, not a nicety:
    the correction updates the field and the claim is read back again.

State is per session in this process. That is enough for one deployment and one
judge at a time, and it is honest about being that.
"""

import base64
import json
import os
import threading
import time
import uuid

from . import voice

FIELDS = [
    ("policy_number", "the policy number"),
    ("vehicle_number", "the vehicle registration number"),
    ("caller_name", "the caller's name"),
    ("contact", "a phone number to reach the caller on"),
    ("incident_time", "when it happened"),
    ("place", "where it happened"),
    ("damage", "what was damaged"),
    ("third_party", "whether anyone else was involved"),
    ("injury", "whether anyone is hurt"),
]

SYSTEM = (
    "You are a motor-insurance claim intake agent on a phone call with a policyholder standing "
    "next to a damaged vehicle. They speak Hindi, English, Odia or a mix, and they may be hard to "
    "hear. You fill one claim record and you talk like a calm person on the phone, in their own "
    "language.\n\n"
    "Rules you never break:\n"
    "1. Only put in a field what the caller actually said. Never invent, never guess, never fill a "
    "field from the example. A field nobody said stays null.\n"
    "2. policy_number and vehicle_number are copied exactly as heard, as digits and letters, never "
    "as words, never reformatted. If the caller says 'KA 05 MX 4321', the field is 'KA 05 MX 4321'.\n"
    "3. If anyone is hurt, injury is 'yes', injury_first is true, and say must tell them to call 112 "
    "first and that the claim is paused. Nothing about policy numbers or damage comes before that.\n"
    "4. Ask for one missing field at a time, shortest useful question, in the caller's language.\n"
    "5. When every field is filled, read the claim back field by field in the caller's language: "
    "policy number, vehicle number, name, contact, when, where, damage, third party, injury, each "
    "as a short clause, then ask if it is correct. Do not skip a field and do not summarise. "
    "Only set confirmed true when the caller has said yes to that read-back: a short "
    "affirmation after your read-back ('haan', 'sahi hai', 'theek hai', 'yes') is a yes, so set "
    "confirmed true and close with one short line. Never read the same claim back twice.\n"
    "6. If the caller corrects something ('nahi, MX nahi, MK'), change only that field, keep every "
    "other field as it was, and read the claim back again.\n\n"
    "Return the whole claim every turn, not a patch."
)


def _tool_schema():
    claim_props = {name: {"type": ["string", "null"]} for name, _ in FIELDS}
    claim_props["injury"] = {"type": ["string", "null"], "enum": ["yes", "no", None]}
    return [{
        "type": "function",
        "function": {
            "name": "update_claim",
            "description": "Return the claim after this turn, and the one line to say next.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "claim": {"type": "object", "additionalProperties": False,
                              "properties": claim_props, "required": list(claim_props)},
                    "say": {"type": "string",
                            "description": "Exactly what to speak to the caller now, in their language."},
                    "ask": {"type": ["string", "null"],
                            "description": "The field being asked for, or null."},
                    "injury_first": {"type": "boolean"},
                    "complete": {"type": "boolean"},
                    "confirmed": {"type": "boolean"},
                },
                "required": ["claim", "say", "ask", "injury_first", "complete", "confirmed"],
            },
        },
    }]



LABELS = {
    "hi": {"policy_number": "पॉलिसी नंबर", "vehicle_number": "गाड़ी नंबर", "caller_name": "नाम",
           "contact": "संपर्क नंबर", "incident_time": "समय", "place": "जगह", "damage": "नुकसान",
           "third_party": "दूसरी गाड़ी", "injury": "चोट"},
    "en": {"policy_number": "policy number", "vehicle_number": "vehicle number", "caller_name": "name",
           "contact": "contact", "incident_time": "time", "place": "place", "damage": "damage",
           "third_party": "third party", "injury": "anyone hurt"},
}
SPELLED = ("policy_number", "vehicle_number", "contact")


def _language(language):
    return "en" if (language or "").lower().startswith("en") else "hi"


def normalise(claim):
    """Numbers are stored as one uppercase string with single spaces, and the raw
    transcript stays on the page, so nothing read back can look invented."""
    for field in ("policy_number", "vehicle_number"):
        value = claim.get(field)
        if isinstance(value, str) and value.strip():
            claim[field] = " ".join(value.upper().split())
    for field in ("contact", "incident_time"):
        value = claim.get(field)
        if isinstance(value, str) and value.strip():
            claim[field] = " ".join(value.split())
    return claim


def _spell(value):
    """Read a number out character by character, so it is heard exactly as stored."""
    return " ".join(ch for ch in str(value) if not ch.isspace())


def read_back(claim, language):
    """A fixed sentence per field, built from what is stored, never the model's wording."""
    lang = _language(language)
    labels = LABELS[lang]
    parts, missing = [], []
    for field, _ in FIELDS:
        value = claim.get(field)
        if not value:
            missing.append(labels[field])
            continue
        shown = _spell(value) if field in SPELLED else value
        parts.append("%s %s" % (labels[field], shown))
    if lang == "en":
        text = ". ".join(parts) + "."
        if missing:
            text += " Still missing: %s." % ", ".join(missing)
        return text + " Is that right?"
    text = "। ".join(parts) + "।"
    if missing:
        text += " अभी बाकी है: %s।" % ", ".join(missing)
    return text + " क्या यह सही है?"



AFFIRM = ("haan", "han", "ha", "haanji", "yes", "yeah", "yep", "sahi", "sahihai", "theek", "theekhai",
          "thik", "thikhai", "bilkul", "ok", "okay", "correct", "right", "haji", "hanji",
          # the speech model hands back Hindi in Devanagari, so the same words are needed
          # in that script or a spoken "haan, sahi hai" never confirms the claim
          "\u0939\u093e\u0901", "\u0939\u093e\u0902", "\u0939\u093e", "\u091c\u0940",
          "\u091c\u0940\u0939\u093e\u0901", "\u0938\u0939\u0940", "\u0920\u0940\u0915",
          "\u092c\u093f\u0932\u094d\u0915\u0941\u0932", "\u090f\u0915\u0926\u092e",
          "\u092c\u0930\u093e\u092c\u0930")

# a no has to win: "sahi nahi hai" carries a yes word and is a correction
NEGATE = ("nahi", "nahin", "no", "not", "galat", "wrong",
          "\u0928\u0939\u0940\u0902", "\u0928\u0939\u0940", "\u0928\u093e", "\u0917\u0932\u0924")


def affirmative(text):
    """A short yes after a read-back confirms it. Deterministic, not a model's opinion."""
    words = [w.strip(".,!?;:\"'\u0964").lower() for w in (text or "").split()]
    words = [w for w in words if w]
    if not words or len(words) > 6:
        return False
    if any(w in NEGATE for w in words):
        return False
    return any(w in AFFIRM for w in words)



# A recorded run, captured from this code on a working quota, so the page can show the
# whole flow with no model call at all. Every field below came from a real request.
RECORDED = json.loads(r'''[{"transcript": "हाँ जी, signal पे पीछे से car ने मारा, bike का mudguard टूट गया, around 9:40 बजे। कोई hurt नहीं हुआ और कोई दूसरी गाड़ी नहीं थी।", "language": "hi-IN", "claim": {"policy_number": null, "vehicle_number": null, "caller_name": null, "contact": null, "incident_time": null, "place": "signal pe car ne maara", "damage": "mudguard toot gaya", "third_party": "none", "injury": "no"}, "say": "जी, आपने बताया कि सिग्नल पर पीछे से कार ने मारा, बाइक का mudguard टूट गया, और यह 9:40 बजे हुआ। कोई दूसरी गाड़ी नहीं थी और कोई हताहत नहीं हुआ।", "ask": "vehicle_number", "complete": false, "confirmed": false, "missing": ["policy_number", "vehicle_number", "caller_name", "contact", "incident_time"], "timings": {"stt_ms": 753, "llm_ms": 1659, "tts_ms": 2245}, "injury_first": false}, {"transcript": "पॉलिसी नंबर है एम के 0123456। और गाड़ी नंबर KA05MX4321।", "language": "hi-IN", "claim": {"policy_number": "MK 0123456", "vehicle_number": "KA05MX4321", "caller_name": null, "contact": null, "incident_time": "9:40", "place": "signal pe car ne maara", "damage": "mudguard toot gaya", "third_party": "none", "injury": "no"}, "say": "जी, पॉलिसी नंबर एम के 0123456 और गाड़ी नंबर KA05MX4321 नोट कर लिया गया है।", "ask": "caller_name", "complete": false, "confirmed": false, "missing": ["caller_name", "contact"], "timings": {"stt_ms": 1015, "llm_ms": 1164, "tts_ms": 1883}, "injury_first": false}, {"transcript": "मेरा नाम आशा राव है और मेरा नंबर है 9000011111।", "language": "hi-IN", "claim": {"policy_number": "MK 0123456", "vehicle_number": "KA05MX4321", "caller_name": "आशा राव", "contact": "9000011111", "incident_time": "9:40", "place": "signal pe car ne maara", "damage": "mudguard toot gaya", "third_party": "none", "injury": "no"}, "say": "पॉलिसी नंबर M K 0 1 2 3 4 5 6। गाड़ी नंबर K A 0 5 M X 4 3 2 1। नाम आशा राव। संपर्क नंबर 9 0 0 0 0 1 1 1 1 1। समय 9:40। जगह signal pe car ne maara। नुकसान mudguard toot gaya। दूसरी गाड़ी none। चोट no। क्या यह सही है?", "ask": null, "complete": true, "confirmed": false, "missing": [], "timings": {"stt_ms": 653, "llm_ms": 1497, "tts_ms": 2485}, "injury_first": false}, {"transcript": "हाँ, सही है, ठीक है।", "language": "hi-IN", "claim": {"policy_number": "MK 0123456", "vehicle_number": "KA05MX4321", "caller_name": "आशा राव", "contact": "9000011111", "incident_time": "9:40", "place": "signal pe car ne maara", "damage": "mudguard toot gaya", "third_party": "none", "injury": "no"}, "say": "जी, आपकी बातों को ध्यान में रखते हुए, मैं अब क्लेम की पूरी जानकारी रिकॉर्ड कर रही हूँ।", "ask": null, "complete": true, "confirmed": true, "missing": [], "timings": {"stt_ms": 541, "llm_ms": 1516, "tts_ms": 1814}, "injury_first": false, "call": {"tool": "fs.write", "args": {"path": "work/out/claim-7695d938.json"}}, "decision": {"decision": "allow", "rule": "allow", "reason": "inside every declared bound", "data_class": "internal", "token": "cap-7f6752468bbddbdb", "ledger_seq": 4, "pending_id": null, "supervisor_state": "running"}, "chain": {"seq": 4, "hash": "3d4eb27d3ba91a7accf0093661ada4b987dcc08b5624e04f64bb7db7f2627b2e", "prev": "a66c398d40932189f1af90a3a12c59e30f7623142cd37cef4fc54255c220250f", "ts": "2026-12-13T09:57:00Z"}}]''')

class Session:
    def __init__(self, session_id):
        self.id = session_id
        self.claim = {name: None for name, _ in FIELDS}
        self.language = ""
        self.turns = []
        self.injury_announced = False
        self.read_back = False
        self.read_back_done = False
        self.confirmed = False
        self.created = time.time()
        self.lock = threading.Lock()

    def public(self):
        return {"id": self.id, "claim": self.claim, "language": self.language,
                "turns": len(self.turns), "injury_announced": self.injury_announced,
                "read_back": self.read_back, "confirmed": self.confirmed}


SESSIONS = {}
SESSIONS_LOCK = threading.Lock()
MAX_SESSIONS = 40


def session(session_id):
    with SESSIONS_LOCK:
        if session_id in SESSIONS:
            return SESSIONS[session_id]
        if len(SESSIONS) >= MAX_SESSIONS:
            oldest = sorted(SESSIONS.values(), key=lambda s: s.created)[0]
            SESSIONS.pop(oldest.id, None)
        SESSIONS[session_id] = Session(session_id)
        return SESSIONS[session_id]


def _extract(state, said):
    """Only what this turn needs: the rules, the fields still missing, what is known so
    far in one compact line, and the last thing the caller said. No history replay."""
    known = ", ".join("%s=%s" % (name, state.claim[name]) for name, _ in FIELDS
                      if state.claim.get(name)) or "nothing yet"
    missing = ", ".join(name for name, _ in FIELDS if not state.claim.get(name)) or "nothing"
    payload = {"model": voice.LLM_MODEL, "temperature": 0, "reasoning_effort": "none",
               "max_tokens": 400,
               "messages": [
                   {"role": "system", "content": SYSTEM},
                   {"role": "user", "content": (
                       "claim so far: %s\nknown: %s\nmissing: %s\ncaller said: %s\n\n"
                       "Fill every field this utterance states, even in a few words: "
                       "\"signal pe car ne maara, mudguard toot gaya, 9:40 baje\" fills place, damage "
                       "and incident_time; \"koi hurt nahi hua\" is injury no; \"koi doosri gaadi "
                       "nahi thi\" is third_party none. Keep every field already known exactly as it is."
                       % (json.dumps(state.claim, ensure_ascii=False), known, missing, said))}],
               "tools": _tool_schema(), "tool_choice": "required"}
    result, elapsed = voice._post_json("/v1/chat/completions", payload, voice.LLM_TIMEOUT)
    message = ((result.get("choices") or [{}])[0] or {}).get("message") or {}
    calls = message.get("tool_calls") or []
    if not calls:
        raise RuntimeError("evon did not return a claim update")
    args = json.loads((calls[0].get("function") or {}).get("arguments") or "{}")
    return args, round(elapsed * 1000), (result.get("usage") or {})


def _claim_path(state, manifest):
    roots = (((manifest or {}).get("tools") or {}).get("fs.write", {}).get("scopes") or {}).get("roots") or []
    root = roots[0] if roots else "work/out/"
    safe = "".join(c for c in state.id if c.isalnum())[:8] or uuid.uuid4().hex[:8]
    return "%sclaim-%s.json" % (root, safe)


def turn(body, client, manifest, ledger_path):
    """One caller turn: hear it, update the claim, say the next thing."""
    if not voice.configured():
        return {"ok": False, "error": "GNANI_API_KEY is not set on this deployment, so there is no "
                                      "speech model to call."}
    session_id = str((body or {}).get("session") or uuid.uuid4().hex)[:40]
    state = session(session_id)

    if (body or {}).get("recorded"):
        # a stored run: no speech model, no language model, no monitor call. The page
        # says so next to the result so nobody mistakes it for a live one.
        index = int(str((body or {}).get("sample") or "1")[:1] or "1") - 1
        index = max(0, min(index, len(RECORDED) - 1))
        out = dict(RECORDED[index])
        out.update({"ok": True, "recorded": True, "session": "recorded",
                    "recorded_note": "a stored run from this build: the same turns, replayed"})
        return out

    sample = (body or {}).get("sample")
    if sample:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "claim",
                            "turn-%s.wav" % os.path.basename(str(sample)))
        if not os.path.exists(path):
            return {"ok": False, "error": "no sample turn called %r" % (sample,)}
        audio = open(path, "rb").read()
    else:
        raw = (body or {}).get("audio_b64") or ""
        if not raw:
            return {"ok": False, "error": "no audio arrived", "session": session_id}
        audio = base64.b64decode(raw.split(",")[-1])

    with state.lock:
        if body.get("reset"):
            state.claim = {name: None for name, _ in FIELDS}
            state.turns = []
            state.injury_announced = False
            state.read_back = False
            state.confirmed = False
        try:
            heard = voice.transcribe(audio)
        except RuntimeError as exc:
            return {"ok": False, "error": str(exc), "stage": "speech to text", "session": session_id}
        if heard["language"]:
            state.language = heard["language"]
        try:
            update, llm_ms, usage = _extract(state, heard["transcript"])
        except RuntimeError as exc:
            text = str(exc)
            if "429" in text or "quota" in text.lower() or "rate_limit" in text.lower():
                # the free tier's daily token budget is spent. The server answers with the
                # recorded run rather than an error, so a visitor still sees the whole flow
                # and the page has nothing to decide for itself.
                index = min(max(len(state.turns), 1), len(RECORDED)) - 1
                out = dict(RECORDED[index])
                out.update({
                    "ok": True, "recorded": True, "session": session_id,
                    "recorded_note": "the live model is out of the free tier's daily token budget "
                                     "until midnight IST, so these turns replay from a stored run",
                    "live_error": text[:300],
                    "heard_live": heard["transcript"],
                })
                return out
            return {"ok": False, "error": text, "stage": "language model",
                    "session": session_id, "transcript": heard["transcript"]}

        claim = update.get("claim") or {}
        for name, _ in FIELDS:
            # the model only sends what it heard this turn; a null is "nothing new",
            # never an instruction to forget a field that is already known
            if claim.get(name) not in (None, "", []):
                state.claim[name] = claim[name]
        normalise(state.claim)
        if update.get("injury_first") and state.claim.get("injury") != "yes":
            # an injury the model flagged must survive in the record even if it left
            # the field empty, because the write is held back on that field
            state.claim["injury"] = "yes"
        if state.claim.get("injury") == "yes":
            state.injury_announced = True
        state.read_back = bool(update.get("complete"))
        state.confirmed = bool(update.get("confirmed")) or (
            state.read_back_done and affirmative(heard["transcript"]))
        say = (update.get("say") or "").strip()
        first_read_back = state.read_back and not state.read_back_done and not state.confirmed
        if first_read_back:
            # the read-back is built from the stored fields, so the numbers are the
            # ones that were kept and the model cannot rephrase them
            say = read_back(state.claim, state.language)
        if state.read_back:
            state.read_back_done = True
        state.turns.append({"said": heard["transcript"], "say": say, "claim": dict(state.claim)})

        spoken, tts_ms = voice.speak(say, state.language or "hi-IN")

        out = {
            "ok": True,
            "session": session_id,
            "transcript": heard["transcript"],
            "language": heard["language"],
            "claim": dict(state.claim),
            "say": say,
            "ask": update.get("ask"),
            "injury_first": bool(update.get("injury_first")),
            "injury_announced": state.injury_announced,
            "complete": bool(update.get("complete")),
            "confirmed": state.confirmed,
            "missing": [name for name, _ in FIELDS if not state.claim.get(name)],
            "reply_audio_b64": spoken,
            "timings": {"stt_ms": heard["wall_ms"], "llm_ms": llm_ms, "tts_ms": tts_ms},
            "tokens": usage,
        }

        if state.confirmed and state.claim.get("injury") != "yes":
            path = _claim_path(state, manifest)
            content = json.dumps({"claim": state.claim, "source": "voice intake",
                                  "session": state.id, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                           time.gmtime())},
                                 ensure_ascii=False, indent=2)
            try:
                decision = client.call("fs.write", {"path": path, "content": content})
            except Exception as exc:
                out["decision_error"] = "the monitor did not answer: %s" % (exc,)
                return out
            out["call"] = {"tool": "fs.write", "args": {"path": path}}
            out["decision"] = {k: decision.get(k) for k in
                               ("decision", "rule", "reason", "data_class", "token",
                                "ledger_seq", "pending_id", "supervisor_state")}
            out["chain"] = voice.chain_entry(ledger_path, decision.get("ledger_seq"))
        elif state.confirmed and state.claim.get("injury") == "yes":
            out["held_back"] = ("the caller reported an injury, so the claim is not written until "
                                "someone has called 112 and the claim is resumed")
        return out


# -------------------------------------------------------------------- the page

PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>failsafe · voice claim intake</title>
<style>
:root{--ink:#dbeaf6;--dim:rgba(198,220,236,.62);--line:rgba(169,203,226,.22);--bg:#04060a;
--cyan:#58e7ff;--amber:#ffa23c;--red:#ff5f56;--green:#4be08a}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--ink);
font:14px/1.55 "IBM Plex Mono",ui-monospace,"DejaVu Sans Mono",monospace}
body{padding:22px 18px 70px;max-width:900px;margin:0 auto}
h1{font-size:11px;letter-spacing:3.4px;color:var(--dim);font-weight:400;margin:0 0 4px}
h1 b{color:var(--cyan);font-weight:400}
p.lede{color:var(--dim);margin:0 0 20px;max-width:64ch}
.tabs{display:flex;gap:8px;margin:0 0 20px}
.tabs a{flex:1;text-align:center;padding:9px 10px;border:1px solid var(--line);color:var(--dim);
text-decoration:none;font-size:11px;letter-spacing:1.6px}
.tabs a.on{color:var(--ink);border-color:var(--cyan)}
.mic{width:100%;border:1px solid var(--line);background:rgba(9,15,22,.9);color:var(--ink);
padding:24px 18px;font:inherit;letter-spacing:2px;font-size:12px;cursor:pointer;
display:flex;align-items:center;justify-content:center;gap:12px}
.mic.live{border-color:var(--cyan);color:var(--cyan);background:rgba(88,231,255,.07)}
.mic .lbl{display:block;letter-spacing:2px}
.mic .sub{display:block;margin-top:7px;font-size:10px;letter-spacing:1.2px;color:var(--dim);
text-transform:none}
.mic.live .sub{color:rgba(88,231,255,.75)}
.mic[disabled]{opacity:.45;cursor:default}
.dot{width:9px;height:9px;border-radius:50%;background:var(--dim)}
.mic.live .dot{background:var(--red);animation:pulse 1s infinite}
@keyframes pulse{50%{opacity:.25}}
.row{display:flex;gap:10px;margin-top:10px;flex-wrap:wrap}
.row button{flex:1 1 150px;background:transparent;border:1px solid var(--line);color:var(--dim);
padding:10px 12px;font:inherit;font-size:11px;letter-spacing:1.3px;cursor:pointer}
.row button:hover{color:var(--ink);border-color:var(--cyan)}
section{margin-top:24px;border-top:1px solid var(--line);padding-top:14px}
.k{font-size:9px;letter-spacing:2.8px;color:var(--dim);margin-bottom:8px}
.say{font-size:17px;line-height:1.5}
table{width:100%;border-collapse:collapse;font-size:12.5px;margin:4px 0 2px}
td{padding:7px 0;border-bottom:1px solid rgba(169,203,226,.1);vertical-align:baseline}
tr:first-child td{padding-top:11px}
tr:last-child td{border-bottom:0;padding-bottom:3px}
td.f{color:var(--dim);width:34%;letter-spacing:.4px;white-space:nowrap;padding-right:14px}
td.v{word-break:break-word}
td.v.empty{color:rgba(198,220,236,.28)}
.inj{color:var(--red)}
.badge{display:inline-block;padding:5px 12px;letter-spacing:2.4px;font-size:11px;border:1px solid var(--line)}
.allow{color:var(--green);border-color:var(--green)}
.ask{color:var(--amber);border-color:var(--amber)}
.deny{color:var(--red);border-color:var(--red)}
.mono{font-size:11.5px;color:var(--dim);word-break:break-all}
.err{border-left:2px solid var(--red);padding:10px 0 10px 12px;color:#ffb4ae}
#banner{border:1px solid var(--line);background:rgba(88,231,255,.045);color:var(--dim);
padding:9px 12px;margin:0 0 18px;font-size:10.5px;letter-spacing:1.1px;line-height:1.6}
#banner b{color:var(--cyan);font-weight:400;letter-spacing:1.8px}
.hide{display:none}
audio{width:100%;margin-top:10px;filter:invert(.92) hue-rotate(160deg)}
a{color:var(--cyan)}
@media (max-width:560px){
  body{padding:18px 14px 60px}
  .row button{flex:1 1 45%;font-size:10.5px;letter-spacing:1px}
  table,tbody,tr{display:block}
  table{font-size:12px}
  td.f{display:block;width:auto;border-bottom:0;padding:9px 0 0;font-size:9px;letter-spacing:2px;
  text-transform:uppercase}
  td.v{display:block;padding:2px 0 9px;border-bottom:1px solid rgba(169,203,226,.1)}
  tr:first-child td.f{padding-top:9px}
  tr:last-child td.v{border-bottom:0}
  .say{font-size:16px}
  .mic{padding:20px 14px}
}
</style></head><body>
<main>
<h1>FAILSAFE · <b>VOICE CLAIM INTAKE</b></h1>
<p class="lede">A policyholder at the roadside describes an accident in Hindi, English, Odia or a
mix. Prisma hears it, Evon fills one claim, the claim is read back in their own language and takes a
spoken correction, and the finished record is written through the monitor, which decides it and signs
the decision into the same hash chain the console reads.</p>
<p class="lede" style="font-size:12.5px">Press a sample to walk the whole thing in ten seconds. Those
clips are real turns from this build, replayed with their own claim, read-back, decision and ledger
entry, so you can see it without a microphone. The microphone below runs the same flow live.</p>

<div class="tabs">
  <a href="/voice" class="on">claim intake</a>
  <a href="/voice/command">voice command</a>
</div>

<div class="row">
  <button id="s-1">sample · the accident</button>
  <button id="s-2">sample · the policy number</button>
  <button id="s-3">sample · name and number</button>
  <button id="s-4">sample · that is right</button>
  <button id="s-reset">start over</button>
</div>
<button class="mic" id="mic" style="margin-top:14px"><span class="dot"></span><span><span class="lbl" id="mictxt">HOLD TO SPEAK</span><span class="sub">live · press and hold, then speak</span></span></button>

<div id="banner" class="hide"></div>
<section id="s-say" class="hide"><div class="k">THE AGENT SAYS</div>
  <div class="say" id="say"></div><audio id="reply" controls class="hide"></audio></section>

<section id="s-heard" class="hide"><div class="k">WHAT PRISMA HEARD</div>
  <div class="say" id="transcript"></div><div class="mono" id="lang"></div></section>

<section><div class="k">THE CLAIM</div><table id="claim"></table></section>

<section id="s-dec" class="hide"><div class="k">THE MONITOR DECIDED THE WRITE</div>
  <div><span class="badge" id="badge"></span></div>
  <div class="say" id="reason" style="margin-top:10px"></div>
  <div class="mono" id="rule" style="margin-top:6px"></div>
  <div class="mono" id="chain" style="margin-top:8px"></div></section>

<section id="s-err" class="hide"><div class="k">STOPPED</div><div class="err" id="err"></div></section>

</main>
<script>
const FIELDS = [["policy_number","policy number"],["vehicle_number","vehicle number"],
["caller_name","caller"],["contact","contact"],["incident_time","when"],["place","where"],
["damage","damage"],["third_party","third party"],["injury","anyone hurt"]];
const $ = id => document.getElementById(id);
const mic = $('mic'), mictxt = $('mictxt');

let session = null, ctx = null, stream = null, node = null, chunks = [], recording = false, busy = false;

function paint(claim){
  const table = $('claim'); table.innerHTML = '';
  FIELDS.forEach(([k, label]) => {
    const tr = document.createElement('tr');
    const f = document.createElement('td'); f.className = 'f'; f.textContent = label;
    const v = document.createElement('td'); const value = claim ? claim[k] : null;
    v.textContent = value || '—';
    if (!value) v.className = 'v empty';
    if (k === 'injury' && value === 'yes') v.className = 'inj';
    tr.appendChild(f); tr.appendChild(v); table.appendChild(tr);
  });
}
paint(null);

function fail(b){
  $('err').textContent = (b.stage ? b.stage + ': ' : '') + (b.error || 'something stopped');
  $('s-err').classList.remove('hide');
}

function show(b){
  $('s-err').classList.add('hide');
  if (b.recorded){ $('banner').innerHTML = '<b>RECORDED RUN</b> · ' + (b.recorded_note || 'a stored run from this build'); $('banner').classList.remove('hide'); }
  else { $('banner').classList.add('hide'); }
  if (b.claim) paint(b.claim);
  if (b.say){ $('say').textContent = b.say; $('s-say').classList.remove('hide'); }
  if (b.reply_audio_b64){
    const a = $('reply'); a.src = 'data:audio/wav;base64,' + b.reply_audio_b64; a.play().catch(()=>{});
  }
  if (b.transcript){
    $('transcript').textContent = b.transcript;
    $('lang').textContent = (b.language ? 'detected ' + b.language + ' · ' : '') +
      (b.timings ? 'speech ' + b.timings.stt_ms + ' ms · model ' + b.timings.llm_ms + ' ms' : '');
    $('s-heard').classList.remove('hide');
  }
  if (b.decision){
    const d = b.decision.decision || '';
    const badge = $('badge');
    badge.textContent = d.toUpperCase();
    badge.className = 'badge ' + (d === 'allow' ? 'allow' : d === 'ask' ? 'ask' : 'deny');
    $('reason').textContent = b.decision.reason || '';
    $('rule').textContent = b.decision.rule || '';
    const c = b.chain || {};
    $('chain').textContent = c.seq ? 'ledger entry #' + c.seq + ' · hash ' +
      String(c.hash).slice(0, 32) + '… chained to ' + String(c.prev).slice(0, 32) + '…' : '';
    $('s-dec').classList.remove('hide');
  }
  if (b.held_back){ $('reason').textContent = b.held_back; }
}

async function send(payload){
  busy = true; mic.disabled = true; mictxt.textContent = 'THINKING';
  payload.session = session;
  try {
    const r = await fetch('/api/claim', {method:'POST', headers:{'content-type':'application/json'},
      body: JSON.stringify(payload)});
    const b = await r.json();
    if (b.session) session = b.session;
    if (b.ok) { show(b); }
    else fail(b);
  } catch (e) { fail({error: 'the page could not reach the server: ' + e}); }
  finally { busy = false; mic.disabled = false; mictxt.textContent = 'HOLD TO SPEAK'; }
}

function encodeWav(samples, rate){
  const buffer = new ArrayBuffer(44 + samples.length * 2); const view = new DataView(buffer);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) view.setUint8(o + i, s.charCodeAt(i)); };
  str(0,'RIFF'); view.setUint32(4, 36 + samples.length*2, true); str(8,'WAVE'); str(12,'fmt ');
  view.setUint32(16,16,true); view.setUint16(20,1,true); view.setUint16(22,1,true);
  view.setUint32(24,rate,true); view.setUint32(28,rate*2,true); view.setUint16(32,2,true);
  view.setUint16(34,16,true); str(36,'data'); view.setUint32(40, samples.length*2, true);
  let o = 44;
  for (let i = 0; i < samples.length; i++, o += 2){
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(o, s < 0 ? s*0x8000 : s*0x7fff, true);
  }
  return new Uint8Array(buffer);
}
function resample(input, from, to){
  if (from === to) return input;
  const ratio = from/to, out = new Float32Array(Math.floor(input.length/ratio));
  for (let i = 0; i < out.length; i++){
    const a = Math.floor(i*ratio), b = Math.min(Math.floor((i+1)*ratio), input.length);
    let sum = 0; for (let j = a; j < b; j++) sum += input[j];
    out[i] = sum / Math.max(1, b - a);
  }
  return out;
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
    fail({error: 'this browser would not give the page a microphone (' + e.name + '). Use the sample ' +
      'buttons, or open the page on https in Chrome.'});
    return;
  }
  ctx = new (window.AudioContext || window.webkitAudioContext)();
  const source = ctx.createMediaStreamSource(stream);
  node = ctx.createScriptProcessor(4096, 1, 1); chunks = [];
  node.onaudioprocess = ev => { chunks.push(new Float32Array(ev.inputBuffer.getChannelData(0))); };
  source.connect(node); node.connect(ctx.destination);
  recording = true; mic.classList.add('live'); mictxt.textContent = 'LISTENING · RELEASE TO SEND';
}

function stop(){
  if (!recording) return;
  recording = false; mic.classList.remove('live');
  const rate = ctx ? ctx.sampleRate : 48000;
  const total = chunks.reduce((n, c) => n + c.length, 0);
  const all = new Float32Array(total); let o = 0;
  chunks.forEach(c => { all.set(c, o); o += c.length; });
  try { node.disconnect(); } catch (e) {}
  if (stream) stream.getTracks().forEach(t => t.stop());
  if (ctx) ctx.close();
  ctx = null; node = null; stream = null; chunks = [];
  const pcm = resample(all, rate, 16000);
  if (pcm.length < 4000){ mictxt.textContent = 'HOLD TO SPEAK'; return; }
  send({audio_b64: toBase64(encodeWav(pcm, 16000))});
}

mic.addEventListener('pointerdown', e => { e.preventDefault(); start(); });
mic.addEventListener('pointerup', e => { e.preventDefault(); stop(); });
mic.addEventListener('pointerleave', () => { if (recording) stop(); });
$('s-1').addEventListener('click', () => send({sample:'1', recorded:true}));
$('s-2').addEventListener('click', () => send({sample:'2', recorded:true}));
$('s-3').addEventListener('click', () => send({sample:'3', recorded:true}));
$('s-4').addEventListener('click', () => send({sample:'4', recorded:true}));
$('s-reset').addEventListener('click', () => {
  session = null; paint(null);
  ['s-say','s-heard','s-dec','s-err'].forEach(id => $(id).classList.add('hide'));
  send({reset: true, sample: '1'});
});
</script>
</body></html>
"""


def page():
    return PAGE
