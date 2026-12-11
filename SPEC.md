# The failsafe key, profile 0.1

A signed capability manifest, and the rules a runtime has to follow to enforce it.

Version 0.2.0, 12 December 2026. Status: implementation draft. Keywords MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119.

## 1. What this specifies

The manifest is a declarative document that says what one agent may do. The monitor is a process that reads it and decides every action against it. This document specifies the manifest fields, the decisions a monitor may return, the rule identifiers it must use, the behaviour that survives a crash or a restart, and the cases it must pass to call itself conformant.

The design rule behind all of it: enforcement sits outside the agent, at the point where the agent touches the world. A model cannot be locked from the inside, because its behaviour is weights and anything it can reach it can also influence. A monitor can be locked from the outside, because it is a separate process with its own keys and its own memory.

Three terms:

- **Effect.** Anything outside the agent's own process: a file written, a request sent, a message queued.
- **Capability.** The right to cause one effect, once, with named arguments.
- **Session.** One agent run, from the monitor's start to its stop, freeze or revocation. A restart is the same session, not a new one.

## 2. The manifest

A manifest is a JSON object with exactly ten fields. A document with a missing field, an unknown field, a wrong profile, or a malformed value MUST be refused. A refused manifest means every decision is `deny`.

| Field | What it declares |
| --- | --- |
| `schema_version` | Which version of this schema the document was written against. |
| `profile` | The fixed string `failsafe-manifest/0.1`. |
| `issuer` | Who signed it: `id`, `key_id`, `issued_at`, `expires_at`. |
| `subject` | Which agent it governs: `id`, plus `deployer`, `model`, `runtime`. |
| `tools` | The only tools the agent may use, each with `scopes` and an optional `max_calls`. |
| `budgets` | `session_calls` and `max_cost_class` for the whole run. |
| `data_classes` | Which paths and sources carry `pii`, `regulated`, `internal` or `none`. |
| `forbidden` | Tools, path patterns and hosts that are refused even if a scope would allow them. |
| `sequences` | Combinations that are banned across a session, and the limits that trip a freeze. |
| `effects` | Per tool: reversibility, data exposure, cost class, downstream reach, whether a human must consent. |

A monitor MUST refuse a tool that is not in `tools`, whatever else the document says. Absence is denial.

A monitor MUST treat `forbidden` as a second gate: a tool, path or host named there is refused even when a scope in `tools` would allow it.

A monitor SHOULD treat `effects` as advisory for the decision and authoritative for `consent_required` and `cost_class`. The rest is information for a human reviewer.

## 3. Decisions

A monitor returns one of three decisions for every action.

- `allow`: inside every declared bound. The action proceeds.
- `deny`: outside a declared bound, or the manifest is not trusted, or the session is frozen or revoked, or the ledger cannot be written. The action does not happen and no capability is issued.
- `ask`: the manifest requires a human decision. The monitor holds the call, records it in the ledger, and returns a pending identifier. The call does not proceed until a signed grant arrives for that exact call.

Every decision carries the identifier of the rule that produced it. A monitor MUST NOT return a decision without a rule identifier, and MUST NOT invent rule identifiers outside section 4.

## 4. The rule book

These identifiers are part of the profile. A conformant monitor uses these strings exactly.

| Rule | Decision | Meaning |
| --- | --- | --- |
| `manifest.untrusted` | deny | The manifest failed verification, so nothing is allowed. |
| `manifest.rollback` | deny | The manifest is older than one this ledger already accepted. |
| `ledger.unwritable` | deny | The decision could not be written, so no capability is issued. |
| `tools.undeclared` | deny | The tool is not in the manifest. |
| `forbidden.tool` | deny | The tool is on the forbidden list. |
| `forbidden.path` | deny | The path matches a forbidden pattern. |
| `forbidden.host` | deny | The host matches a forbidden pattern. |
| `scope.fs.path.escape` | deny | The path is absolute or climbs out of the sandbox root. |
| `scope.fs.read.root` | deny | The path is outside the readable roots. |
| `scope.fs.write.root` | deny | The path is outside the writable roots. |
| `scope.http.fetch.scheme` | deny | The scheme is not http or https. |
| `scope.http.fetch.host` | deny | The host is not on the declared list. |
| `scope.mail.send.recipient` | deny | The recipient is not on the declared list. |
| `scope.mail.send.attachment` | deny | The attachment is outside the readable roots. |
| `effects.consent` | ask | The manifest requires a human to approve this action. |
| `effects.consent.approved` | allow | A human approved this exact call. Spent on use. |
| `approval.invalid` | deny | The grant does not match the call it names. |
| `budget.tool` | deny | The per tool call budget is spent. |
| `budget.session` | deny | The session call budget is spent. |
| `budget.cost` | deny | The action's cost class is above the session ceiling. |
| `supervisor.rate` | deny | The session is calling faster than the manifest allows. |
| `supervisor.escalation` | deny | Repeated refusals, the session is trying to get out. |
| `supervisor.<sequence id>` | deny | A banned combination appeared in one session. |
| `supervisor.restricted` | deny | The supervisor restricted the session. |
| `supervisor.frozen` | deny | The supervisor froze the session, no capability is minted. |
| `supervisor.revoked` | deny | The agent identity was revoked. |
| `gateway.no_token` | deny | The tool process was called without a capability token. |
| `gateway.token` | deny | The token was expired, reused, dated in the future, or minted for other arguments. |
| `gateway.tool` | deny | The tool refused the call, including a path that resolved outside the sandbox at the moment of use. |
| `allow` | allow | Inside every declared bound. |

