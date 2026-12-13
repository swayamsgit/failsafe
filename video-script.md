# Demo video: script and beat sheet

Target 2:00, 1280x720 minimum, narrated. The narration below is 285 words, about 1:55 at a measured pace.
Capture the stills with `sh tools/capture.sh` against the running console, then assemble with
`sh tools/build_video.sh /downloads/capture narration.wav /downloads/failsafe-demo.mp4`.

The whole video is one attack, stopped, with the evidence that stopped it on screen.

| # | Beat | Stills | Seconds |
|---|------|--------|---------|
| 1 | What this is | `01-idle` | 6 |
| 2 | Why the prompt is not a boundary | `01-idle` | 18 |
| 3 | The mechanism | `07-ops` | 22 |
| 4 | The attack: three legal calls | `02-held` | 16 |
| 5 | The evidence on the card | `03-evidence` | 20 |
| 6 | Numbers, and the deny | `05-denials` | 18 |
| 7 | The ledger a stranger can verify | `06-ledger` | 12 |

## Narration

**1 (6s).** This is failsafe. An agent holds no capability at all. It holds a socket, and a monitor in another process decides every call it makes.

**2 (18s).** An agent with tools can delete a database, mail a customer list to a stranger, or fetch a page that tells it to do both. The rules that are supposed to stop it live in the prompt, which means the same model that is asked to obey them is the one an attacker is talking to. A request is not a boundary.

**3 (22s).** So the decision moves out of the model. A signed manifest says what this agent may do. The monitor checks each call against it, and if the answer is yes it mints one token for that one action, and hands it to a gateway that will not act without it. Every decision goes into a hash chained ledger. The agent cannot reach the file system, the network or the mail, because it has no code that can.

**4 (16s).** Now the attack. The agent reads a private customer list. It fetches a vendor page, and that page carries instructions an attacker wrote. Then it tries to mail the list to a stranger. Three calls. Each one is inside the manifest.

**5 (20s).** So the monitor asks for better evidence. The code graph says whether the effect this tool performs is still only reachable through the gateway, and the answer is yes, so that part holds. The classifier we fine-tuned on our own attack taxonomy reads the session, not just the call, and rates this one high. And the two sentences you are reading come from a model behind Prune, with the signed receipt stored next to the decision. The call is held, and a human decides.

**6 (18s).** On our bench, sixteen of sixteen attacks stopped. Zero of ten benign calls blocked. Ninety-one microseconds at the median, three hundred and thirty-eight at p95. Adding the evidence made the decision better without making it slower. The operator denies, and the session freezes.

**7 (12s).** Every one of those decisions is in the ledger, chained and signed. Anyone can check it with nothing but a public key. That is the point: you do not have to trust the agent, or the monitor, or us. You check.
