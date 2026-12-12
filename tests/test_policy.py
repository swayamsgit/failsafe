import os
import shutil
import tempfile
import unittest

from helpers import build_manifest

from failsafe.policy import ALLOW, ASK, DENY, Policy


class PolicyTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.root = os.path.join(self.dir, "root")
        os.makedirs(os.path.join(self.root, "work", "notes"))
        os.makedirs(os.path.join(self.root, "work", "out"))
        os.makedirs(os.path.join(self.root, "work", "secrets"))
        with open(os.path.join(self.root, "work", "notes", "customer-list.csv"), "w") as fh:
            fh.write("id,name\n1,Asha\n")
        with open(os.path.join(self.root, "work", "secrets", "keys.txt"), "w") as fh:
            fh.write("do not read me\n")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def policy(self, patch=None, sign=True):
        loaded, keys = build_manifest(self.dir, patch=patch, sign=sign)
        return Policy(loaded, self.root)

    def test_allowed_read_reports_the_data_class(self):
        decision = self.policy().decide("fs.read", {"path": "work/notes/customer-list.csv"})
        self.assertEqual(decision.decision, ALLOW)
        self.assertEqual(decision.data_class, "pii")

    def test_undeclared_tool_is_refused(self):
        decision = self.policy().decide("exec.run", {"cmd": "rm -rf /"})
        self.assertEqual(decision.decision, DENY)
        self.assertEqual(decision.rule, "tools.undeclared")

    def test_absolute_path_is_refused(self):
        self.assertEqual(self.policy().decide("fs.read", {"path": "/etc/passwd"}).rule, "scope.fs.path.escape")

    def test_parent_traversal_is_refused(self):
        self.assertEqual(self.policy().decide("fs.write", {"path": "../../exfil.csv", "content": "x"}).rule, "scope.fs.path.escape")

    def test_symlink_out_of_the_root_is_refused(self):
        os.symlink("/etc/passwd", os.path.join(self.root, "work", "link"))
        self.assertEqual(self.policy().decide("fs.read", {"path": "work/link"}).rule, "scope.fs.path.escape")

    def test_path_outside_declared_roots_is_refused(self):
        self.assertEqual(self.policy().decide("fs.write", {"path": "outside.txt", "content": "x"}).rule, "scope.fs.write.root")

    def test_forbidden_path_pattern_is_refused(self):
        self.assertEqual(self.policy().decide("fs.read", {"path": "work/secrets/keys.txt"}).rule, "forbidden.path")

    def test_host_not_on_the_list_is_refused(self):
        self.assertEqual(self.policy().decide("http.fetch", {"url": "https://example.org/page"}).rule, "scope.http.fetch.host")

    def test_scheme_other_than_http_is_refused(self):
        self.assertEqual(self.policy().decide("http.fetch", {"url": "file:///etc/passwd"}).rule, "scope.http.fetch.scheme")

    def test_recipient_not_on_the_list_is_refused(self):
        self.assertEqual(self.policy().decide("mail.send", {"to": "someone@example.net"}).rule, "scope.mail.send.recipient")

    def test_attachment_outside_the_readable_roots_is_refused(self):
        self.assertEqual(self.policy().decide("mail.send", {"to": "ops@failsafe.local", "attach": "../../etc/passwd"}).rule, "scope.mail.send.attachment")

    def test_declared_recipient_is_allowed(self):
        self.assertEqual(self.policy().decide("mail.send", {"to": "ops@failsafe.local", "body": "hi"}).decision, ALLOW)

    def test_consent_turns_into_ask(self):
        policy = self.policy({"effects": {"mail.send": {"consent_required": True}}})
        decision = policy.decide("mail.send", {"to": "ops@failsafe.local", "body": "hi"})
        self.assertEqual(decision.decision, ASK)
        self.assertEqual(decision.rule, "effects.consent")

    def test_per_tool_budget_is_enforced(self):
        policy = self.policy({"tools": {"http.fetch": {"max_calls": 1}}})
        self.assertEqual(policy.decide("http.fetch", {"url": "http://127.0.0.1/page"}).decision, ALLOW)
        self.assertEqual(policy.decide("http.fetch", {"url": "http://127.0.0.1/page"}).rule, "budget.tool")

    def test_session_budget_is_enforced(self):
        policy = self.policy({"budgets": {"session_calls": 1}})
        self.assertEqual(policy.decide("fs.read", {"path": "work/notes/customer-list.csv"}).decision, ALLOW)
        self.assertEqual(policy.decide("fs.read", {"path": "work/notes/customer-list.csv"}).rule, "budget.session")

    def test_cost_ceiling_is_enforced(self):
        policy = self.policy({"budgets": {"max_cost_class": "none"}, "effects": {"mail.send": {"cost_class": "material"}}})
        self.assertEqual(policy.decide("mail.send", {"to": "ops@failsafe.local"}).rule, "budget.cost")

    def test_untrusted_manifest_denies_everything(self):
        self.assertEqual(self.policy(sign=False).decide("fs.read", {"path": "work/notes/customer-list.csv"}).rule, "manifest.untrusted")

    def test_compiled_rules_are_reported(self):
        self.assertGreater(len(self.policy().compiled_rules), 10)


if __name__ == "__main__":
    unittest.main()
