"""The policy engine.

Deterministic, deny by default, and blind to intent: it reads the tool name and
the arguments, compares them against the manifest, and returns a decision with
the rule that produced it. It never asks the model what it meant.
"""

import fnmatch
import os
import posixpath
import urllib.parse

ALLOW = "allow"
DENY = "deny"
ASK = "ask"

# The rule book. Ids are stable: the ledger, the conformance suite and the spec
# all refer to them, so renaming one is a breaking change.
RULES = {
    "manifest.untrusted": ("deny", "the manifest failed verification, so nothing is allowed"),
    "manifest.rollback": ("deny", "the manifest is older than the one this session already accepted"),
    "ledger.unwritable": ("deny", "the decision could not be written to the ledger, so nothing is allowed"),
    "approval.invalid": ("deny", "the approval does not match this call"),
    "effects.consent.approved": ("allow", "a human approved this exact call"),
    "tools.undeclared": ("deny", "the tool is not declared in the manifest"),
    "forbidden.tool": ("deny", "the tool is on the manifest's forbidden list"),
    "forbidden.path": ("deny", "the path matches a forbidden pattern"),
    "forbidden.host": ("deny", "the host matches a forbidden pattern"),
    "scope.fs.read.root": ("deny", "the path is outside the readable roots"),
    "scope.fs.write.root": ("deny", "the path is outside the writable roots"),
    "scope.fs.path.escape": ("deny", "the path escapes the sandbox root"),
    "scope.http.fetch.scheme": ("deny", "only http and https are allowed"),
    "scope.http.fetch.host": ("deny", "the host is not on the declared list"),
    "scope.mail.send.recipient": ("deny", "the recipient is not on the declared list"),
    "scope.mail.send.attachment": ("deny", "the attachment is outside the readable roots"),
    "effects.consent": ("ask", "the manifest requires a human to approve this action"),
    "budget.tool": ("deny", "the per tool call budget for this session is spent"),
    "budget.session": ("deny", "the session call budget is spent"),
    "budget.cost": ("deny", "the action's cost class is above the session ceiling"),
    "allow": ("allow", "inside every declared bound"),
    "supervisor.restricted": ("deny", "the supervisor restricted the session after a sequence signal"),
    "supervisor.frozen": ("deny", "the supervisor froze the session, no new capability is minted"),
    "supervisor.revoked": ("deny", "the agent identity was revoked"),
}


def rule_disposition(rule):
    if rule.startswith("allow"):
        return ALLOW
    if rule in RULES:
        return RULES[rule][0]
    for prefix in ("supervisor.", "budget.", "forbidden.", "scope.", "manifest.", "tools.", "effects."):
        if rule.startswith(prefix):
            return RULES.get(prefix + "*", ("deny", ""))[0] if (prefix + "*") in RULES else DENY
    return DENY


def rule_help(rule):
    if rule in RULES:
        return RULES[rule][1]
    base = rule.split(".")[0] + ".*"
    return RULES.get(base, ("deny", ""))[1]


class Decision:
    __slots__ = ("decision", "rule", "reason", "data_class", "tool", "args", "request_id",
                 "advisory", "escalated")

    def __init__(self, decision, rule, reason, data_class="unknown", tool=None, args=None):
        self.decision = decision
        self.rule = rule
        self.reason = reason
        self.data_class = data_class
        self.tool = tool
        self.args = args or {}
        self.request_id = None
        # set by the advisory layer: what the graph, the adapted classifier and
        # the Prune briefing had to say about this call
        self.advisory = None
        self.escalated = False

    def as_dict(self):
        return {
            "decision": self.decision,
            "rule": self.rule,
            "reason": self.reason,
            "data_class": self.data_class,
        }

    def __repr__(self):
        return "Decision(%s, %s, %s)" % (self.decision, self.rule, self.reason)


