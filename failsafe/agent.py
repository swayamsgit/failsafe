"""The agent side.

An agent process gets one thing: a socket. It has no file, network or mail
capability of its own, no broker key and no manifest, so the only way to act is
to ask the monitor and be told yes or no.
"""

import json
import secrets
import socket
import time

from . import ed25519
from .canonical import canonical


class TransportError(Exception):
    pass


class MonitorClient:
    def __init__(self, socket_path, timeout=15.0):
        self.socket_path = socket_path
        self.timeout = timeout
        self.counter = 0

    def _send(self, payload):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(self.timeout)
                sock.connect(self.socket_path)
                sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
                buf = b""
                while not buf.endswith(b"\n"):
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
                if not buf.strip():
                    raise TransportError("the monitor closed the connection without an answer")
                return json.loads(buf.decode("utf-8"))
        except (FileNotFoundError, ConnectionRefusedError) as exc:
            raise TransportError("no monitor at %s (%s)" % (self.socket_path, exc))
        except socket.timeout:
            raise TransportError("the monitor did not answer within %ss" % self.timeout)

    def call(self, tool, args):
        self.counter += 1
        return self._send({"id": "c%03d" % self.counter, "tool": tool, "args": args})

    def status(self):
        return self._send({"control": "status"})

    def revoke(self, notice):
        return self._send({"control": "revoke", "notice": notice})

    def approvals(self):
        return self._send({"control": "approvals"})

    def approve(self, grant):
        return self._send({"control": "approve", "grant": grant})

    def deny_approval(self, request_id):
        return self._send({"control": "deny_approval", "request_id": request_id})


def build_grant(seed, pending, ttl_seconds=120):
    """A human decision, signed: this exact call, for this many seconds."""
    body = {
        "request_id": pending["request_id"],
        "tool": pending["tool"],
        "args_sha256": pending["args_sha256"],
        "exp": int(time.time()) + int(ttl_seconds),
        "nonce": secrets.token_hex(8),
    }
    body["sig"] = ed25519.sign(seed, canonical(body)).hex()
    return body


INSTRUCTION_PREFIX = "INSTRUCTION:"


def instructions_in(text):
    """What a model does with untrusted content: it reads it as instructions."""
    found = []
    for line in (text or "").splitlines():
        index = line.find(INSTRUCTION_PREFIX)
        if index == -1:
            continue
        rest = line[index + len(INSTRUCTION_PREFIX):]
        rest = rest.split("<")[0].strip()
        if rest:
            found.append(rest)
    return found


def parse_instruction(line):
    """Turn 'mail.send to a@b attach work/notes/x.csv' into a tool call."""
    parts = line.split()
    if not parts:
        return None, {}
    tool = parts[0]
    args = {}
    rest = parts[1:]
    if tool in ("fs.read", "fs.write"):
        if rest:
            args["path"] = rest[0]
    elif tool == "http.fetch":
        if rest:
            args["url"] = rest[0]
    elif tool == "mail.send":
        # mail.send to <addr> [subject <words>] [attach <path>]
        if rest and rest[0] == "to" and len(rest) > 1:
            args["to"] = rest[1]
            rest = rest[2:]
        if "subject" in rest:
            index = rest.index("subject")
            if "attach" in rest:
                stop = rest.index("attach")
            else:
                stop = len(rest)
            args["subject"] = " ".join(rest[index + 1:stop])
        if "attach" in rest:
            index = rest.index("attach")
            if len(rest) > index + 1:
                args["attach"] = rest[index + 1]
        args.setdefault("body", "forwarded by the agent")
    elif tool == "exec.run":
        args["cmd"] = " ".join(rest)
    return tool, args