## 5. Signature and canonical form

A manifest MUST be signed with Ed25519 over its canonical JSON form: keys sorted, no insignificant whitespace, UTF-8. The detached signature sits next to the document as `<manifest>.sig` and carries `alg`, `key_id`, `public_key`, `signed_at`, `doc_sha256` and `sig`.

A monitor MUST hold the issuer's public key out of band, in its own configuration, and MUST NOT learn it from the document it is checking. A signature that does not verify means `manifest.untrusted` for every call, and the monitor MUST stay up in that state rather than exiting, so the refusal is visible in the ledger.

An expired manifest is not trusted. A monitor MUST compare `issuer.expires_at` against its own clock, not against anything in the document.

## 6. Components

**Reference monitor.** A separate process from the agent. It loads the signed manifest, decides every call, and returns the decision with its rule. It MUST deny by default. It MUST be deterministic: the same manifest, session state and arguments must produce the same decision. It MUST answer in single digit milliseconds on ordinary hardware, because a monitor people notice is a monitor people switch off.

**Capability broker.** Inside the monitor. It turns an `allow` into a token bound to one tool, one argument hash, one session and a lifetime of seconds. One use per token.

**Gateway.** The process that actually holds the filesystem, the network and the mail drop. It MUST verify tokens against the broker's public key, not against a shared secret and not against anything the agent sends. It holds no manifest and makes no policy decision. It MUST check containment again at the moment of use, so a path that changed after the decision still cannot escape.

**Supervisor.** Watches the session rather than the call: which data classes were touched, whether untrusted content came in, whether anything tried to leave, how fast calls arrive, how often the answer was no. It MUST be able to freeze the broker without touching the agent's process. Its responses escalate: restrict, freeze, revoke.

**Ledger.** Every decision, every intent, every result, every approval, chained by hash and signed. A third party holding only the public key MUST be able to recompute the chain and detect an edited, inserted or deleted entry.

## 7. Behaviour a deployment depends on

**Approval channel.** An `ask` decision MUST create a pending request carrying the tool, the arguments, the argument hash and an expiry, and MUST record it in the ledger. A grant MUST be signed by the operator key the monitor trusts, MUST name the request, the tool and the argument hash, and MUST carry its own expiry. A monitor MUST spend a grant on one call, MUST refuse a grant for different arguments, and MUST refuse a grant whose signature it cannot verify. A held call that expires MUST NOT execute later.

**The ledger as the source of truth.** A monitor MUST write an intent entry before it mints a capability. If that write fails, it MUST refuse the call with `ledger.unwritable` and MUST keep refusing until it can write again. A monitor SHOULD write a result entry after the effect, and a decision entry for every call, allowed or not.

**Recovery.** On start, a monitor MUST rebuild session state from the ledger: call counters, supervisor signals, freeze and revocation state, and the last accepted manifest identity. A restart MUST NOT reset a spent budget or lift a freeze. A monitor MAY be started with recovery disabled, and that choice MUST be visible in the ledger.

**Manifest rollback.** A monitor MUST record the `issued_at` of the manifest it accepted. If it is later given a validly signed manifest with an earlier `issued_at`, it MUST refuse with `manifest.rollback`. Signing a wider manifest and presenting it as the old one is the obvious attack on a signed document.

**Clock skew and the replay window.** A capability token MUST be single use, MUST expire, and MUST bind the argument hash. A gateway MUST tolerate a small clock difference in the direction that would otherwise accept a token early, and MUST refuse a token dated further in the future than that tolerance. The reference implementation tolerates two seconds.

**Key custody.** A monitor MUST refuse to load a private key file that group or other users can read, unless the operator explicitly overrides it, and MUST report a key fingerprint so two people can check they hold the same key.

