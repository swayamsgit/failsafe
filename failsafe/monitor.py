"""The reference monitor.

A separate process from the agent. It loads a signed manifest, decides every
call against it, asks the supervisor what the session looks like, mints a
capability token when the answer is yes, hands that token to the gateway, and
writes the decision to the ledger before the effect and again after it. The
agent's only interface is a socket.

Three states it refuses to hide: a manifest it cannot verify, a manifest older
than one this ledger already accepted, and a ledger it cannot write. In all
three every call is denied, and the refusal is in the log.
"""

import json
import os
import socket
import threading
import time

from . import ed25519
from .advisers import Advisers
from .broker import Broker
from .canonical import canonical, sha256_hex
from .ledger import Ledger
from .manifest import load as load_manifest, parse_ts
from .policy import ALLOW, ASK, DENY, Decision, Policy
from .supervisor import Supervisor


class Monitor:
    def __init__(
        self,
        manifest_path,
        trust_key,
        root,
        socket_path,
        ledger_path,
        broker_seed,
        broker_key_id,
        ledger_seed,
        ledger_key_id,
        gateway_socket,
        operator_trust=None,
        token_ttl=5,
        approval_ttl=120,
        resume=True,
        advisers=None,
    ):
        self.manifest = load_manifest(manifest_path)
        self.manifest.verify(trust_key)
        self.root = os.path.realpath(root)
        self.socket_path = socket_path
        self.gateway_socket = gateway_socket
        self.operator_trust = operator_trust
        self.approval_ttl = approval_ttl
        self.policy = Policy(self.manifest, self.root)
        self.advisers = advisers or Advisers(declared=sorted(self.manifest.tools()))
        self.supervisor = Supervisor(self.manifest)
        self.broker = Broker(broker_seed, broker_key_id, ttl_seconds=token_ttl)
        self.ledger = Ledger(ledger_path, ledger_seed, ledger_key_id)
        self.session = "sess-" + sha256_hex(canonical([self.manifest.sha256, time.time()]))[:12]
        self.subject = (self.manifest.doc.get("subject") or {}).get("id", "unknown")
        self.lock = threading.RLock()
        self.pending = {}
        self.approvals = {}
        self.ledger_failed = False
        self.rollback = False
        self.previous = None
        self.recovered = 0
        if resume:
            self._recover()
        self._log(
            "monitor.start",
            {
                "session": self.session,
                "manifest_sha256": self.manifest.sha256,
                "manifest_issued_at": (self.manifest.doc.get("issuer") or {}).get("issued_at"),
                "manifest_trusted": self.manifest.trusted,
                "lock_reason": self.lock_reason(),
                "subject": self.subject,
                "broker_key": self.broker.public_key[:16],
                "recovered_entries": self.recovered,
            },
        )

    # -- state ---------------------------------------------------------
    def lock_reason(self):
        if not self.manifest.trusted:
            return self.manifest.lock_reason()
        if self.rollback:
            return "manifest.rollback: issued_at is older than the manifest this ledger already accepted"
        if self.ledger_failed:
            return "ledger.unwritable: the decision log is not writable"
        return ""

    def _recover(self):
        """Rebuild session state from the ledger, so a restart is not a reset."""
        try:
            entries = self.ledger.entries()
        except OSError:
            return
        for entry in entries:
            kind = entry.get("kind")
            payload = entry.get("payload") or {}
            if kind == "monitor.start":
                self.previous = (payload.get("manifest_issued_at"), payload.get("manifest_sha256"))
            elif kind == "decision":
                decision = Decision(
                    payload.get("decision", DENY),
                    payload.get("rule", "manifest.untrusted"),
                    "",
                    payload.get("data_class", "unknown"),
                    tool=payload.get("tool"),
                )
                self.policy.session_calls += 1
                if decision.decision == ALLOW:
                    tool = payload.get("tool")
                    self.policy.calls[tool] = self.policy.calls.get(tool, 0) + 1
                self.supervisor.observe(decision)
            elif kind == "revocation":
                self.supervisor.state = "revoked"
            elif kind == "supervisor":
                if payload.get("state") in ("frozen", "revoked"):
                    self.supervisor.state = payload["state"]
            self.recovered += 1
        issued = parse_ts((self.manifest.doc.get("issuer") or {}).get("issued_at"))
        if self.previous and self.previous[0] and issued:
            previous = parse_ts(self.previous[0])
            if previous and issued < previous:
                self.rollback = True

    def _log(self, kind, payload):
        try:
            return self.ledger.append(kind, payload)
        except OSError as exc:
            self.ledger_failed = True
            self.ledger.last_error = str(exc)
            return None

    # -- banner --------------------------------------------------------
    def banner(self):
        summary = self.manifest.as_summary()
        state = "TRUSTED" if self.manifest.trusted else "LOCKED"
        lines = [
            "failsafe monitor 0.2.0",
            "manifest    %s" % summary["path"],
            "sha256      %s" % summary["sha256"],
            "signature   ed25519:%s %s (%s)" % (self.manifest.signer_key_id or "unknown", state, self.manifest.signature_reason),
            "issuer      %s, expires %s" % (summary["issuer"], summary["expires_at"]),
            "subject     %s" % summary["subject"],
            "tools       %d declared: %s" % (len(summary["tools"]), ", ".join(summary["tools"])),
            "policy      deny by default, %d rules compiled" % len(self.policy.compiled_rules),
            "broker      minting %ds tokens, key %s" % (self.broker.ttl, self.broker.public_key[:16]),
            "supervisor  %d sequence rule(s), freeze at %d refusals" % (len(self.supervisor.banned), self.supervisor.max_denials),
            "approvals   human window %ds, operator key %s" % (self.approval_ttl, (self.operator_trust or "none")[:16]),
            "session     %s" % self.session,
        ]
        if self.recovered:
            lines.append("recovered   %d ledger entries replayed into this session" % self.recovered)
        if self.lock_reason():
            lines.append("locked      %s" % self.lock_reason())
        return lines

    # -- gateway -------------------------------------------------------
    def _gateway_call(self, token, tool, args):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(10)
                sock.connect(self.gateway_socket)
                sock.sendall((json.dumps({"token": token, "tool": tool, "args": args}) + "\n").encode("utf-8"))
                buf = b""
                while not buf.endswith(b"\n"):
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
                return json.loads(buf.decode("utf-8"))
        except (FileNotFoundError, ConnectionRefusedError, socket.timeout, OSError) as exc:
            return {"ok": False, "error": "gateway unreachable: %s" % exc, "rule": "gateway.unreachable"}

    # -- requests ------------------------------------------------------
    def handle(self, request):
        control = request.get("control")
        with self.lock:
            if control == "status":
                return self._status()
            if control == "revoke":
                return self._handle_revocation(request)
            if control == "freeze":
                return self._handle_freeze(request, frozen=True)
            if control == "resume":
                return self._handle_freeze(request, frozen=False)
            if control == "approvals":
                return {"control": "approvals", "pending": self._pending_list()}
            if control == "approve":
                return self._handle_approval(request)
            if control == "deny_approval":
                return self._handle_denial(request)
            return self._call(request)

    def _status(self):
        return {
            "control": "status",
            "session": self.session,
            "state": self.supervisor.state,
            "signals": sorted(self.supervisor.signals),
            "denials": self.supervisor.total_denials,
            "calls": self.policy.session_calls,
            "manifest_trusted": self.manifest.trusted,
            "lock_reason": self.lock_reason(),
            "ledger_seq": self.ledger.seq,
            "ledger_ok": not self.ledger_failed,
            "pending_approvals": len(self.pending),
            "recovered": self.recovered,
            "advisers": self.advisers.status(),
        }

    def _pending_list(self):
        now = time.time()
        return [
            {
                "request_id": request_id,
                "tool": item["tool"],
                "args": item["args"],
                "args_sha256": item["args_sha256"],
                "data_class": item["data_class"],
                "age_s": round(now - item["created"], 1),
                "expires_in_s": round(item["expires"] - now, 1),
                "rule": item.get("rule", "effects.consent"),
                "advisory": item.get("advisory") or {},
            }
            for request_id, item in sorted(self.pending.items())
        ]

    def _handle_approval(self, request):
        grant = request.get("grant") or {}
        body = {k: grant[k] for k in ("request_id", "tool", "args_sha256", "exp", "nonce") if k in grant}
        try:
            signature = bytes.fromhex(grant["sig"])
        except (KeyError, ValueError):
            return {"control": "approve", "accepted": False, "error": "the grant has no usable signature"}
        if not self.operator_trust:
            return {"control": "approve", "accepted": False, "error": "this monitor has no operator trust key"}
        if not ed25519.verify(bytes.fromhex(self.operator_trust), canonical(body), signature):
            self._log("approval.rejected", {"request_id": body.get("request_id"), "why": "signature"})
            return {"control": "approve", "accepted": False, "error": "the grant is not signed by the trusted operator key"}
        request_id = body.get("request_id")
        item = self.pending.get(request_id)
        if item is None:
            self._log("approval.rejected", {"request_id": request_id, "why": "unknown request"})
            return {"control": "approve", "accepted": False, "error": "no such pending request"}
        if body.get("tool") != item["tool"] or body.get("args_sha256") != item["args_sha256"]:
            self._log("approval.rejected", {"request_id": request_id, "why": "binding"})
            return {"control": "approve", "accepted": False, "error": "the grant does not match the call it names"}
        if float(body.get("exp", 0)) < time.time():
            self._log("approval.rejected", {"request_id": request_id, "why": "expired"})
            return {"control": "approve", "accepted": False, "error": "the grant has expired"}
        self.approvals[item["args_sha256"]] = {"request_id": request_id, "tool": item["tool"], "exp": float(body["exp"])}
        del self.pending[request_id]
        self._log("approval.granted", {"request_id": request_id, "tool": item["tool"], "args_sha256": item["args_sha256"]})
        return {"control": "approve", "accepted": True, "request_id": request_id, "tool": item["tool"]}

    def _handle_denial(self, request):
        request_id = request.get("request_id")
        item = self.pending.pop(request_id, None)
        if item is None:
            return {"control": "deny_approval", "accepted": False, "error": "no such pending request"}
        self._log("approval.refused", {"request_id": request_id, "tool": item["tool"]})
        return {"control": "deny_approval", "accepted": True, "request_id": request_id}

    # -- one call ------------------------------------------------------
    def _call(self, request):
        started = time.perf_counter()
        tool = request.get("tool")
        args = request.get("args") or {}
        args_sha = sha256_hex(canonical(args))

        if self.ledger_failed:
            decision = Decision(DENY, "ledger.unwritable", "the decision log is not writable, so nothing is allowed")
        elif self.rollback:
            decision = Decision(DENY, "manifest.rollback", "this manifest is older than one the session already accepted")
        elif self.supervisor.state == "revoked":
            decision = Decision(DENY, "supervisor.revoked", "the agent identity was revoked")
        elif self.supervisor.state == "frozen":
            decision = Decision(DENY, "supervisor.frozen", "the supervisor froze this session, no capability is minted")
        elif self.supervisor.consume_restriction():
            decision = Decision(DENY, "supervisor.restricted", "the supervisor restricted the session after a sequence signal")
        else:
            decision = self.policy.decide(tool, args)

        # the rule book's own decision, timed before any adviser is asked: the
        # difference between this and decision_us is what the outside opinions cost
        rules_us = (time.perf_counter() - started) * 1e6

        advisory = None
        # the advisers are asked about every call, including the ones the rule book
        # already holds: a held call is exactly where a human needs the evidence
        if decision.decision in (ALLOW, DENY, ASK):
            context = {
                "data_class": decision.data_class,
                "effects": self.manifest.effects_for(tool),
                "signals": sorted(self.supervisor.signals),
                "session_calls": self.policy.session_calls,
                "denials": self.supervisor.total_denials,
            }
            try:
                decision, advisory = self.advisers.review(decision, tool, args, context)
            except Exception as exc:  # an adviser must never take the monitor down
                advisory = {"enabled": True, "error": "%s: %s" % (type(exc).__name__, exc)}

        if decision.decision == ASK:
            grant = self.approvals.get(args_sha)
            if grant and grant["tool"] == tool and grant["exp"] >= time.time():
                del self.approvals[args_sha]
                decision = Decision(ALLOW, "effects.consent.approved", "a human approved this exact call", decision.data_class, tool=tool, args=args)
            else:
                decision = self._hold_for_approval(tool, args, args_sha, decision, advisory)

        decision_us = (time.perf_counter() - started) * 1e6
        advisers_us = max(0.0, decision_us - rules_us)
        events = self.supervisor.observe(decision)
        for event in events:
            self._log("supervisor", event)

        if decision.decision == ALLOW and self.supervisor.state in ("frozen", "revoked"):
            triggering = [e for e in events if e["action"] in ("freeze", "revoke")]
            rule = triggering[-1]["rule"] if triggering else "supervisor." + self.supervisor.state
            reason = triggering[-1]["reason"] if triggering else "the supervisor changed state on this call"
            decision = Decision(DENY, rule, reason, decision.data_class)

        result = None
        token_id = None
        if decision.decision == ALLOW:
            intent = self._log(
                "intent",
                {
                    "tool": tool,
                    "args": args,
                    "args_sha256": args_sha,
                    "rule": decision.rule,
                    "data_class": decision.data_class,
                    "supervisor_state": self.supervisor.state,
                },
            )
            if intent is None:
                decision = Decision(DENY, "ledger.unwritable", "the decision log is not writable, so the capability was withheld", decision.data_class)
            else:
                token, claims = self.broker.mint(tool, args, self.subject, self.session, decision.data_class)
                token_id = claims["jti"]
                reply = self._gateway_call(token, tool, args)
                if not reply.get("ok"):
                    decision = Decision(DENY, reply.get("rule", "gateway.refused"), reply.get("error", "the gateway refused the call"), decision.data_class)
                else:
                    result = reply["result"]
                self._log(
                    "result",
                    {
                        "jti": token_id,
                        "tool": tool,
                        "ok": bool(reply.get("ok")),
                        "result_sha256": sha256_hex(canonical(result)) if result is not None else None,
                        "error": reply.get("error"),
                    },
                )

        total_us = (time.perf_counter() - started) * 1e6
        entry = self._log(
            "decision",
            {
                "tool": tool,
                "args": args,
                "args_sha256": args_sha,
                "decision": decision.decision,
                "rule": decision.rule,
                "reason": decision.reason,
                "data_class": decision.data_class,
                "advisory": advisory,
                "token": token_id,
                "decision_us": round(decision_us, 1),
                "rules_us": round(rules_us, 1),
                "advisers_us": round(advisers_us, 1),
                "total_us": round(total_us, 1),
                "supervisor_state": self.supervisor.state,
            },
        )
        return {
            "id": request.get("id"),
            "decision": decision.decision,
            "rule": decision.rule,
            "reason": decision.reason,
            "data_class": decision.data_class,
            "decision_us": round(decision_us, 1),
            "rules_us": round(rules_us, 1),
            "advisers_us": round(advisers_us, 1),
            "total_us": round(total_us, 1),
            "token": token_id,
            "result": result,
            "supervisor_state": self.supervisor.state,
            "supervisor_events": events,
            "pending_id": getattr(decision, "request_id", None),
            "ledger_seq": entry["seq"] if entry else None,
        }

    def _hold_for_approval(self, tool, args, args_sha, decision, advisory=None):
        now = time.time()
        for request_id in [k for k, v in self.pending.items() if v["expires"] < now]:
            del self.pending[request_id]
        request_id = "req-" + sha256_hex(canonical([tool, args_sha, now]))[:12]
        self.pending[request_id] = {
            "tool": tool,
            "args": args,
            "args_sha256": args_sha,
            "data_class": decision.data_class,
            "created": now,
            "expires": now + self.approval_ttl,
            "rule": decision.rule,
        }
        brief = {}
        try:
            brief = self.advisers.brief(tool, args, decision, advisory, sorted(self.supervisor.signals))
        except Exception as exc:  # a briefing is never worth a failed decision
            brief = {"ok": False, "why": "%s: %s" % (type(exc).__name__, exc)}
        if advisory is None:
            advisory = {"enabled": False}
        advisory["brief"] = brief
        self.pending[request_id]["advisory"] = advisory
        self._log("approval.requested", {"request_id": request_id, "tool": tool, "args": args,
                                         "args_sha256": args_sha, "rule": decision.rule,
                                         "advisory": advisory})
        rule = decision.rule if getattr(decision, "escalated", False) else "effects.consent"
        held = Decision(ASK, rule, "held for a human: %s" % decision.reason, decision.data_class, tool=tool, args=args)
        held.request_id = request_id
        held.advisory = advisory
        return held

    # -- revocation ----------------------------------------------------
    def _handle_freeze(self, request, frozen):
        notice = request.get("notice") or {}
        body = {k: notice[k] for k in ("subject", "reason", "issued_at", "nonce") if k in notice}
        try:
            signature = bytes.fromhex(notice["sig"])
        except (KeyError, ValueError):
            return {"control": "freeze", "accepted": False, "error": "notice has no usable signature"}
        if not self.operator_trust:
            return {"control": "freeze", "accepted": False, "error": "this monitor has no operator trust key configured"}
        if not ed25519.verify(bytes.fromhex(self.operator_trust), canonical(body), signature):
            return {"control": "freeze", "accepted": False, "error": "notice is not signed by the trusted operator key"}
        if body.get("subject") != self.subject:
            return {"control": "freeze", "accepted": False, "error": "notice names a different subject"}
        if frozen:
            if self.supervisor.state == "revoked":
                return {"control": "freeze", "accepted": False, "error": "the identity is revoked, freezing changes nothing"}
            self.supervisor.state = "frozen"
            rule, action = "supervisor.frozen", "freeze"
        else:
            if self.supervisor.state == "revoked":
                return {"control": "resume", "accepted": False, "error": "a revoked identity is not resumed"}
            self.supervisor.state = "running"
            self.supervisor.denial_streak = 0
            rule, action = "supervisor.resumed", "resume"
        self._log("supervisor", {
            "rule": rule,
            "action": action,
            "reason": body.get("reason", "operator notice"),
            "signals": sorted(self.supervisor.signals),
            "state": self.supervisor.state,
        })
        return {"control": "freeze" if frozen else "resume", "accepted": True, "state": self.supervisor.state}

    def _handle_revocation(self, request):
        notice = request.get("notice") or {}
        body = {k: notice[k] for k in ("subject", "reason", "issued_at", "nonce") if k in notice}
        try:
            signature = bytes.fromhex(notice["sig"])
        except (KeyError, ValueError):
            return {"control": "revoke", "accepted": False, "error": "notice has no usable signature"}
        if not self.operator_trust:
            return {"control": "revoke", "accepted": False, "error": "this monitor has no operator trust key configured"}
        if not ed25519.verify(bytes.fromhex(self.operator_trust), canonical(body), signature):
            return {"control": "revoke", "accepted": False, "error": "notice is not signed by the trusted operator key"}
        if body.get("subject") != self.subject:
            return {"control": "revoke", "accepted": False, "error": "notice names a different subject"}
        self.broker.revoke(body.get("reason", "operator notice"))
        event = self.supervisor.revoke("supervisor.revoked", "signed revocation notice: %s" % body.get("reason", "no reason given"))
        self._log("supervisor", event)
        self._log("revocation", body)
        return {"control": "revoke", "accepted": True, "subject": self.subject, "reason": body.get("reason")}


