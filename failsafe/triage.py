"""The operator's briefing, written through Prune.

An approval card that says "mail.send to ops@failsafe.local, irreversible" is
true and useless. The person holding the approve button needs two sentences:
what the agent is doing, and what the worst case is if they say yes. That is a
language job, so it goes to a model, and the call goes through Prune: one base
URL, the provider key stays in Prune's vault rather than in this repo or in an
environment variable on the box, and every response comes back with a signed
receipt that goes into the ledger next to the decision it explains.

Stdlib only, OpenAI compatible, and optional. No key means the card falls back
to the deterministic rule text, which is what the console showed before.
"""

import json
import os
import time
import urllib.error
import urllib.request

SYSTEM = (
    "You brief a human operator who is about to approve or refuse one action an "
    "autonomous agent asked its monitor for. Two sentences, plain words, no "
    "markdown, no preamble. Sentence one: what the agent is trying to do, in "
    "concrete terms. Sentence two: the worst realistic outcome if the operator "
    "approves. Never say you are an AI. Never invent facts that are not in the "
    "input."
)


# Models Prune's gateway fronts, in the order the briefing tries them. The
# first is the cheapest and it caches, so a repeated call is billed at zero;
# the rest are there so one provider's limit cannot take the card down.
# Verified through https://api.withprune.com/v1 on 13 Dec 2026: every one of
# these answered 200 with prune_metadata and a receipt_signature.
FREE_FALLBACKS = (
    "gemini/gemini-2.5-flash-lite",
    "gpt-4.1-nano",
    "gemini/gemini-3.5-flash-lite",
)


class Triage:
    def __init__(self, api_key=None, model=None, base=None, timeout=50.0):
        self.api_key = api_key or os.environ.get("PRUNE_API_KEY")
        self.model = model or os.environ.get("PRUNE_MODEL") or FREE_FALLBACKS[0]
        self.base = (base or os.environ.get("PRUNE_BASE") or "https://api.withprune.com/v1").rstrip("/")
        self.timeout = timeout
        self.stats = {"calls": 0, "errors": 0}

    def available(self):
        return bool(self.api_key)

    def why_unavailable(self):
        return "" if self.api_key else "no PRUNE_API_KEY"

    def explain(self, tool, args, decision, advisory=None, signals=None):
        """Brief the operator. Tries the configured model, then the free list."""
        if not self.available():
            return {"ok": False, "why": self.why_unavailable()}
        tried = []
        for model in (self.model,) + tuple(m for m in FREE_FALLBACKS if m != self.model):
            out = self._explain_with(model, tool, args, decision, advisory, signals)
            if out.get("ok"):
                out["tried"] = tried
                return out
            tried.append({"model": model, "why": out.get("why", "")[:160]})
        return {"ok": False, "why": "every model was refused", "tried": tried}

    def _explain_with(self, model, tool, args, decision, advisory, signals):
        payload = {
            "tool": tool,
            "arguments": {k: str(v)[:200] for k, v in (args or {}).items()},
            "monitor_says": {"decision": getattr(decision, "decision", ""),
                             "rule": getattr(decision, "rule", ""),
                             "reason": getattr(decision, "reason", "")},
            "data_class": getattr(decision, "data_class", "unknown"),
            "session_signals": sorted(signals or ()),
            "advisory": {k: v for k, v in (advisory or {}).items()
                         if k in ("learned", "graph", "verdict", "reason")},
        }
        body = {
            "model": model,
            "temperature": 0,
            "max_tokens": 1500,  # free models spend most of this on reasoning first
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(payload, sort_keys=True)},
            ],
        }
        started = time.perf_counter()
        self.stats["calls"] += 1
        req = urllib.request.Request(
            self.base + "/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"content-type": "application/json", "authorization": "Bearer " + self.api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                reply = json.loads(resp.read(200000).decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as exc:
            self.stats["errors"] += 1
            detail = ""
            if isinstance(exc, urllib.error.HTTPError):
                try:
                    detail = exc.read(400).decode("utf-8", "replace")
                except OSError:
                    detail = ""
            return {"ok": False, "why": "%s: %s" % (type(exc).__name__, str(detail or exc)[:200])}
        ms = round((time.perf_counter() - started) * 1000, 1)
        try:
            message = reply["choices"][0]["message"]
        except (KeyError, IndexError, TypeError):
            return {"ok": False, "why": "unexpected reply shape", "ms": ms}
        text = (message.get("content") or "").strip()
        if not text:
            # a reasoning model can spend the whole budget thinking and return no
            # answer; that is a failed briefing, not an empty one
            finish = (reply["choices"][0].get("finish_reason") or "?")
            return {"ok": False, "why": "empty content (finish %s)" % finish, "ms": ms}
        meta = reply.get("prune_metadata") or {}
        # the brief is read by a person on a card, so the markdown the model
        # reaches for is stripped rather than rendered
        text = text.replace("`", "").replace("**", "")
        return {
            "ok": True,
            "text": text[:600],
            "ms": ms,
            "model": reply.get("model") or model,
            "receipt": meta.get("receipt_signature"),
            "optimizations": meta.get("optimizations"),
            "cost_usd": (meta.get("cost_with_prune_usd")
                         if meta.get("cost_with_prune_usd") is not None
                         else meta.get("cost_usd", meta.get("cost"))),
            "cost_without_usd": meta.get("cost_without_prune_usd"),
            "optimizations": meta.get("optimizations_applied"),
        }
