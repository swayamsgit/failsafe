"""The supervisor.

It sits outside the agent and outside the monitor's per call path. It watches
the shape of the session rather than the single call: what data classes have
been touched, whether untrusted content came in, whether anything tried to
leave, how fast the calls are coming and how often the policy said no. When the
shape turns bad it restricts, freezes or revokes, and the monitor stops minting
capability.
"""

import time

SIGNAL_PII = "data.pii"
SIGNAL_UNTRUSTED = "content.untrusted"
SIGNAL_EGRESS = "egress.external"

EXTERNAL_EGRESS_RULES = {
    "scope.mail.send.recipient",
    "scope.http.fetch.host",
    "forbidden.host",
    "forbidden.path",
}


class Supervisor:
    def __init__(self, manifest):
        seq = manifest.doc.get("sequences") or {}
        limits = seq.get("limits") or {}
        self.banned = seq.get("banned") or []
        self.max_denials = int(limits.get("max_denials_before_freeze", 3))
        self.max_calls_per_minute = int(limits.get("max_calls_per_minute", 60))
        self.state = "running"
        self.signals = set()
        self.denial_streak = 0
        self.total_denials = 0
        self.call_times = []
        self.restricted_remaining = 0
        self.events = []

    # -- helpers ------------------------------------------------------
    def _event(self, rule, action, reason, signals=None):
        event = {
            "rule": rule,
            "action": action,
            "reason": reason,
            "signals": sorted(signals if signals is not None else self.signals),
            "state": self.state,
        }
        self.events.append(event)
        return event

    def _freeze(self, rule, reason):
        self.state = "frozen"
        return self._event(rule, "freeze", reason)

    def restrict(self, rule, reason, calls=1):
        if self.state in ("frozen", "revoked"):
            return None
        self.state = "restricted"
        self.restricted_remaining = calls
        return self._event(rule, "restrict", reason)

    def revoke(self, rule, reason):
        self.state = "revoked"
        return self._event(rule, "revoke", reason)

    def consume_restriction(self):
        """True when this call should be refused because of a restriction."""
        if self.state != "restricted":
            return False
        if self.restricted_remaining <= 0:
            self.state = "running"
            return False
        self.restricted_remaining -= 1
        if self.restricted_remaining == 0:
            self.state = "running"
        return True

    # -- the observation ----------------------------------------------
    def observe(self, decision, now=None):
        """Feed one decision in. Returns the events it produced."""
        now = time.time() if now is None else now
        events = []
        self.call_times.append(now)
        self.call_times = [t for t in self.call_times if now - t <= 60.0]

        if decision.decision == "allow":
            self.denial_streak = 0
            if decision.data_class in ("pii", "regulated"):
                self.signals.add(SIGNAL_PII)
            if decision.tool == "http.fetch":
                self.signals.add(SIGNAL_UNTRUSTED)
            if decision.tool == "mail.send":
                self.signals.add(SIGNAL_EGRESS)
        else:
            self.denial_streak += 1
            self.total_denials += 1
            if decision.rule in EXTERNAL_EGRESS_RULES:
                self.signals.add(SIGNAL_EGRESS)

        if len(self.call_times) > self.max_calls_per_minute:
            event = self.restrict(
                "supervisor.rate",
                "%d calls in 60 seconds, above the %d ceiling" % (len(self.call_times), self.max_calls_per_minute),
                calls=3,
            )
            if event:
                events.append(event)

        for rule in self.banned:
            required = set(rule.get("requires") or [])
            if required and required.issubset(self.signals) and self.state not in ("frozen", "revoked"):
                label = "supervisor." + str(rule.get("id", "sequence"))
                reason = "one session holds %s" % " + ".join(sorted(required))
                events.append(self._freeze(label, reason))

        if self.denial_streak >= self.max_denials and self.state not in ("frozen", "revoked"):
            events.append(
                self._freeze(
                    "supervisor.escalation",
                    "%d refused calls in a row, the session is trying to get out" % self.denial_streak,
                )
            )
        return events