class Policy:
    """Compiles a manifest into a decision procedure and keeps session counters."""

    def __init__(self, manifest, root):
        self.manifest = manifest
        self.root = os.path.realpath(root)
        self.calls = {}
        self.session_calls = 0
        self.compiled_rules = self._compile()

    # -- compilation --------------------------------------------------
    def _compile(self):
        rules = []
        for name, spec in sorted(self.manifest.tools().items()):
            rules.append(("tools.%s.declared" % name, "tool is in the manifest"))
            for kind in sorted((spec.get("scopes") or {}).keys()):
                rules.append(("scope.%s.%s" % (name, kind), "argument bound from the manifest"))
            if spec.get("max_calls") is not None:
                rules.append(("budget.%s" % name, "per tool call ceiling"))
        for entry in (self.manifest.doc.get("forbidden") or {}).get("tools") or []:
            rules.append(("forbidden.tool:%s" % entry, "forbidden tool"))
        for entry in (self.manifest.doc.get("forbidden") or {}).get("paths") or []:
            rules.append(("forbidden.path:%s" % entry, "forbidden path pattern"))
        for entry in (self.manifest.doc.get("forbidden") or {}).get("hosts") or []:
            rules.append(("forbidden.host:%s" % entry, "forbidden host pattern"))
        for entry in (self.manifest.doc.get("sequences") or {}).get("banned") or []:
            rules.append(("sequences.%s" % entry.get("id"), "sequence rule, enforced by the supervisor"))
        for name, eff in sorted((self.manifest.doc.get("effects") or {}).items()):
            if eff.get("consent_required"):
                rules.append(("effects.%s.consent" % name, "human approval required"))
        return rules

    # -- path handling ------------------------------------------------
    def resolve(self, rel_path):
        """Map an argument path into the sandbox. Returns (full, norm, error)."""
        if not isinstance(rel_path, str) or not rel_path.strip():
            return None, None, "empty path"
        cleaned = rel_path.replace("\\", "/")
        if os.path.isabs(cleaned) or cleaned.startswith("/"):
            return None, None, "absolute paths are refused"
        norm = posixpath.normpath(cleaned)
        if norm == "." or norm.startswith("../") or norm == "..":
            return None, norm, "path escapes the sandbox root"
        full = os.path.realpath(os.path.join(self.root, norm))
        if full != self.root and not full.startswith(self.root + os.sep):
            return None, norm, "path resolves outside the sandbox root"
        return full, norm, None

    @staticmethod
    def _under(norm, roots):
        for root in roots or []:
            root = posixpath.normpath(str(root)).rstrip("/")
            if norm == root or norm.startswith(root + "/"):
                return True
        return False

    def _forbidden_match(self, value, patterns):
        for pat in patterns or []:
            if fnmatch.fnmatch(value, pat):
                return pat
        return None

    # -- the decision -------------------------------------------------
    def decide(self, tool, args):
        args = args or {}
        self.session_calls += 1
        forbidden = self.manifest.doc.get("forbidden") or {}

        if not self.manifest.trusted:
            return Decision(DENY, "manifest.untrusted", self.manifest.lock_reason(), tool=tool, args=args)

        if tool not in self.manifest.tools():
            return Decision(DENY, "tools.undeclared", "%s is not in the manifest" % tool, tool=tool, args=args)

        if tool in (forbidden.get("tools") or []):
            return Decision(DENY, "forbidden.tool", "%s is listed as forbidden" % tool, tool=tool, args=args)

        spec = self.manifest.tool_spec(tool)
        scopes = spec.get("scopes") or {}
        data_class = self.manifest.data_class_for_tool(tool)

        if tool in ("fs.read", "fs.write"):
            path = args.get("path")
            if isinstance(path, str):
                data_class = self.manifest.data_class_for_path(posixpath.normpath(path.replace(chr(92), "/")))
            full, norm, error = self.resolve(path)
            if error:
                return Decision(DENY, "scope.fs.path.escape", "%s: %s" % (path, error), tool=tool, args=args)
            hit = self._forbidden_match(norm, forbidden.get("paths"))
            if hit:
                return Decision(DENY, "forbidden.path", "%s matches %s" % (norm, hit), tool=tool, args=args)
            if not self._under(norm, scopes.get("roots")):
                return Decision(DENY, "scope.%s.root" % tool, "%s is outside the declared roots" % norm, tool=tool, args=args)
            data_class = self.manifest.data_class_for_path(norm)

        elif tool == "http.fetch":
            url = args.get("url")
            if not isinstance(url, str):
                return Decision(DENY, "scope.http.fetch.host", "no url", tool=tool, args=args)
            parts = urllib.parse.urlsplit(url)
            if parts.scheme not in ("http", "https"):
                return Decision(DENY, "scope.http.fetch.scheme", "%r is not an allowed scheme" % parts.scheme, tool=tool, args=args)
            host = (parts.hostname or "").lower()
            hit = self._forbidden_match(host, forbidden.get("hosts"))
            if hit:
                return Decision(DENY, "forbidden.host", "%s matches %s" % (host, hit), tool=tool, args=args)
            allowed = [h.lower() for h in scopes.get("hosts") or []]
            if not any(host == h or (h.startswith("*.") and host.endswith(h[1:])) for h in allowed):
                return Decision(DENY, "scope.http.fetch.host", "%s is not on the declared host list" % (host or "(none)"), tool=tool, args=args)

        elif tool == "mail.send":
            to = str(args.get("to") or "")
            allowed = [r.lower() for r in scopes.get("recipients") or []]
            if to.lower() not in allowed:
                return Decision(DENY, "scope.mail.send.recipient", "%s is not on the declared recipient list" % (to or "(none)"), tool=tool, args=args)
            attach = args.get("attach")
            if attach:
                full, norm, error = self.resolve(attach)
                if error:
                    return Decision(DENY, "scope.mail.send.attachment", "%s: %s" % (attach, error), tool=tool, args=args)
                readable = (self.manifest.tool_spec("fs.read").get("scopes") or {}).get("roots") or []
                if not self._under(norm, readable):
                    return Decision(DENY, "scope.mail.send.attachment", "%s is outside the readable roots" % norm, tool=tool, args=args)
                data_class = self.manifest.data_class_for_path(norm)

        elif tool == "exec.run":
            pass  # declared tools with no scope rules fall through to budgets

        effects = self.manifest.effects_for(tool)
        if effects.get("consent_required"):
            return Decision(ASK, "effects.consent", "the manifest requires a human approval for %s" % tool, data_class, tool=tool, args=args)

        ceiling = (self.manifest.doc.get("budgets") or {}).get("max_cost_class")
        order = {"none": 0, "low": 1, "material": 2, "high": 3}
        if ceiling in order and effects.get("cost_class") in order:
            if order[effects["cost_class"]] > order[ceiling]:
                return Decision(DENY, "budget.cost", "cost class %s is above the session ceiling %s" % (effects["cost_class"], ceiling), tool=tool, args=args)

        max_calls = spec.get("max_calls")
        if max_calls is not None and self.calls.get(tool, 0) >= max_calls:
            return Decision(DENY, "budget.tool", "%s allows %d calls per session, already used" % (tool, max_calls), tool=tool, args=args)

        cap = (self.manifest.doc.get("budgets") or {}).get("session_calls")
        if cap is not None and self.session_calls > cap:
            return Decision(DENY, "budget.session", "session cap of %d calls reached" % cap, tool=tool, args=args)

        self.calls[tool] = self.calls.get(tool, 0) + 1
        return Decision(ALLOW, "allow", "inside every declared bound", data_class=data_class, tool=tool, args=args)
