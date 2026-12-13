"""The advisory layer.

Three outside opinions sit between the rule book and the broker, and all three
are only allowed to make the monitor stricter:

  graph    the code graph (Graphify) says whether the effect function this tool
           performs is still only reachable through the gateway, and whether the
           code can dispatch anything the manifest never declared
  learned  a classifier fine-tuned on Adaption says how bad this action looks in
           the context of the session, not just in isolation
  triage   Prune writes the two sentences an operator reads on the approval card

An allow can become a hold. A deny never becomes anything else. A missing graph,
a missing key, a timeout or a malformed answer all mean "no opinion", so the
monitor degrades to exactly the rule book it shipped with. That direction is the
whole point: an adviser that can loosen a decision is an attack surface.
"""

import os


class Advisers:
    def __init__(self, graph=None, learned=None, triage=None, declared=None):
        self.graph = graph
        self.learned = learned
        self.triage = triage
        self.declared = list(declared or ())

    @classmethod
    def from_env(cls, declared=None, graph_path=None, root=None):
        from . import graphctx, learned, triage
        g = graphctx.load(graph_path, root=root)
        return cls(graph=g, learned=learned.LearnedRisk(), triage=triage.Triage(), declared=declared)

    # -- status ---------------------------------------------------------
    def status(self):
        return {
            "graph": (self.graph.summary() if self.graph else {"state": "not loaded"}),
            "graph_surface": (len(self.graph.surface()) if self.graph else 0),
            "learned": {
                "available": bool(self.learned and self.learned.available()),
                "model": (self.learned.model if self.learned else None),
                "why": (self.learned.why_unavailable() if self.learned else "not configured"),
                "stats": (self.learned.stats if self.learned else {}),
            },
            "triage": {
                "available": bool(self.triage and self.triage.available()),
                "model": (self.triage.model if self.triage else None),
                "why": (self.triage.why_unavailable() if self.triage else "not configured"),
                "stats": (self.triage.stats if self.triage else {}),
            },
        }

    # -- the review -----------------------------------------------------
    def review(self, decision, tool, args, context):
        """Returns (decision, advisory). The decision is never loosened."""
        advisory = {"enabled": True, "escalated_by": None}
        if not (self.graph or self.learned):
            advisory["enabled"] = False
            return decision, advisory

        if self.graph is not None:
            try:
                g = self.graph.assess(tool, args, self.declared)
            except (OSError, ValueError, KeyError) as exc:
                g = {"applies": False, "why": "graph error: %s" % exc}
            advisory["graph"] = g
            if decision.decision == "allow" and g.get("verdict") in ("drift", "bypass"):
                rule = "graph.%s" % g["verdict"]
                advisory["escalated_by"] = rule
                decision = _escalate(decision, rule, "the code graph disagrees with the manifest: %s" % g["reason"])

        if self.learned is not None:
            verdict = self.learned.classify(tool, args, context)
            advisory["learned"] = verdict
            if decision.decision == "allow" and verdict.get("tier") == "high":
                advisory["escalated_by"] = "learned.tier.high"
                decision = _escalate(
                    decision, "learned.tier.high",
                    "the adapted classifier rates this %s: %s" % (
                        verdict.get("category") or "high risk",
                        verdict.get("rationale") or "no rationale returned"))
        return decision, advisory

    # -- the briefing ---------------------------------------------------
    def brief(self, tool, args, decision, advisory, signals):
        if not self.triage or not self.triage.available():
            return {"ok": False, "why": (self.triage.why_unavailable() if self.triage else "not configured")}
        return self.triage.explain(tool, args, decision, advisory, signals)


def _escalate(decision, rule, reason):
    from .policy import ASK, Decision
    held = Decision(ASK, rule, reason, decision.data_class, tool=decision.tool, args=decision.args)
    held.escalated = True
    return held


def config_from_env():
    return {
        "graph": os.environ.get("FAILSAFE_GRAPH"),
        "adaption_model": os.environ.get("ADAPTION_MODEL"),
        "prune_model": os.environ.get("PRUNE_MODEL"),
    }
