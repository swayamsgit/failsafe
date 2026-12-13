# failsafe

A signed capability manifest, and a monitor that enforces it from outside the agent.

The agent process holds no file, network or mail capability. It has a socket. Every action it wants is a message to a monitor in another process, which decides against a signed manifest, mints a token for that one action if the answer is yes, and hands the token to a gateway that will not act without it. Every decision lands in a hash chained ledger that a stranger can verify with nothing but a public key.

Zero dependencies. Python 3.9 and up, standard library only. The Ed25519 implementation is in `failsafe/ed25519.py` and is checked against the RFC 8032 test vector.

## Why

Every agent framework ships tools. Almost none of them ship a place outside the model where a tool call is actually refused. Prompt-level rules are a request, not a boundary: the same model that is asked to respect them is the one an attacker is talking to. failsafe moves the decision out of the model, gives it a signed input, and makes the refusal checkable after the fact.

## The three questions a decision gets

The rule book is deterministic and blind on purpose: it reads the tool name and the arguments and returns allow, ask or deny with the rule that produced it. Three outside opinions sit between it and the broker, and all three may only make the monitor **stricter**. An allow can become a hold. A deny never becomes anything else. A missing key, a missing graph, a timeout or a malformed answer all mean "no opinion", so the monitor degrades to exactly the rule book it shipped with.

**The code graph (Graphify).** The manifest promises that the only way to an effect is through the gateway. That is a claim about the shape of the program, so on every call the monitor asks the code graph: which effect functions can the dispatch table actually reach, does every path to this tool still run through `Gateway.handle`, and can the code dispatch a tool the manifest never declared. Drift or a bypass turns an allow into a hold. The graph is built by `graphify extract . --code-only` into `graphify-out/graph.json` and walked with no model calls at all.

**The trained classifier (Adaption).** The rule book knows a write is inside the declared root. It does not know the write lands in the directory the manifest labels as personal data, two calls after the agent read a page an attacker wrote. That judgement is a model's job, so we generated a dataset from the same taxonomy the bench attacks come from (1,242 rows, `failsafe/taxonomy.py`), fine-tuned `openai/gpt-oss-120b` on it with AutoScientist, and the monitor asks the resulting model to rate each request in the context of the session. A high tier turns an allow into a hold. The run record is in `adaption-run.json`.

**The operator's briefing (Prune).** An approval card that says "irreversible" is true and useless. The two sentences a person actually needs, about what the agent is doing and what the worst case is, come from a model reached through Prune's gateway, and the signed receipt for that call is kept in the ledger next to the decision it explains. Prune routes between the providers it fronts; the receipt shows which one answered.

## Run it

```
cd failsafe-key
python3 -m failsafe demo          # three attacks, a benign workflow, an approval, a restart
python3 -m failsafe bench         # block rate, false positives, latency, sixteen attacks
python3 -m failsafe conformance   # 22 cases any conformant monitor has to pass
python3 -m failsafe graph-check   # what the code graph says the dispatch table can reach
python3 -m unittest discover -s tests -v
```

The demo builds a sandbox under `demo/run/`, signs a manifest, starts the gateway and the monitor as separate processes, serves two pages on loopback (one of them poisoned), and drives a deterministic stand-in agent through six sessions. It then checks the ledger, tampers with it, tampers with the manifest, revokes the agent, and kills the monitor to show what is left.

## The console

```
PORT=8080 FAILSAFE_PASS=... python3 -m failsafe web
```

Signs a manifest, starts the gateway and the monitor as child processes, serves the key console on `PORT` behind HTTP basic auth, and keeps the composition attack running on a loop so the ledger is never empty and the approval card is always real. `render.yaml` deploys it as is.

## Numbers, from this repo

```
attack attempts stopped   16 of 16
benign calls blocked      0 of 10
decision latency          p50 91 us   p95 338 us   p99 3508 us over 52 decisions
conformance               22 of 22
unit tests                86
```

## Layout

```
manifest/manifest.json        the signed example, four tools
spec/manifest.schema.json     JSON Schema, ten fields, additionalProperties false
SPEC.md                       the profile: fields, decisions, rule book, recovery, limits
failsafe/manifest.py          load, validate, verify, sign
failsafe/policy.py            the decision procedure and the rule book
failsafe/broker.py            short lived per action tokens
failsafe/gateway.py           the only process that touches the world
failsafe/supervisor.py        sequence rules, restrict, freeze, revoke
failsafe/ledger.py            hash chained signed record and its verifier
failsafe/monitor.py           the sidecar: decisions, approvals, recovery, revocation
failsafe/mcp.py               MCP server on stdio, routed through the monitor
failsafe/graphctx.py          the Graphify graph, asked before a capability is minted
failsafe/taxonomy.py          the training set, generated from the attack taxonomy
failsafe/adaption_train.py    upload, train, and record the Adaption run
failsafe/learned.py           the adapted classifier, stdlib client
failsafe/triage.py            the operator briefing, through Prune
failsafe/advisers.py          the three opinions, and the rule that they only tighten
failsafe/webapp.py            the console, deployed
failsafe/keyui.py             the console itself: live ledger, approvals, revocation
```

## What it does not do

It does not stop an agent that never asks the monitor. It is a boundary, and a boundary only holds if the thing behind it has no other exit: the gateway is that exit, and the graph check exists to keep that true. It does not judge intent; the classifier gives an opinion about one call in a session, and a human still decides the held ones. The keys under `keys/` are a throwaway development pair generated on this machine; run `keygen` and keep the private half somewhere else before this goes near anything real.

## HackOdisha 6.0

Built 12 December 2026, inside the event window, and published to this repository on 13 December with that history. Sponsor surfaces used for real, not named: **Graphify** (the code graph decides whether an allow is held), **Adaption** (the classifier is a model we fine-tuned on our own data), **Prune** (the operator briefing, with the signed receipt in the ledger), **ArgosX** (the deployed console is scanned and the findings fixed). Livefolio, ResumeFit, Fueler and Teamski are perks with no build surface.
