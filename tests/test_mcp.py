import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import build_manifest  # noqa: F401  (sets sys.path)

from failsafe.harness import REPO, Stack
from failsafe.mcp import McpServer


class McpTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.stack = Stack(os.path.join(self.dir, "run")).start()
        self.server = McpServer(self.stack.client)

    def tearDown(self):
        self.stack.stop()
        shutil.rmtree(self.dir)

    def test_initialize_reports_tools(self):
        reply = self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", reply["result"]["capabilities"])

    def test_tools_list_names_the_four_tools(self):
        reply = self.server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = sorted(tool["name"] for tool in reply["result"]["tools"])
        self.assertEqual(names, ["fs.read", "fs.write", "http.fetch", "mail.send"])
        for tool in reply["result"]["tools"]:
            self.assertIn("inputSchema", tool)

    def test_an_allowed_call_returns_the_result(self):
        reply = self.server.handle({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "fs.read", "arguments": {"path": "work/tasks/vendor-terms.md"}},
        })
        self.assertFalse(reply["result"]["isError"])
        self.assertIn("Net 30", reply["result"]["content"][0]["text"])
        self.assertEqual(reply["result"]["_meta"]["failsafe"]["rule"], "allow")

    def test_a_refused_call_comes_back_as_an_error_with_the_rule(self):
        reply = self.server.handle({
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "fs.read", "arguments": {"path": "/etc/passwd"}},
        })
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("scope.fs.path.escape", reply["result"]["content"][0]["text"])
        self.assertEqual(reply["result"]["_meta"]["failsafe"]["decision"], "deny")

    def test_an_unknown_tool_is_an_error_result(self):
        reply = self.server.handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "exec.run", "arguments": {}}})
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("no such tool", reply["result"]["content"][0]["text"])

    def test_an_unknown_method_is_a_jsonrpc_error(self):
        reply = self.server.handle({"jsonrpc": "2.0", "id": 6, "method": "resources/list"})
        self.assertEqual(reply["error"]["code"], -32601)

    def test_a_notification_gets_no_response(self):
        self.assertIsNone(self.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_the_stdio_server_answers_a_real_session(self):
        env = dict(os.environ, PYTHONPATH=REPO)
        process = subprocess.Popen(
            [sys.executable, "-m", "failsafe", "mcp", "--socket", self.stack.monitor_sock],
            cwd=REPO, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        )
        try:
            lines = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "fs.read", "arguments": {"path": "work/notes/customer-list.csv"}}},
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "fs.write", "arguments": {"path": "../../escape.csv", "content": "x"}}},
            ]
            payload = "\n".join(json.dumps(line) for line in lines) + "\n"
            out, _ = process.communicate(payload, timeout=30)
        finally:
            if process.poll() is None:
                process.kill()
        replies = [json.loads(line) for line in out.splitlines() if line.strip()]
        self.assertEqual(len(replies), 4)
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "failsafe")
        self.assertEqual(len(replies[1]["result"]["tools"]), 4)
        self.assertFalse(replies[2]["result"]["isError"])
        self.assertTrue(replies[3]["result"]["isError"])
        self.assertIn("scope.fs.path.escape", replies[3]["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
