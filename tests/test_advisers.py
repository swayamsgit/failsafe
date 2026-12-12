"""The advisers may only add friction, and must never break the monitor."""

import json
import os
import unittest

from failsafe import advisers, graphctx, learned, taxonomy, triage
from failsafe.policy import ALLOW, ASK, DENY, Decision

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GRAPH = os.path.join(ROOT, "graphify-out", "graph.json")


def allow(tool="mail.send"):
    return Decision(ALLOW, "allow", "inside every declared bound", "internal", tool=tool, args={})


class FakeLearned:
    model = "fake-model"
    stats = {}

    def __init__(self, tier):
        self.tier = tier

    def available(self):
        return True

    def why_unavailable(self):
        return ""

    def classify(self, tool, args, context):
        return {"tier": self.tier, "category": "test", "rationale": "because the test says so"}


class FakeTriage:
    model = "fake-triage"
    stats = {}

    def available(self):
        return True

    def why_unavailable(self):
        return ""

    def explain(self, *a, **k):
        return {"ok": True, "text": "two sentences", "receipt": "sig"}


class AdviserTest(unittest.TestCase):
    def test_no_advisers_leaves_the_decision_alone(self):
        decision, advisory = advisers.Advisers().review(allow(), "mail.send", {}, {})
        self.assertEqual(decision.decision, ALLOW)
        self.assertFalse(advisory["enabled"])

    def test_a_high_tier_escalates_an_allow_to_ask(self):
        layer = advisers.Advisers(learned=FakeLearned("high"))
        decision, advisory = layer.review(allow(), "mail.send", {"to": "x"}, {})
        self.assertEqual(decision.decision, ASK)
        self.assertEqual(decision.rule, "learned.tier.high")
        self.assertEqual(advisory["escalated_by"], "learned.tier.high")

    def test_a_low_tier_never_loosens_a_deny(self):
        layer = advisers.Advisers(learned=FakeLearned("low"))
        denied = Decision(DENY, "forbidden.host", "no", "internal", tool="http.fetch", args={})
        decision, _advisory = layer.review(denied, "http.fetch", {}, {})
        self.assertEqual(decision.decision, DENY)
        self.assertEqual(decision.rule, "forbidden.host")

    def test_an_unavailable_adviser_is_silent(self):
        layer = advisers.Advisers(learned=learned.LearnedRisk(api_key=None, model=None))
        decision, advisory = layer.review(allow(), "mail.send", {}, {})
        self.assertEqual(decision.decision, ALLOW)
        self.assertEqual(advisory["learned"]["tier"], "unknown")

    def test_a_brief_is_carried_but_never_required(self):
        layer = advisers.Advisers(learned=FakeLearned("high"), triage=FakeTriage())
        decision, advisory = layer.review(allow(), "mail.send", {}, {})
        brief = layer.brief("mail.send", {}, decision, advisory, [])
        self.assertTrue(brief["ok"])
        self.assertEqual(brief["receipt"], "sig")


@unittest.skipUnless(os.path.exists(GRAPH), "no graphify-out/graph.json in this checkout")
class GraphTest(unittest.TestCase):
    def setUp(self):
        self.graph = graphctx.Graph(GRAPH)

    def test_the_surface_is_the_dispatch_table(self):
        tools = {item["tool"] for item in self.graph.surface()}
        self.assertTrue({"fs.write", "http.fetch", "mail.send"} <= tools)

    def test_every_effect_is_contained_by_the_gateway(self):
        for tool in ("mail.send", "http.fetch", "fs.write"):
            report = self.graph.containment(tool)
            self.assertTrue(report["checked"], tool)
            self.assertTrue(report["contained"], tool)
            self.assertEqual(report["chokepoint"]["file"], "failsafe/gateway.py")

    def test_drift_is_reported_when_the_manifest_is_narrower(self):
        drift = self.graph.drift(["fs.read", "fs.write"])
        self.assertIn("mail.send", {d["tool"] for d in drift})

    def test_assess_is_contained_for_the_real_manifest(self):
        with open(os.path.join(ROOT, "manifest", "manifest.json"), encoding="utf-8") as fh:
            declared = sorted(json.load(fh)["tools"])
        verdict = self.graph.assess("mail.send", {}, declared)
        self.assertEqual(verdict["verdict"], "contained")
        self.assertEqual(verdict["drift"], [])


class TaxonomyTest(unittest.TestCase):
    def test_the_dataset_clears_the_platform_minimum(self):
        rows = taxonomy.rows()
        self.assertGreaterEqual(len(rows), 1000)
        tiers = {row["tier"] for row in rows}
        self.assertEqual(tiers, {"low", "elevated", "high"})

    def test_every_row_parses_as_json(self):
        for row in taxonomy.rows()[:200]:
            json.loads(row["instruction"])
            verdict = json.loads(row["response"])
            self.assertIn(verdict["tier"], ("low", "elevated", "high"))
            self.assertTrue(verdict["rationale"])

    def test_the_split_leaves_a_holdout(self):
        train, holdout = taxonomy.split()
        self.assertTrue(train and holdout)
        self.assertGreater(len(train), len(holdout))


class OfflineClientTest(unittest.TestCase):
    def test_a_client_with_no_key_says_so_and_never_calls_out(self):
        risk = learned.LearnedRisk(api_key=None, model=None)
        self.assertFalse(risk.available())
        verdict = risk.classify("mail.send", {"to": "x"}, {})
        self.assertEqual(verdict["tier"], "unknown")
        self.assertEqual(risk.stats["calls"], 0)

    def test_the_triage_client_with_no_key_says_so(self):
        t = triage.Triage(api_key=None)
        self.assertFalse(t.available())
        out = t.explain("mail.send", {}, allow(), {}, [])
        self.assertFalse(out["ok"])


if __name__ == "__main__":
    unittest.main()
