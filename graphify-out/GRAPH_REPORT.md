# Graph Report - failsafe-key  (2026-12-13)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 565 nodes · 1453 edges · 23 communities (21 shown, 2 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 92 edges (avg confidence: 0.87)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7
- Community 8
- Community 9
- Community 10
- Community 11
- Community 12
- Community 13
- Community 14
- Community 15
- Community 16
- Community 17
- Community 18
- Community 19
- Community 20
- Community 21
- Community 22

## God Nodes (most connected - your core abstractions)
1. `Stack` - 41 edges
2. `canonical()` - 35 edges
3. `MonitorClient` - 24 edges
4. `PolicyTest` - 23 edges
5. `main()` - 23 edges
6. `Monitor` - 22 edges
7. `sign_manifest()` - 20 edges
8. `sha256_hex()` - 20 edges
9. `KeyServer` - 19 edges
10. `build_parser()` - 19 edges

## Surprising Connections (you probably didn't know these)
- `McpTest` --uses--> `Stack`  [INFERRED]
  tests/test_mcp.py → failsafe/harness.py
- `main()` --calls--> `KeyServer`  [EXTRACTED]
  demo/key_run.py → failsafe/keyui.py
- `main()` --calls--> `KeyServer`  [EXTRACTED]
  demo/key_video.py → failsafe/keyui.py
- `McpTest` --uses--> `McpServer`  [INFERRED]
  tests/test_mcp.py → failsafe/mcp.py
- `LedgerTest` --uses--> `Ledger`  [INFERRED]
  tests/test_core.py → failsafe/ledger.py

## Import Cycles
- None detected.

## Communities (23 total, 2 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.09
Nodes (25): main(), main(), main(), target_of(), attacks(), benign_set(), custom_attack(), main() (+17 more)

### Community 1 - "Community 1"
Cohesion: 0.08
Nodes (34): clock(), direction_g(), direction_h(), direction_i(), esc(), main(), short(), world_of() (+26 more)

### Community 2 - "Community 2"
Cohesion: 0.08
Nodes (29): MonitorClient, build_parser(), cmd_approvals(), cmd_approve(), cmd_bench(), cmd_conformance(), cmd_demo(), cmd_deny_approval() (+21 more)

### Community 3 - "Community 3"
Cohesion: 0.11
Nodes (14): b64d(), b64e(), canonical(), sha256_hex(), short_hash(), Ledger, _ts(), verify() (+6 more)

### Community 4 - "Community 4"
Cohesion: 0.07
Nodes (5): build_grant(), Stack, EndToEndTest, ApprovalTest, RestartTest

### Community 6 - "Community 6"
Cohesion: 0.13
Nodes (24): instructions_in(), parse_instruction(), TransportError, approval_session(), attack_a(), attack_b(), attack_c(), benign() (+16 more)

### Community 7 - "Community 7"
Cohesion: 0.12
Nodes (3): Monitor, Decision, Supervisor

### Community 8 - "Community 8"
Cohesion: 0.17
Nodes (6): Broker, Gateway, serve(), _serve_connection(), BrokerTest, TokenTest

### Community 9 - "Community 9"
Cohesion: 0.08
Nodes (25): effects, fs.read, fs.write, http.fetch, mail.send, consent_required, cost_class, data_exposure (+17 more)

### Community 10 - "Community 10"
Cohesion: 0.12
Nodes (6): KeyServer, do_GET(), do_POST(), _send(), LedgerTail, _target_of()

### Community 11 - "Community 11"
Cohesion: 0.11
Nodes (3): Manifest, validate(), ManifestTest

### Community 12 - "Community 12"
Cohesion: 0.25
Nodes (14): H(), modp_inv(), point_add(), point_compress(), point_decompress(), point_equal(), point_mul(), publickey() (+6 more)

### Community 14 - "Community 14"
Cohesion: 0.30
Nodes (7): execute(), fs_read(), fs_write(), http_fetch(), _inside(), mail_send(), ToolError

### Community 15 - "Community 15"
Cohesion: 0.20
Nodes (9): budgets, max_cost_class, session_calls, forbidden, hosts, paths, tools, profile (+1 more)

### Community 16 - "Community 16"
Cohesion: 0.28
Nodes (9): match, match, match, max_calls, scopes, name, protocol, hosts (+1 more)

### Community 17 - "Community 17"
Cohesion: 0.25
Nodes (8): data_classes, default, paths, sources, work/notes/, work/out/, work/tasks/, http.fetch

### Community 18 - "Community 18"
Cohesion: 0.29
Nodes (8): max_calls, scopes, max_calls, scopes, roots, tools, fs.read, fs.write

### Community 19 - "Community 19"
Cohesion: 0.40
Nodes (5): issuer, expires_at, id, issued_at, key_id

### Community 20 - "Community 20"
Cohesion: 0.40
Nodes (5): max_calls_per_minute, max_denials_before_freeze, sequences, banned, limits

### Community 21 - "Community 21"
Cohesion: 0.40
Nodes (5): match, max_calls, scopes, recipients, mail.send

### Community 22 - "Community 22"
Cohesion: 0.40
Nodes (5): subject, deployer, id, model, runtime

## Knowledge Gaps
- **2 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Stack` connect `Community 4` to `Community 0`, `Community 2`, `Community 13`, `Community 6`?**
  _High betweenness centrality (0.078) - this node is a cross-community bridge._
- **Are the 5 inferred relationships involving `Stack` (e.g. with `MonitorClient` and `EndToEndTest`) actually correct?**
  _`Stack` has 5 INFERRED edges - model-reasoned connections that need verification._
- **Should `Community 0` be split into smaller, more focused modules?**
  _Cohesion score 0.09164535379369139 - nodes in this community are weakly interconnected._
- **Why does `canonical()` connect `Community 3` to `Community 0`, `Community 2`, `Community 4`, `Community 6`, `Community 7`, `Community 8`, `Community 10`, `Community 11`?**
  _High betweenness centrality (0.058) - this node is a cross-community bridge._
- **Should `Community 1` be split into smaller, more focused modules?**
  _Cohesion score 0.07692307692307693 - nodes in this community are weakly interconnected._
- **Why does `build_manifest()` connect `Community 0` to `Community 11`, `Community 3`, `Community 5`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Should `Community 2` be split into smaller, more focused modules?**
  _Cohesion score 0.08408163265306122 - nodes in this community are weakly interconnected._