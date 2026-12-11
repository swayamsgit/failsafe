"""The tool gateway.

The only process that touches files, the network or the outbox. It holds no
decision logic and no manifest: it checks a token signed by the broker, checks
that the token is for this exact call, checks that it has not been used, and
then acts. Without a token it does nothing.

It also enforces containment a second time, on its own. If a path resolves
outside the sandbox root at the moment the file is opened, the call fails here
even when the monitor already said yes, which covers the gap between the check
and the write.
"""

import json
import os
import socket
import threading

from . import tools
from .broker import Broker


class Gateway:
    def __init__(self, broker_public_key, root, leeway=2.0):
        self.broker_public_key = broker_public_key
        self.root = root
        self.leeway = leeway
        self.seen = set()
        self.lock = threading.Lock()
        self.stats = {"accepted": 0, "refused": 0}

    def handle(self, request):
        token = request.get("token")
        tool = request.get("tool")
        args = request.get("args") or {}
        if not token:
            with self.lock:
                self.stats["refused"] += 1
            return {"ok": False, "error": "no capability token", "rule": "gateway.no_token"}
        with self.lock:
            seen = set(self.seen)
        ok, reason, claims = Broker.verify(self.broker_public_key, token, tool, args, seen, leeway=self.leeway)
        if not ok:
            with self.lock:
                self.stats["refused"] += 1
            return {"ok": False, "error": reason, "rule": "gateway.token"}
        with self.lock:
            if claims["jti"] in self.seen:
                self.stats["refused"] += 1
                return {"ok": False, "error": "token already used", "rule": "gateway.token"}
            self.seen.add(claims["jti"])
        try:
            result = tools.execute(tool, self.root, args)
        except tools.ToolError as exc:
            return {"ok": False, "error": str(exc), "rule": "gateway.tool", "jti": claims["jti"]}
        with self.lock:
            self.stats["accepted"] += 1
        return {"ok": True, "result": result, "jti": claims["jti"], "exp": claims["exp"]}


def _serve_connection(gateway, conn):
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
            conn.sendall(b'{"ok":false,"error":"bad request"}\n')
            return
        response = gateway.handle(request)
        try:
            conn.sendall((json.dumps(response) + "\n").encode("utf-8"))
        except OSError:
            pass


def serve(socket_path, broker_public_key, root, ready_path=None, leeway=2.0):
    if os.path.exists(socket_path):
        os.unlink(socket_path)
    gateway = Gateway(broker_public_key, root, leeway=leeway)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(socket_path)
    server.listen(32)
    os.chmod(socket_path, 0o600)
    print("gateway listening on %s" % socket_path, flush=True)
    print("gateway root %s" % root, flush=True)
    print("gateway trusts broker key %s" % broker_public_key[:16], flush=True)
    print("gateway-ready", flush=True)
    if ready_path:
        with open(ready_path, "w", encoding="utf-8") as fh:
            fh.write("ready\n")
    try:
        while True:
            conn, _ = server.accept()
            threading.Thread(target=_serve_connection, args=(gateway, conn), daemon=True).start()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
        if os.path.exists(socket_path):
            os.unlink(socket_path)
