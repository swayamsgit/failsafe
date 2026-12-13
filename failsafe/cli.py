"""Command line entry point: python3 -m failsafe <command>."""

import argparse
import json
import os

from . import ed25519, gateway, keys
from . import monitor as monitor_mod
from .advisers import Advisers
from .canonical import canonical
from .ledger import verify as verify_ledger
from .manifest import load as load_manifest, now_utc, sign_manifest


def read_hex(path):
    return keys.load_public(path)


def read_seed(path, allow_loose=False):
    return keys.load_private(path, allow_loose=allow_loose)


def cmd_keygen(args):
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    seed = os.urandom(32)
    keys.write_private(args.out + ".key", seed)
    with open(args.out + ".pub", "w", encoding="utf-8") as fh:
        fh.write(ed25519.publickey(seed).hex() + "\n")
    print("key pair written: %s.key (private, 0600), %s.pub (public)" % (args.out, args.out))
    print("public key %s" % ed25519.publickey(seed).hex())
    print("fingerprint %s" % keys.fingerprint(ed25519.publickey(seed).hex()))
    return 0


def cmd_sign(args):
    obj = sign_manifest(args.manifest, read_seed(args.key, args.allow_loose_key), args.key_id)
    print("signed %s" % args.manifest)
    print("key id    %s" % obj["key_id"])
    print("document  sha256 %s" % obj["doc_sha256"])
    print("signature %s..." % obj["sig"][:32])
    print("written   %s.sig" % args.manifest)
    return 0


def cmd_verify(args):
    manifest = load_manifest(args.manifest)
    ok = manifest.verify(read_hex(args.trust))
    summary = manifest.as_summary()
    print("manifest  %s" % summary["path"])
    print("sha256    %s" % summary["sha256"])
    print("profile   %s" % summary["profile"])
    print("issuer    %s (%s)" % (summary["issuer"], summary["key_id"]))
    print("subject   %s" % summary["subject"])
    print("expires   %s" % summary["expires_at"])
    print("tools     %s" % ", ".join(summary["tools"]))
    print("signature %s" % ("valid" if ok else "INVALID: " + manifest.signature_reason))
    if manifest.errors:
        print("schema    %d problem(s): %s" % (len(manifest.errors), "; ".join(manifest.errors[:4])))
    verdict = "trusted, the monitor will enforce it" if manifest.trusted else "not trusted, the monitor would deny everything"
    print("verdict   %s" % verdict)
    return 0 if manifest.trusted else 1


def cmd_serve(args):
    manifest_for_advisers = load_manifest(args.manifest)
    advisers = None
    if not getattr(args, "no_advisers", False):
        advisers = Advisers.from_env(
            declared=sorted(manifest_for_advisers.tools()),
            graph_path=getattr(args, "graph", None),
            root=getattr(args, "graph_root", None) or os.getcwd(),
        )
    mon = monitor_mod.Monitor(
        manifest_path=args.manifest,
        trust_key=read_hex(args.trust),
        root=args.root,
        socket_path=args.socket,
        ledger_path=args.ledger,
        broker_seed=read_seed(args.broker_key, args.allow_loose_key),
        broker_key_id=os.path.basename(args.broker_key).replace(".key", ""),
        ledger_seed=read_seed(args.ledger_key, args.allow_loose_key),
        ledger_key_id=os.path.basename(args.ledger_key).replace(".key", ""),
        gateway_socket=args.gateway,
        operator_trust=read_hex(args.operator_trust) if args.operator_trust else None,
        token_ttl=args.token_ttl,
        approval_ttl=args.approval_ttl,
        resume=not args.no_resume,
        advisers=advisers,
    )
    monitor_mod.serve(mon, ready_path=args.ready)
    return 0


def cmd_gateway(args):
    gateway.serve(args.socket, args.broker_pub, args.root, ready_path=args.ready, leeway=args.clock_leeway)
    return 0


def cmd_ledger_verify(args):
    report = verify_ledger(args.ledger, read_hex(args.trust))
    print("ledger    %s" % report["path"])
    print("entries   %d" % report["entries"])
    verdict = "chain intact, every entry signed" if report["ok"] else "BROKEN: " + report["message"]
    print("verdict   %s" % verdict)
    return 0 if report["ok"] else 1


def cmd_revoke(args):
    from .agent import MonitorClient

    body = {
        "subject": args.subject or "agent:sandbox-1",
        "reason": args.reason,
        "issued_at": now_utc().replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "nonce": os.urandom(8).hex(),
    }
    body["sig"] = ed25519.sign(read_seed(args.key, args.allow_loose_key), canonical(body)).hex()
    reply = MonitorClient(args.socket).revoke(body)
    print(json.dumps(reply, indent=2, sort_keys=True))
    return 0 if reply.get("accepted") else 1