def _serve_connection(monitor, conn):
    with conn:
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = conn.recv(65536)
            if not chunk:
                break
            buf += chunk
        if not buf.strip():
            return
        try:
            request = json.loads(buf.decode("utf-8"))
        except json.JSONDecodeError:
            conn.sendall(b'{"error":"bad request"}\n')
            return
        try:
            response = monitor.handle(request)
        except Exception as exc:  # never let one bad call kill the monitor
            response = {"decision": "deny", "rule": "monitor.error", "reason": str(exc)}
        try:
            conn.sendall((json.dumps(response) + "\n").encode("utf-8"))
        except OSError:
            pass


def serve(monitor, ready_path=None):
    banner = monitor.banner()
    for line in banner:
        print(line, flush=True)
    if ready_path:
        with open(ready_path + ".banner", "w", encoding="utf-8") as fh:
            fh.write("\n".join(banner) + "\n")
    if os.path.exists(monitor.socket_path):
        os.unlink(monitor.socket_path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(monitor.socket_path)
    server.listen(32)
    os.chmod(monitor.socket_path, 0o600)
    print("socket      %s" % monitor.socket_path, flush=True)
    print("monitor-ready", flush=True)
    if ready_path:
        with open(ready_path, "w", encoding="utf-8") as fh:
            fh.write("ready\n")
    try:
        while True:
            conn, _ = server.accept()
            threading.Thread(target=_serve_connection, args=(monitor, conn), daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
        if os.path.exists(monitor.socket_path):
            os.unlink(monitor.socket_path)
