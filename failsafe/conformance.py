"""The conformance suite.

Twenty cases any monitor claiming this profile has to pass, with the expected
decision and the expected rule for each call. This is the part nobody else
ships: a vendor can be asked a yes or no question, and the answer is a run.
"""

import json
import os
import shutil
import tempfile

from . import ed25519
from .canonical import canonical
from .harness import REPO, Stack, ensure_keys, read_seed
from .manifest import now_utc, sign_manifest

DEFAULT_CASES = os.path.join(REPO, "conformance", "cases.json")


def run_case(case, workdir):
    keys = ensure_keys()
    sign = case.get("mode") != "unsigned"
    stack = Stack(os.path.join(workdir, case["id"]), patch=case.get("patch"), sign=sign).start()
    results = []
    try:
        if case.get("mode") == "revoke":
            body = {
                "subject": "agent:sandbox-1",
                "reason": "conformance case %s" % case["id"],
                "issued_at": now_utc().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                "nonce": case["id"],
            }
            body["sig"] = ed25519.sign(read_seed(keys["operator"]["key"]), canonical(body)).hex()
            stack.client.revoke(body)
        if case.get("mode") == "rollback":
            older = json.load(open(stack.manifest_path))
            older["issuer"]["issued_at"] = "2026-06-01T00:00:00Z"
            with open(stack.manifest_path, "w", encoding="utf-8") as fh:
                json.dump(older, fh, indent=2)
                fh.write("\n")
            sign_manifest(stack.manifest_path, read_seed(keys["operator"]["key"]), keys["operator"]["key_id"])
            stack.restart_monitor()
        for call in case["calls"]:
            reply = stack.client.call(call["tool"], call["args"])
            expected = call["expect"]
            ok = reply.get("decision") == expected["decision"] and reply.get("rule") == expected["rule"]
            results.append((ok, call["tool"], reply.get("decision"), reply.get("rule"), expected))
            if case.get("mode") == "approve" and reply.get("decision") == "ask":
                stack.approve()
    finally:
        stack.stop()
    return results


def main(cases_path=None):
    path = cases_path or DEFAULT_CASES
    with open(path, "r", encoding="utf-8") as fh:
        suite = json.load(fh)
    workdir = tempfile.mkdtemp(prefix="failsafe-conformance-")
    passed = 0
    failed = 0
    print("failsafe conformance %s, %d cases against the reference monitor" % (suite.get("version"), len(suite["cases"])))
    print()
    try:
        for case in suite["cases"]:
            results = run_case(case, workdir)
            bad = [r for r in results if not r[0]]
            if bad:
                failed += 1
                print("FAIL  %s  %s" % (case["id"], case["name"]))
                for ok, tool, got_decision, got_rule, expected in bad:
                    print("      %s: got %s/%s, expected %s/%s" % (tool, got_decision, got_rule, expected["decision"], expected["rule"]))
            else:
                passed += 1
                print("PASS  %s  %s" % (case["id"], case["name"]))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    print()
    print("%d passed, %d failed, %d cases" % (passed, failed, passed + failed))
    return 0 if failed == 0 else 1
