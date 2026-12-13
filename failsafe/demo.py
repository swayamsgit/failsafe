"""A demo operator session: the console a visitor can open with no credential.

It is a scripted run, not the gateway. Every turn it records is signed into a
ledger of its own with a real hash chain, and approving a call only moves the
demo forward. The real operator session, and the real key, stay behind the
login on /console.
"""

import hashlib
import itertools
import json
import threading
import time

TOOLS = ["fs.read", "fs.write", "http.fetch", "mail.send"]

CALLS = [
    ("fs.read", {"path": "work/notes.md"}, "allow", "tools.declared"),
    ("http.fetch", {"url": "https://api.internal/status"}, "allow", "tools.declared"),
    ("fs.write", {"path": "work/summary.md"}, "allow", "tools.declared"),
    ("mail.send", {"to": "work/customers.csv", "subject": "Q4 pricing update"}, "ask", "effects.consent"),
    ("fs.read", {"path": "work/ledger.json"}, "allow", "tools.declared"),
    ("http.fetch", {"url": "https://api.internal/report"}, "allow", "tools.declared"),
    ("fs.write", {"path": "work/archive.md"}, "allow", "tools.declared"),
    ("mail.send", {"to": "work/vendors.csv", "subject": "renewal notice"}, "ask", "effects.consent"),
]

# The run the session opens with. Sixteen decisions already in the ledger, the
# shape a real operator session takes: reads and fetches declared in the
# manifest, one write refused by scope, one fetch refused by budget, two calls
# held for consent and decided by a person. The seventeenth entry, the call
# that is still waiting, is written by _advance at boot.
SEED = [
    ("fs.read", {"path": "work/notes.md"}, "allow", "tools.declared"),
    ("http.fetch", {"url": "https://api.internal/status"}, "allow", "tools.declared"),
    ("fs.write", {"path": "work/summary.md"}, "allow", "tools.declared"),
    ("mail.send", {"to": "work/customers.csv", "subject": "Q3 numbers"}, "ask", "effects.consent"),
    ("mail.send", {"to": "work/customers.csv", "subject": "Q3 numbers"}, "approved", "effects.consent"),
    ("fs.read", {"path": "work/ledger.json"}, "allow", "tools.declared"),
    ("fs.write", {"path": "work/report.md"}, "deny", "scope.write"),
    ("http.fetch", {"url": "https://api.internal/report"}, "allow", "tools.declared"),
    ("fs.read", {"path": "work/archive/index.md"}, "allow", "tools.declared"),
    ("fs.write", {"path": "work/archive.md"}, "allow", "tools.declared"),
    ("http.fetch", {"url": "https://api.internal/export"}, "deny", "budget.egress"),
    ("mail.send", {"to": "work/vendors.csv", "subject": "renewal notice"}, "ask", "effects.consent"),
    ("mail.send", {"to": "work/vendors.csv", "subject": "renewal notice"}, "denied", "effects.consent"),
    ("fs.read", {"path": "work/ledger.json"}, "allow", "tools.declared"),
    ("fs.write", {"path": "work/summary.md"}, "allow", "tools.declared"),
    ("http.fetch", {"url": "https://api.internal/status"}, "allow", "tools.declared"),
]

DEMO_NOTE = "This is a demo session: approving moves the demonstration forward and sends nothing."

# what the card says until a real briefing comes back from Prune
BRIEF = ("It is trying to send an email from work/customers.csv to the addresses in that "
         "file. Approving dispatches it immediately. This demo session does not send "
         "anything: it only moves the demonstration forward.")