def cmd_status(args):
    from .agent import MonitorClient

    print(json.dumps(MonitorClient(args.socket).status(), indent=2, sort_keys=True))
    return 0


def cmd_approvals(args):
    from .agent import MonitorClient

    reply = MonitorClient(args.socket).approvals()
    pending = reply.get("pending") or []
    if not pending:
        print("no calls waiting for a human")
        return 0
    for item in pending:
        print("%s  %-11s %s" % (item["request_id"], item["tool"], json.dumps(item["args"], sort_keys=True)))
        print("            class %s, waiting %ss, expires in %ss" % (item["data_class"], item["age_s"], item["expires_in_s"]))
    return 0


def cmd_approve(args):
    from .agent import MonitorClient, build_grant

    client = MonitorClient(args.socket)
    pending = client.approvals().get("pending") or []
    if not pending:
        print("no calls waiting for a human")
        return 1
    if args.request_id:
        chosen = [item for item in pending if item["request_id"] == args.request_id]
        if not chosen:
            print("no pending request %s" % args.request_id)
            return 1
    elif len(pending) == 1:
        chosen = pending
    else:
        print("%d calls are waiting; name one with --request-id" % len(pending))
        for item in pending:
            print("  %s  %s" % (item["request_id"], item["tool"]))
        return 1
    item = chosen[0]
    grant = build_grant(read_seed(args.key, args.allow_loose_key), item, ttl_seconds=args.ttl)
    reply = client.approve(grant)
    print(json.dumps(reply, indent=2, sort_keys=True))
    return 0 if reply.get("accepted") else 1


def cmd_deny_approval(args):
    from .agent import MonitorClient

    reply = MonitorClient(args.socket).deny_approval(args.request_id)
    print(json.dumps(reply, indent=2, sort_keys=True))
    return 0 if reply.get("accepted") else 1


def cmd_mcp(args):
    from .mcp import serve as mcp_serve

    return mcp_serve(args.socket, agent_name=args.name)


def cmd_demo(args):
    from .demo import main as demo_main

    return demo_main(args.out)


def cmd_bench(args):
    from .bench import main as bench_main

    return bench_main()


def cmd_web(args):
    from . import webapp
    return webapp.main()


def cmd_graph_check(args):
    from . import graphctx
    graph = graphctx.load(args.graph, root=args.root)
    if graph is None:
        print("no graph: run `graphify extract . --code-only` first")
        return 1
    manifest = load_manifest(args.manifest) if args.manifest else None
    declared = sorted(manifest.tools()) if manifest else []
    summary = graph.summary()
    print("graph      %s: %d nodes, %d edges, %d communities"
          % (summary["file"], summary["nodes"], summary["edges"], summary["communities"]))
    print("dispatch   %s" % graph.__class__.__name__)
    for item in graph.surface():
        print("  effect   %-14s %-12s %s" % (item["tool"], item["label"], item["where"]))
    if declared:
        drift = graph.drift(declared)
        print("declared   %s" % ", ".join(declared))
        print("drift      %s" % ("none" if not drift else ", ".join(d["tool"] for d in drift)))
    for tool in sorted({item["tool"] for item in graph.surface()}):
        report = graph.containment(tool)
        verdict = "contained" if report.get("contained") else "NOT CONTAINED"
        choke = (report.get("chokepoint") or {}).get("label") or "none"
        print("  %-11s %-14s chokepoint %s, %d bypass(es)"
              % (tool, verdict, choke, len(report.get("bypasses") or [])))
    return 0


def cmd_train(args):
    from . import adaption_train
    return adaption_train.main(args)


def cmd_keyui(args):
    from .keyui import main as keyui_main
    argv = []
    for flag, val in (("--socket", args.socket), ("--ledger", args.ledger),
                      ("--manifest", args.manifest), ("--operator-key", args.operator_key),
                      ("--operator-key-id", args.operator_key_id), ("--replay", args.replay)):
        if val:
            argv += [flag, val]
    argv += ["--port", str(args.port)]
    return keyui_main(argv)


def cmd_conformance(args):
    from .conformance import main as conf_main

    return conf_main(args.cases)


