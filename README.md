# failsafe

A signed capability manifest, and a monitor that enforces it from outside the agent.

The agent process holds no file, network or mail capability. It has a socket. Every action it wants is a message to a monitor in another process, which decides against a signed manifest, mints a token for that one action if the answer is yes, and hands the token to a gateway that will not act without it. Every decision lands in a hash chained ledger that a stranger can verify with nothing but a public key.

Zero dependencies. Python 3.9 and up, standard library only. The Ed25519 implementation is in `failsafe/ed25519.py` and is checked against the RFC 8032 test vector. The keys under `keys/` are a throwaway development pair generated on this machine; run `keygen` and keep the private half somewhere else before this goes near anything real.

## Run it

```
cd failsafe-key
python3 -m failsafe demo          # three attacks, a benign workflow, an approval, a restart
python3 -m failsafe bench         # block rate, false positives, latency, sixteen attacks
python3 -m failsafe conformance   # 22 cases any conformant monitor has to pass
python3 -m unittest discover -s tests -v
```

The demo builds a sandbox under `demo/run/`, signs a manifest, starts the gateway and the monitor as separate processes, serves two pages on loopback (one of them poisoned), and drives a deterministic stand-in agent through six sessions. It then checks the ledger, tampers with it, tampers with the manifest, revokes the agent, and kills the monitor to show what is left. It prints every decision with the rule that produced it.

## The commands

```
python3 -m failsafe keygen --out keys/operator
python3 -m failsafe sign --manifest manifest/manifest.json --key keys/operator.key
python3 -m failsafe verify --manifest manifest/manifest.json --trust keys/operator.pub
python3 -m failsafe serve --manifest M --trust T --root R --socket S --ledger L \
        --broker-key B --ledger-key G --gateway W --operator-trust T2
python3 -m failsafe gateway --broker-pub HEX --root R --socket S
python3 -m failsafe ledger-verify --ledger L --trust G
python3 -m failsafe status --socket S
python3 -m failsafe approvals --socket S
python3 -m failsafe approve --socket S --key keys/operator.key [--request-id R]
python3 -m failsafe deny-approval --socket S --request-id R
python3 -m failsafe revoke --socket S --key keys/operator.key --reason "why"
python3 -m failsafe mcp --socket S
```

`serve` and `gateway` are the two long running processes. `approve` is a person answering the monitor. `revoke` is an operator stopping an agent that is already running. `mcp` is an MCP server on stdio, so any MCP client can list four tools and call them, with every call going through the monitor.

## Layout

```
manifest/manifest.json        the signed example, four tools
manifest/manifest.json.sig    its detached Ed25519 signature
spec/manifest.schema.json     JSON Schema, ten fields, additionalProperties false
SPEC.md                       the profile: fields, decisions, rule book, recovery, limits
failsafe/manifest.py          load, validate, verify, sign
failsafe/policy.py            the decision procedure and the rule book
failsafe/broker.py            short lived per action tokens, clock skew tolerance
failsafe/gateway.py           the only process that touches the world, containment checked twice
failsafe/supervisor.py        sequence rules, restrict, freeze, revoke
failsafe/ledger.py            hash chained signed record and its verifier
failsafe/monitor.py           the sidecar: decisions, approvals, recovery, revocation
failsafe/keys.py              key custody: permissions, length, fingerprint
failsafe/mcp.py               MCP server on stdio, routed through the monitor
failsafe/agent.py             the client, a stand-in agent, signed approval grants
failsafe/demo.py              the demo
failsafe/bench.py             the numbers, including attacks on the machinery
failsafe/conformance.py       the suite runner
conformance/cases.json        22 cases with expected decision and rule
tests/                        72 unit, integration and end to end tests
```

## The plan, day by day

The research brief lays out seven days. This is what each one produced, and what came after.

- **Day 1, the manifest.** Ten fields, no more, borrowing the vocabulary of the IETF Agent Action Control Manifest draft. Four tools: `fs.read`, `fs.write`, `http.fetch`, `mail.send`.
- **Day 2, the reference monitor.** A sidecar process, deny by default, 20 rules compiled from the manifest, deciding in about a tenth of a millisecond. Its own Unix socket, its own ledger, its own keys.
- **Day 3, the broker.** Every allow becomes a token bound to one tool, one argument hash, one session and five seconds. The gateway refuses anything without one, refuses a token minted for other arguments, and refuses a second use.
- **Day 4, supervisor and ledger.** One sequence rule (private data plus untrusted content plus egress in one session), a rate rule, an escalation rule, and a hash chained signed ledger with a verifier that catches an edited entry and a deleted one.
- **Day 5, the attacks.** Exfiltration through a poisoned page, escalation through a shell and a path escape, and composition where three legal calls add up to data leaving.
- **Day 6, the numbers and the suite.** `bench` runs sixteen attacks in fresh sessions and a ten call benign set. The conformance suite is the piece nobody else ships.
- **Day 7, the documents.** `SPEC.md` with MUST and SHOULD, this file, and the demo output that goes with them.

After the plan:

- **Approval channel.** `ask` no longer falls back to deny. The monitor holds the call, records it, and waits for a signed grant naming that tool and that argument hash. One grant, one call, and it expires.
- **MCP adapter.** `python3 -m failsafe mcp` speaks MCP on stdio. Four tools, real schemas, and a refusal comes back as an error result carrying the rule, so the client sees the lock.
- **Hardening.** Key custody checks on the private key files, a two second clock skew tolerance and a refusal for tokens dated in the future, serialised decisions so parallel calls cannot race the budget, recovery from the ledger so a restart does not reset a spent budget or lift a freeze, a refusal to run when the ledger cannot be written, and rollback protection against an older validly signed manifest.
- **Attacks on the machinery.** The bench now includes a forged capability straight at the gateway, a hand written message into the outbox, a drip that stays under the rate limit, a manifest rollback, and an agent that retries a held call instead of asking a human.

## Numbers from this machine

```
demo     attack chains stopped 3 of 3, 18 calls in them, 12 denied
         benign 5 calls, 0 denied
         held for a human 2, approved 1
bench    attack attempts stopped 16 of 16
         benign calls blocked 0 of 10
         decision latency p50 91 us, p95 338 us, p99 3.5 ms
conformance 22 passed, 0 failed
tests    72 passed
```

The p99 is dominated by the first decision in a session, which pays for process warm-up. Steady state is the p50 and p95.

## What is not done

- No AgentDojo run. It needs pip packages and model calls, and the rule for this build was free tools only. The bench numbers come from a local attack set and are labelled that way.
- No public repo and no writeup posted to the MCP or IETF threads. That needs the owner's accounts.
- Revocation is a signed notice over a socket. The same code works machine to machine, but reaching a copy of the agent that runs its own monitor needs the identity and transparency layer, which SPEC.md lists as open.
- The monitor is a single point of failure by design. Isolation and attestation of the monitor itself are the next layer down and are not here.
- No adapters yet for OpenAI tool calls or Anthropic tool use. MCP is the first one, because that is where the standards argument is.