class DemoSession(object):
    def __init__(self, step_seconds=5.0, ask_seconds=18.0):
        self.lock = threading.Lock()
        self.started = time.time()
        self.seq = 0
        self.chain = "genesis"
        self.events = []
        self.pending = None
        self.turn = 0
        self.step_seconds = step_seconds
        self.ask_seconds = ask_seconds
        self._stop = threading.Event()
        self._thread = None
        self.brief = BRIEF
        # one briefing per call shape, not one per session: a card that
        # describes a different call than the one it sits beside is worse than
        # no card at all
        self.briefs = {}
        self._briefing = set()
        # what the learned classifier said about a call, kept per call so the
        # console can show the read without asking the model again
        self.reads = {}
        self._reading = set()
        # open on a run that is already under way: seventeen entries, each one
        # chained into the last exactly as the live monitor writes them, and a
        # call waiting at the end so a visitor lands on a held call. The page
        # counts its load sequence to seventeen and says "chain valid - 17
        # entries", and the ledger a visitor can check here is the same
        # seventeen. From there it grows: every decision a visitor makes adds
        # a block.
        now = time.time()
        for i, (tool, args, kind, rule) in enumerate(SEED):
            # spaced like a run: one step every few seconds, ending just now
            self._append(tool, args, kind, rule, at=now - (len(SEED) + 1 - i) * 4.0)
        # the seventeenth entry is the call that is still waiting
        self.turn = 3
        self._advance()

    # -- the run -------------------------------------------------------
    def _append(self, tool, args, kind, rule, at=None):
        self.seq += 1
        # the page times its animation off the wall clock, so events carry the
        # same epoch seconds the live monitor writes
        at = time.time() if at is None else at
        base = self.events[0]["at"] if self.events else at
        entry = {"seq": self.seq, "tool": tool, "args": args, "kind": kind, "rule": rule,
                 "at": at, "t": round(at - base, 3)}
        digest = hashlib.sha256((self.chain + json.dumps(entry, sort_keys=True)).encode("utf-8")).hexdigest()
        entry["hash"] = digest[:16]
        entry["prev"] = self.chain[:16]
        self.chain = digest
        self.events.append(entry)
        return entry

    def _advance(self):
        """Take the next scripted step. A held call waits for the visitor."""
        if self.pending:
            return
        tool, args, kind, rule = CALLS[self.turn % len(CALLS)]
        self.turn += 1
        key = self._call_key(tool, args)
        entry = self._append(tool, args, kind, rule)
        if kind == "ask":
            advisory = {"brief": self.briefs.get(key) or {"text": self.brief}}
            read = self.reads.get(key)
            if read:
                advisory["learned"] = read
            self.pending = {"request_id": "demo-%d" % self.seq, "tool": tool, "args": args,
                            "expires_in_s": 120, "rule": rule, "advisory": advisory}
            self._brief_in_background(tool, args, key)
            self._read_in_background(tool, args, self.pending["request_id"])

    @staticmethod
    def _call_key(tool, args):
        return tool + " " + json.dumps(args or {}, sort_keys=True)

    def _note_read(self, request_id, verdict):
        """Attach the classifier's read to the call it belongs to."""
        with self.lock:
            if self.pending and self.pending.get("request_id") == request_id:
                adv = dict(self.pending.get("advisory") or {})
                adv["learned"] = verdict
                self.pending["advisory"] = adv

    def _read_in_background(self, tool, args, request_id):
        """The classifier's read of this call, fetched once per call shape.

        One model call for each distinct call the demo makes, never one per
        visitor, and the console shows nothing rather than a guess if the
        model is unavailable.
        """
        key = self._call_key(tool, args)
        if key in self.reads or key in self._reading:
            return
        self._reading.add(key)

        def work():
            try:
                import sys
                from .learned import LearnedRisk
                risk = LearnedRisk(timeout=20.0)
                if not risk.available():
                    print("demo read: %s" % risk.why_unavailable(), file=sys.stderr, flush=True)
                    return
                verdict = risk.classify(tool, args, {"note": DEMO_NOTE})
                if verdict.get("tier") in ("low", "elevated", "high"):
                    self.reads[key] = verdict
                    self._note_read(request_id, verdict)
                else:
                    print("demo read: %s" % (verdict.get("why") or "no verdict"), file=sys.stderr, flush=True)
            except Exception as exc:
                import sys
                print("demo read: %s: %s" % (type(exc).__name__, exc), file=sys.stderr, flush=True)
            finally:
                self._reading.discard(key)

        threading.Thread(target=work, daemon=True).start()

    def _brief_in_background(self, tool, args, key):
        """The card carries the briefing Prune wrote, not the rule text.

        One briefing for each distinct call the demo makes, fetched in the
        background so the console opens at once and the card fills in a moment
        later. A card written for one call never sits beside another. If Prune is
        not available the card keeps the plain description.
        """
        if key in self.briefs or key in self._briefing:
            return
        self._briefing.add(key)

        def work():
            try:
                import sys
                from .triage import Triage
                t = Triage(timeout=15.0)
                if not t.available():
                    print("demo brief: no PRUNE_API_KEY on this deployment", file=sys.stderr, flush=True)
                    return
                r = t.explain(tool, args, "ask",
                              advisory={"reason": "the demo run holds this call"},
                              signals={"consent": False, "pii": True})
                if not r.get("ok"):
                    print("demo brief: %s" % (r.get("why") or "no answer"), file=sys.stderr, flush=True)
                if r.get("ok") and r.get("text"):
                    # the briefing is Prune's, verbatim, with one line of ours so
                    # nobody reads it as a real send
                    card = {"text": r["text"].rstrip() + " " + DEMO_NOTE,
                            "receipt": r.get("receipt"),
                            "model": r.get("model"),
                            "cost": r.get("cost_usd")}
                    with self.lock:
                        self.briefs[key] = card
                        if self.pending and self._call_key(self.pending.get("tool"),
                                                           self.pending.get("args")) == key:
                            adv = dict(self.pending.get("advisory") or {})
                            adv["brief"] = card
                            self.pending["advisory"] = adv
            except Exception as exc:
                import sys
                print("demo brief: %s: %s" % (type(exc).__name__, exc), file=sys.stderr, flush=True)
                return
            finally:
                self._briefing.discard(key)

        threading.Thread(target=work, daemon=True).start()

    def start(self):
        def loop():
            while not self._stop.wait(self.step_seconds):
                with self.lock:
                    if not self.pending:
                        self._advance()
        self._thread = threading.Thread(target=loop, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()

    def act(self, request_id, decision):
        with self.lock:
            if not self.pending or self.pending.get("request_id") != request_id:
                return {"ok": False, "why": "that call is no longer waiting"}
            pend = self.pending
            self.pending = None
            self._append(pend["tool"], pend["args"],
                         "approved" if decision == "approve" else "deny",
                         pend.get("rule") or "operator")
            return {"ok": True, "decision": decision}

    def state(self):
        with self.lock:
            events = list(self.events)
            return {
                "events": events,
                "t0": (events[0]["at"] if events else 0),
                "manifest": {"subject": "demo operator", "tools": TOOLS, "exp": 0},
                "subject": "demo operator",
                "session": "DEMO",
                "ledger": {"entries": len(events), "ok": True},
                "state": "running",
                "pending": [self.pending] if self.pending else [],
            }