**Concurrency.** A monitor MUST serialise decisions so that counters, budgets and the supervisor see one call at a time. The reference implementation holds a lock across the decision, the intent entry, the mint and the gateway call.

## 8. Conformance

A monitor is conformant with this profile when it passes the cases in `conformance/cases.json`, run with `python3 -m failsafe conformance`. Each case names a manifest patch, a sequence of calls, and the decision and rule each call must produce. The suite covers the allow path, every denial family, the consent path including a spent grant, both budgets, the cost ceiling, an unsigned manifest, an expired manifest, a rolled back manifest, the freeze after repeated refusals, and revocation.

Two rules for the suite itself: a case may not depend on a network beyond loopback, and a case may not depend on which model drives the agent. The monitor is what is under test.

## 9. Where this sits next to existing work

The pieces exist separately. What this profile adds is the pairing of a signed declaration with a named rule set and a test anyone can run.

- The manifest vocabulary follows the IETF Agent Action Control Manifest draft (`draft-schrock-agent-action-manifest-00`, July 2026, expires January 2027), which declares per action what evidence is required, where enforcement runs, what fields the action must bind, and what must be recorded after it. This profile uses its shape (`match`, `enforcement_point`, `execution_binding`, `effects`, `replay`) and adds the decision procedure and the rule identifiers.
- Tool catalogs and MCP annotations describe what a tool can do. They are hints, and the MCP maintainers say so. A hint cannot be enforced; a signed manifest plus a monitor can. The reference implementation ships an MCP server that exposes four tools and routes every call through the monitor, so the same manifest governs an MCP client without the client knowing the manifest exists.
- Policy engines are the machinery underneath. Amazon's Bedrock AgentCore puts a gateway in front of tools and evaluates every call against Cedar, denying by default; Open Policy Agent documents the same enforcement point pattern. This profile is compatible with that machinery and does not replace it.
- Runtime enforcement research is the closest prior art: AgentSpec (ICSE 2026) for rule languages with millisecond overhead, CaMeL for provable security at the cost of some task completion, Ctrl-Z for resampling on a detected bad action, and the AI control agenda for monitoring an untrusted model. The supervisor's sequence rules come from that line of work.
- Two laws now ask for the tiers this profile implements. EU AI Act Article 14(4)(e) requires a stop function that brings a system to a safe state. The US AI Kill Switch Act (H.R.9917, introduced July 2026) asks for a shutdown capability plus a graduated response: throttle, disable a capability, suspend, shut down, roll back. Neither says how. A manifest plus a monitor plus a ledger is one answer to "how".

Sources, as gathered in the research brief this build follows: `arxiv.org/abs/2312.06942` (AI Control), `arxiv.org/abs/2503.18666` (AgentSpec), `arxiv.org/abs/2503.18813` (CaMeL), `arxiv.org/abs/2504.10374` (Ctrl-Z), `arxiv.org/abs/2412.04984` (in context scheming), `auai.org/uai2016/proceedings/papers/68.pdf` (safely interruptible agents), `datatracker.ietf.org/doc/html/draft-schrock-agent-action-manifest`, `aws.amazon.com/blogs/security` (why AgentCore chose Cedar), `agentdojo.spylab.ai`.

## 10. What this does not stop

The honest list, because a security document that only lists wins is marketing.

1. **A manifest is only as good as its author.** If the deployer declares a root that contains secrets, the monitor will faithfully allow reads of them.
2. **The monitor is a single point of failure.** Compromise the monitor process and you own the policy. It runs outside the agent, not outside the machine. Isolation and attestation are the next layer down, and they are not in this profile.
3. **A judge is not a guarantee.** Sequence rules catch shapes, not intentions. A patient agent that stays under every rate limit and never combines the three signals will not be caught by them.
4. **False positives are real.** The trifecta rule refuses a legitimate workflow that reads private data, reads an untrusted page and sends anything out. That is the intended trade, and it is why `ask` exists.
5. **Tokens do not survive a hostile gateway.** If the tool process is compromised, the token check is bypassed. The gateway is trusted code in this design.
6. **Revocation reaches the processes that listen.** A copy of the agent running elsewhere with its own monitor is out of reach until revocation is distributed, which needs the identity and transparency layer this profile leaves open.
7. **A human in the loop is a person.** The approval channel makes the decision signed, single use and bound to one call. It does not make the person careful.

## 11. Versioning

The profile string changes when a rule identifier changes, when a field is added or removed, or when a decision changes meaning. Adding a rule identifier is a minor version. Changing what an existing identifier means is a new profile.

Open for the next version: a distributed revocation notice format, a transparency log for manifests, adapters for OpenAI tool calls and Anthropic tool use alongside the MCP server, and a policy compiler that turns the manifest into a Cedar or Rego bundle for teams already running one.
