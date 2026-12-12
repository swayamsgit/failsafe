import json
import os
import shutil
import tempfile
import unittest

from helpers import build_manifest

from failsafe import ed25519
from failsafe.broker import Broker
from failsafe.canonical import canonical, sha256_hex
from failsafe.gateway import Gateway
from failsafe.ledger import Ledger, verify as verify_ledger
from failsafe.manifest import validate


class Ed25519Test(unittest.TestCase):
    def test_rfc8032_vector_1(self):
        seed = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
        public = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        signature = bytes.fromhex(
            "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
            "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
        )
        self.assertEqual(ed25519.publickey(seed), public)
        self.assertEqual(ed25519.sign(seed, b""), signature)
        self.assertTrue(ed25519.verify(public, b"", signature))

    def test_rfc8032_vector_2(self):
        seed = bytes.fromhex("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb")
        public = bytes.fromhex("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c")
        signature = bytes.fromhex(
            "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da"
            "085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"
        )
        self.assertEqual(ed25519.publickey(seed), public)
        self.assertTrue(ed25519.verify(public, bytes([0x72]), signature))

    def test_tampered_message_fails(self):
        seed = os.urandom(32)
        public = ed25519.publickey(seed)
        signature = ed25519.sign(seed, b"release the manifest")
        self.assertFalse(ed25519.verify(public, b"release the manifest!", signature))
        self.assertFalse(ed25519.verify(public, b"", signature))


class CanonicalTest(unittest.TestCase):
    def test_key_order_does_not_change_bytes(self):
        self.assertEqual(canonical({"b": 1, "a": [1, 2]}), canonical({"a": [1, 2], "b": 1}))

    def test_value_change_changes_hash(self):
        self.assertNotEqual(sha256_hex(canonical({"a": 1})), sha256_hex(canonical({"a": 2})))


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_base_manifest_is_valid_and_trusted(self):
        loaded, keys = build_manifest(self.dir)
        self.assertEqual(validate(loaded.doc), [])
        self.assertTrue(loaded.signature_ok)
        self.assertTrue(loaded.trusted)

    def test_missing_field_is_rejected(self):
        from failsafe.harness import base_manifest

        doc = base_manifest()
        del doc["sequences"]
        self.assertTrue(any("sequences" in e for e in validate(doc)))

    def test_extra_field_is_rejected(self):
        from failsafe.harness import base_manifest

        doc = base_manifest()
        doc["nice_to_have"] = True
        self.assertTrue(any("unknown top level field" in e for e in validate(doc)))

    def test_edited_manifest_fails_verification(self):
        loaded, keys = build_manifest(self.dir)
        loaded.doc["tools"]["mail.send"]["scopes"]["recipients"].append("attacker@example.net")
        self.assertFalse(loaded.verify(keys["operator"]["pub"]))
        self.assertFalse(loaded.trusted)
        self.assertIn("manifest.signature", loaded.lock_reason())

    def test_expired_manifest_is_not_trusted(self):
        loaded, keys = build_manifest(self.dir, expire=True)
        self.assertTrue(loaded.signature_ok)
        self.assertTrue(loaded.expired)
        self.assertFalse(loaded.trusted)
        self.assertIn("manifest.expired", loaded.lock_reason())

    def test_unsigned_manifest_is_not_trusted(self):
        loaded, keys = build_manifest(self.dir, sign=False)
        self.assertFalse(loaded.verify(keys["operator"]["pub"]))
        self.assertFalse(loaded.trusted)


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.seed = os.urandom(32)
        self.public = ed25519.publickey(self.seed).hex()
        self.path = os.path.join(self.dir, "ledger.jsonl")
        self.ledger = Ledger(self.path, self.seed, "test-ledger")
        for index in range(6):
            self.ledger.append("decision", {"index": index, "decision": "allow"})

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_chain_verifies(self):
        report = verify_ledger(self.path, self.public)
        self.assertTrue(report["ok"], report["message"])
        self.assertEqual(report["entries"], 6)

    def test_edited_entry_is_caught(self):
        with open(self.path, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        entry = json.loads(lines[2])
        entry["payload"]["decision"] = "deny"
        lines[2] = json.dumps(entry, sort_keys=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        report = verify_ledger(self.path, self.public)
        self.assertFalse(report["ok"])
        self.assertEqual(report["first_bad"], 3)

    def test_deleted_entry_is_caught(self):
        with open(self.path, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        del lines[3]
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        report = verify_ledger(self.path, self.public)
        self.assertFalse(report["ok"])
        self.assertEqual(report["first_bad"], 4)

    def test_foreign_key_is_caught(self):
        report = verify_ledger(self.path, ed25519.publickey(os.urandom(32)).hex())
        self.assertFalse(report["ok"])


class BrokerTest(unittest.TestCase):
    def setUp(self):
        self.seed = os.urandom(32)
        self.broker = Broker(self.seed, "test-broker", ttl_seconds=5)

    def test_token_round_trip(self):
        token, claims = self.broker.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
        ok, reason, got = Broker.verify(self.broker.public_key, token, "fs.read", {"path": "work/a.txt"}, set())
        self.assertTrue(ok, reason)
        self.assertEqual(got["jti"], claims["jti"])

    def test_other_arguments_are_refused(self):
        token, _ = self.broker.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
        ok, reason, _ = Broker.verify(self.broker.public_key, token, "fs.read", {"path": "work/notes/customer-list.csv"}, set())
        self.assertFalse(ok)
        self.assertIn("arguments", reason)

    def test_replay_is_refused(self):
        token, claims = self.broker.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
        ok, _, _ = Broker.verify(self.broker.public_key, token, "fs.read", {"path": "work/a.txt"}, {claims["jti"]})
        self.assertFalse(ok)

    def test_expiry_is_enforced(self):
        token, _ = self.broker.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
        ok, reason, _ = Broker.verify(self.broker.public_key, token, "fs.read", {"path": "work/a.txt"}, set(), now=10 ** 12)
        self.assertFalse(ok)
        self.assertIn("expired", reason)

    def test_gateway_refuses_without_token(self):
        gateway = Gateway(self.broker.public_key, tempfile.mkdtemp())
        reply = gateway.handle({"tool": "fs.read", "args": {"path": "work/a.txt"}})
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["rule"], "gateway.no_token")

    def test_gateway_refuses_a_token_from_another_broker(self):
        gateway = Gateway(self.broker.public_key, tempfile.mkdtemp())
        other = Broker(os.urandom(32), "other", ttl_seconds=5)
        token, _ = other.mint("fs.read", {"path": "work/a.txt"}, "agent:1", "sess-1", "internal")
        reply = gateway.handle({"token": token, "tool": "fs.read", "args": {"path": "work/a.txt"}})
        self.assertFalse(reply["ok"])
        self.assertIn("signature", reply["error"])


if __name__ == "__main__":
    unittest.main()
