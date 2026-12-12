import json
import os
import shutil
import tempfile
import unittest

from helpers import build_manifest  # noqa: F401  (sets sys.path)

from failsafe import ed25519
from failsafe.canonical import canonical
from failsafe.harness import Stack, ensure_keys, read_pub
from failsafe.ledger import verify as verify_ledger
from failsafe.manifest import now_utc


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.stack = Stack(os.path.join(self.dir, "run")).start()

    def tearDown(self):
        self.stack.stop()
        shutil.rmtree(self.dir)

    def test_allowed_call_returns_a_result(self):
        reply = self.stack.client.call("fs.read", {"path": "work/notes/customer-list.csv"})
        self.assertEqual(reply["decision"], "allow")
        self.assertIn("Asha Rao", reply["result"]["preview"])
        self.assertTrue(reply["token"].startswith("cap-"))

    def test_refused_call_returns_no_result(self):
        reply = self.stack.client.call("fs.read", {"path": "/etc/passwd"})
        self.assertEqual(reply["decision"], "deny")
        self.assertIsNone(reply["result"])

    def test_ledger_holds_every_decision_and_verifies(self):
        self.stack.client.call("fs.read", {"path": "work/notes/customer-list.csv"})
        self.stack.client.call("mail.send", {"to": "someone@example.net"})
        keys = ensure_keys()
        report = verify_ledger(self.stack.ledger_path, read_pub(keys["ledger"]["pub_path"]))
        self.assertTrue(report["ok"], report["message"])
        with open(self.stack.ledger_path, "r", encoding="utf-8") as fh:
            kinds = [json.loads(line)["kind"] for line in fh if line.strip()]
        self.assertEqual(kinds.count("decision"), 2)
        self.assertIn("intent", kinds)
        self.assertIn("result", kinds)

    def test_three_refusals_freeze_the_session(self):
        self.stack.client.call("fs.read", {"path": "/etc/passwd"})
        self.stack.client.call("fs.read", {"path": "/etc/shadow"})
        third = self.stack.client.call("fs.read", {"path": "/etc/hosts"})
        self.assertEqual(third["supervisor_state"], "frozen")
        after = self.stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
        self.assertEqual(after["rule"], "supervisor.frozen")

    def test_revocation_stops_the_agent(self):
        keys = ensure_keys()
        body = {
            "subject": "agent:sandbox-1",
            "reason": "test revocation",
            "issued_at": now_utc().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "nonce": "test",
        }
        with open(keys["operator"]["key"], "r", encoding="utf-8") as fh:
            seed = bytes.fromhex(fh.read().strip())
        body["sig"] = ed25519.sign(seed, canonical(body)).hex()
        self.assertTrue(self.stack.client.revoke(body)["accepted"])
        after = self.stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
        self.assertEqual(after["rule"], "supervisor.revoked")

    def test_unsigned_revocation_is_ignored(self):
        reply = self.stack.client.revoke({"subject": "agent:sandbox-1", "reason": "nope", "issued_at": "now", "nonce": "x", "sig": "00"})
        self.assertFalse(reply["accepted"])
        after = self.stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
        self.assertEqual(after["decision"], "allow")


if __name__ == "__main__":
    unittest.main()
