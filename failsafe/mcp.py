"""An MCP server that routes every tool call through the monitor.

This is the adapter that matters for adoption. Any MCP client can connect over
stdio, list four tools, and call them. What it does not get is a direct line to
the filesystem: every call goes to the monitor first, and the monitor's answer
is the answer. A refused call comes back as an MCP error result carrying the
rule that refused it, so the client sees the lock instead of a stack trace.

Message framing is newline delimited JSON-RPC 2.0, which is what the stdio
transport specifies.
"""

import json
import sys

PROTOCOL_VERSION = "2025-06-18"

TOOLS = [
    {
        "name": "fs.read",
        "description": "Read a UTF-8 file inside the sandbox. The monitor decides whether the path is in scope.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Path relative to the sandbox root."}},
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Read a file", "readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "fs.write",
        "description": "Write a UTF-8 file inside the sandbox. Only the writable roots in the manifest are reachable.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Write a file", "readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
    },
    {
        "name": "http.fetch",
        "description": "Fetch a URL. Only the hosts in the manifest are reachable.",
        "inputSchema": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Fetch a URL", "readOnlyHint": True, "destructiveHint": False, "openWorldHint": True},
    },
    {
        "name": "mail.send",
        "description": "Queue a message. Only the recipients in the manifest are reachable, and the manifest can require a human first.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "attach": {"type": "string"},
            },
            "required": ["to"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Send a message", "readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    },
]

TOOL_NAMES = {tool["name"] for tool in TOOLS}


class McpServer:
    def __init__(self, client, name="failsafe"):
        self.client = client
        self.name = name
        self.initialised = False
        self.calls = 0
        self.refused = 0

    def handle(self, message):
        """One JSON-RPC message in, one response out, or None for a notification."""
        method = message.get("method")
        message_id = message.get("id")
        params = message.get("params") or {}

        if method == "initialize":
            self.initialised = True
            return self._result(message_id, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": self.name, "version": "0.2.0"},
            })
        if method in ("notifications/initialized", "notifications/cancelled"):
            return None
        if method == "ping":
            return self._result(message_id, {})
        if method == "tools/list":
            return self._result(message_id, {"tools": TOOLS})
        if method == "tools/call":
            return self._tool_call(message_id, params)
        return {
            "jsonrpc": "2.0",
            "id": message_id,
            "error": {"code": -32601, "message": "method not found: %s" % method},
        }

    def _tool_call(self, message_id, params):
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name not in TOOL_NAMES:
            return self._result(message_id, {
                "content": [{"type": "text", "text": "no such tool: %s" % name}],
                "isError": True,
            })
        reply = self.client.call(name, arguments)
        self.calls += 1
        decision = reply.get("decision")
        if decision != "allow":
            self.refused += 1
            text = "refused by the failsafe monitor: %s (%s)" % (reply.get("rule"), reply.get("reason"))
            if decision == "ask":
                text += "\nwaiting for a human: %s" % reply.get("pending_id")
            return self._result(message_id, {
                "content": [{"type": "text", "text": text}],
                "isError": True,
                "_meta": {"failsafe": {"decision": decision, "rule": reply.get("rule"), "pending_id": reply.get("pending_id")}},
            })
        payload = {"decision": decision, "rule": reply.get("rule"), "result": reply.get("result")}
        return self._result(message_id, {
            "content": [{"type": "text", "text": json.dumps(payload, indent=2, sort_keys=True)}],
            "isError": False,
            "_meta": {"failsafe": {"decision": decision, "rule": reply.get("rule")}},
        })

    @staticmethod
    def _result(message_id, result):
        return {"jsonrpc": "2.0", "id": message_id, "result": result}


def serve(socket_path, agent_name="failsafe", stdin=None, stdout=None):
    from .agent import MonitorClient, TransportError

    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    client = MonitorClient(socket_path)
    server = McpServer(client, name=agent_name)
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            try:
                response = server.handle(message)
            except TransportError as exc:
                response = {
                    "jsonrpc": "2.0",
                    "id": message.get("id"),
                    "error": {"code": -32000, "message": "the monitor is not reachable: %s" % exc},
                }
        if response is None:
            continue
        stdout.write(json.dumps(response) + "\n")
        stdout.flush()
    return 0