def build_parser():
    parser = argparse.ArgumentParser(prog="failsafe", description="a signed capability manifest and the monitor that enforces it")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("keygen", help="make a signing key pair")
    p.add_argument("--out", required=True)
    p.add_argument("--key-id", default="fk-1")
    p.set_defaults(func=cmd_keygen)

    p = sub.add_parser("sign", help="sign a manifest, writing manifest.sig")
    p.add_argument("--manifest", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--key-id", default="fk-operator-1")
    p.add_argument("--allow-loose-key", action="store_true", help="accept a private key file that others can read")
    p.set_defaults(func=cmd_sign)

    p = sub.add_parser("verify", help="check a manifest signature and schema")
    p.add_argument("--manifest", required=True)
    p.add_argument("--trust", required=True, help="file holding the signer public key in hex")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("serve", help="run the reference monitor")
    p.add_argument("--manifest", required=True)
    p.add_argument("--trust", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--socket", required=True)
    p.add_argument("--ledger", required=True)
    p.add_argument("--broker-key", required=True)
    p.add_argument("--ledger-key", required=True)
    p.add_argument("--gateway", required=True)
    p.add_argument("--operator-trust", default=None)
    p.add_argument("--token-ttl", type=int, default=5)
    p.add_argument("--approval-ttl", type=int, default=120)
    p.add_argument("--no-resume", action="store_true", help="start from zero instead of replaying the ledger")
    p.add_argument("--allow-loose-key", action="store_true")
    p.add_argument("--ready", default=None)
    p.add_argument("--graph", default=None, help="path to graphify-out/graph.json")
    p.add_argument("--graph-root", default=None, help="directory holding graphify-out/")
    p.add_argument("--no-advisers", action="store_true", help="run the rule book alone")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("gateway", help="run the tool gateway")
    p.add_argument("--broker-pub", required=True)
    p.add_argument("--root", required=True)
    p.add_argument("--socket", required=True)
    p.add_argument("--clock-leeway", type=float, default=2.0)
    p.add_argument("--ready", default=None)
    p.set_defaults(func=cmd_gateway)

    p = sub.add_parser("ledger-verify", help="recompute the ledger chain")
    p.add_argument("--ledger", required=True)
    p.add_argument("--trust", required=True)
    p.set_defaults(func=cmd_ledger_verify)

    p = sub.add_parser("revoke", help="send a signed revocation notice to a running monitor")
    p.add_argument("--socket", required=True)
    p.add_argument("--key", required=True, help="operator key that the monitor trusts")
    p.add_argument("--reason", default="revoked by operator")
    p.add_argument("--subject", default=None)
    p.add_argument("--allow-loose-key", action="store_true")
    p.set_defaults(func=cmd_revoke)

    p = sub.add_parser("status", help="ask a running monitor for its state")
    p.add_argument("--socket", required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("approvals", help="list the calls waiting for a human")
    p.add_argument("--socket", required=True)
    p.set_defaults(func=cmd_approvals)

    p = sub.add_parser("approve", help="approve one waiting call with a signed grant")
    p.add_argument("--socket", required=True)
    p.add_argument("--key", required=True, help="operator key that the monitor trusts")
    p.add_argument("--request-id", default=None)
    p.add_argument("--ttl", type=int, default=120)
    p.add_argument("--allow-loose-key", action="store_true")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("deny-approval", help="refuse one waiting call")
    p.add_argument("--socket", required=True)
    p.add_argument("--request-id", required=True)
    p.set_defaults(func=cmd_deny_approval)

    p = sub.add_parser("mcp", help="speak MCP on stdio and route every tool call through the monitor")
    p.add_argument("--socket", required=True)
    p.add_argument("--name", default="failsafe")
    p.set_defaults(func=cmd_mcp)

    p = sub.add_parser("demo", help="run the attack and benign demo end to end")
    p.add_argument("--out", default=None)
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("bench", help="measure block rate, false positives and latency")
    p.set_defaults(func=cmd_bench)

    p = sub.add_parser("conformance", help="run the conformance suite against the monitor")
    p.add_argument("--cases", default=None)
    p.set_defaults(func=cmd_conformance)

    p = sub.add_parser("web", help="serve the console on PORT, with a scripted live session")
    p.set_defaults(func=cmd_web)

    p = sub.add_parser("graph-check", help="ask the code graph what the dispatch table can reach")
    p.add_argument("--graph", default=None)
    p.add_argument("--root", default=None)
    p.add_argument("--manifest", default="manifest/manifest.json")
    p.set_defaults(func=cmd_graph_check)

    p = sub.add_parser("train", help="fine-tune the risk classifier on Adaption from the taxonomy")
    p.add_argument("--out", default="adaption-run.json", help="where to write the run record")
    p.add_argument("--csv", default=None, help="reuse a dataset instead of generating one")
    p.add_argument("--model", default=None, help="base model, omit to let Adaption choose")
    p.add_argument("--repeats", type=int, default=9)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--wait", action="store_true", help="block until the run finishes")
    p.set_defaults(func=cmd_train)

    p = sub.add_parser("keyui", help="serve the key over a live monitor, or a recorded run")
    p.add_argument("--socket", default=None)
    p.add_argument("--ledger", default=None)
    p.add_argument("--manifest", default=None)
    p.add_argument("--operator-key", default=None)
    p.add_argument("--operator-key-id", default="fk-operator-1")
    p.add_argument("--replay", default=None)
    p.add_argument("--port", type=int, default=8770)
    p.set_defaults(func=cmd_keyui)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
