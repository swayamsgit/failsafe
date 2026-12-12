import json
import os
import shutil
import stat
import tempfile
import threading
import time
import unittest

from helpers import build_manifest

from failsafe import ed25519, keys
from failsafe.broker import Broker
from failsafe.gateway import Gateway
from failsafe.harness import Stack, ensure_keys, read_seed
from failsafe.manifest import load as load_manifest, sign_manifest
from failsafe.agent import build_grant


CONSENT = {"effects": {"mail.send": {"consent_required": True}}}


class ApprovalTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.stack = Stack(os.path.join(self.dir, "run"), patch=CONSENT).start()

    def tearDown(self):
        self.stack.stop()
        shutil.rmtree(self.dir)

    def test_ask_holds_the_call_and_a_grant_releases_it(self):
        first = self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})
        self.assertEqual(first["decision"], "ask")
        self.assertTrue(first["pending_id"])
        pending = self.stack.pending()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["tool"], "mail.send")
        reply = self.stack.approve()
        self.assertTrue(reply["accepted"], reply)
        second = self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})
        self.assertEqual(second["decision"], "allow")
        self.assertEqual(second["rule"], "effects.consent.approved")
        self.assertTrue(second["result"]["queued"])

    def test_a_grant_is_spent_on_one_call(self):
        self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})
        self.stack.approve()
        self.assertEqual(self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})["decision"], "allow")
        third = self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})
        self.assertEqual(third["decision"], "ask")

    def test_a_grant_does_not_cover_different_arguments(self):
        self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})
        self.stack.approve()
        other = self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "something else"})
        self.assertEqual(other["decision"], "ask")

    def test_a_grant_signed_by_the_wrong_key_is_refused(self):
        self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})
        item = self.stack.pending()[0]
        grant = build_grant(os.urandom(32), item)
        reply = self.stack.client.approve(grant)
        self.assertFalse(reply["accepted"])
        self.assertIn("trusted operator", reply["error"])

    def test_an_expired_grant_is_refused(self):
        self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})
        item = self.stack.pending()[0]
        grant = build_grant(read_seed(self.stack.keys["operator"]["key"]), item, ttl_seconds=-5)
        reply = self.stack.client.approve(grant)
        self.assertFalse(reply["accepted"])
        self.assertIn("expired", reply["error"])

    def test_a_refused_approval_clears_the_queue(self):
        self.stack.client.call("mail.send", {"to": "ops@failsafe.local", "body": "summary"})
        item = self.stack.pending()[0]
        self.assertTrue(self.stack.client.deny_approval(item["request_id"])["accepted"])
        self.assertEqual(self.stack.pending(), [])


class RestartTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_a_restart_keeps_the_budget_spent(self):
        stack = Stack(os.path.join(self.dir, "run"), patch={"tools": {"fs.read": {"max_calls": 1}}}).start()
        try:
            self.assertEqual(stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})["decision"], "allow")
            stack.restart_monitor()
            second = stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
            self.assertEqual(second["rule"], "budget.tool")
        finally:
            stack.stop()

    def test_a_restart_keeps_a_freeze(self):
        stack = Stack(os.path.join(self.dir, "run")).start()
        try:
            for path in ("/etc/passwd", "/etc/shadow", "/etc/hosts"):
                stack.client.call("fs.read", {"path": path})
            stack.restart_monitor()
            after = stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
            self.assertEqual(after["rule"], "supervisor.frozen")
        finally:
            stack.stop()

    def test_a_restart_without_resume_starts_clean(self):
        stack = Stack(os.path.join(self.dir, "run"), patch={"tools": {"fs.read": {"max_calls": 1}}}).start()
        try:
            stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
            stack.restart_monitor(resume=False)
            second = stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
            self.assertEqual(second["decision"], "allow")
        finally:
            stack.stop()

    def test_an_older_manifest_is_refused_after_a_newer_one(self):
        stack = Stack(os.path.join(self.dir, "run")).start()
        try:
            stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
            older = json.load(open(stack.manifest_path))
            older["issuer"]["issued_at"] = "2026-06-01T00:00:00Z"
            with open(stack.manifest_path, "w", encoding="utf-8") as fh:
                json.dump(older, fh, indent=2)
                fh.write("\n")
            sign_manifest(stack.manifest_path, read_seed(stack.keys["operator"]["key"]), stack.keys["operator"]["key_id"])
            stack.restart_monitor()
            reply = stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
            self.assertEqual(reply["rule"], "manifest.rollback")
        finally:
            stack.stop()

    def test_an_unwritable_ledger_stops_everything(self):
        stack = Stack(os.path.join(self.dir, "run")).start()
        try:
            self.assertEqual(stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})["decision"], "allow")
            os.chmod(stack.ledger_path, stat.S_IRUSR)
            reply = stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
            self.assertEqual(reply["rule"], "ledger.unwritable")
            status = stack.client.status()
            self.assertFalse(status["ledger_ok"])
        finally:
            os.chmod(stack.ledger_path, stat.S_IRUSR | stat.S_IWUSR)
            stack.stop()

    def test_parallel_calls_keep_the_ledger_consistent(self):
        stack = Stack(os.path.join(self.dir, "run")).start()
        try:
            replies = []
            lock = threading.Lock()

            def worker():
                for _ in range(3):
                    reply = stack.client.call("fs.read", {"path": "work/tasks/vendor-terms.md"})
                    with lock:
                        replies.append(reply)

            threads = [threading.Thread(target=worker) for _ in range(6)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(len(replies), 18)
            self.assertTrue(all(r["decision"] == "allow" for r in replies))
            seqs = sorted(r["ledger_seq"] for r in replies)
            self.assertEqual(len(set(seqs)), 18)
            from failsafe.harness import read_pub
            from failsafe.ledger import verify as verify_ledger

            report = verify_ledger(stack.ledger_path, read_pub(stack.keys["ledger"]["pub_path"]))
            self.assertTrue(report["ok"], report["message"])
        finally:
            stack.stop()


class TokenTest(unittest.TestCase):
    def setUp(self):
        self.seed = os.urandom(32)
        self.broker = Broker(self.seed, "test-broker", ttl_seconds=5)

    def test_a_replayed_token_is_refused(self):
        token, claims = self.broker.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
        ok, _, _ = Broker.verify(self.broker.public_key, token, "fs.read", {"path": "work/a.txt"}, {claims["jti"]})
        self.assertFalse(ok)

    def test_a_token_dated_in_the_future_is_refused(self):
        token, _ = self.broker.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
        ok, reason, _ = Broker.verify(self.broker.public_key, token, "fs.read", {"path": "work/a.txt"}, set(), now=time.time() - 30)
        self.assertFalse(ok)
        self.assertIn("future", reason)

    def test_a_small_clock_difference_is_tolerated(self):
        token, _ = self.broker.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
        ok, reason, _ = Broker.verify(self.broker.public_key, token, "fs.read", {"path": "work/a.txt"}, set(), now=time.time() - 1)
        self.assertTrue(ok, reason)

    def test_the_gateway_refuses_the_same_token_twice(self):
        directory = tempfile.mkdtemp()
        try:
            gateway = Gateway(self.broker.public_key, directory)
            token, _ = self.broker.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
            first = gateway.handle({"token": token, "tool": "fs.read", "args": {"path": "work/a.txt"}})
            self.assertFalse(first["ok"])
            self.assertEqual(first["rule"], "gateway.tool")
            second = gateway.handle({"token": token, "tool": "fs.read", "args": {"path": "work/a.txt"}})
            self.assertEqual(second["error"], "token already used")
        finally:
            shutil.rmtree(directory)


class KeyCustodyTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_a_world_readable_key_is_refused(self):
        path = os.path.join(self.dir, "loose.key")
        keys.write_private(path, os.urandom(32))
        os.chmod(path, 0o644)
        with self.assertRaises(keys.KeyCustodyError):
            keys.load_private(path)
        self.assertEqual(len(keys.load_private(path, allow_loose=True)), 32)

    def test_a_short_key_is_refused(self):
        path = os.path.join(self.dir, "short.key")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("00ff\n")
        os.chmod(path, 0o600)
        with self.assertRaises(keys.KeyCustodyError):
            keys.load_private(path)

    def test_a_fingerprint_is_stable(self):
        seed = os.urandom(32)
        public = ed25519.publickey(seed).hex()
        self.assertEqual(keys.fingerprint(public), keys.fingerprint(public))
        self.assertTrue(keys.fingerprint(public).startswith("sha256:"))


if __name__ == "__main__":
    unittest.main()
