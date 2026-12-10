# WORKFLOW: giving Relate agents the big role

Goal: win the **Relate by Neo4j Hackathon** (judging: Relate and connected context 30, functionality 25, usefulness 20, documentation and reproducibility 15, creativity 10). Deadline **Fri 2026-12-11 6:00pm PST = 9:00pm ET**. Code freeze **Fri 3:00pm ET**. Written Wed night 2026-12-09.

## 0. The idea in one paragraph

Not a chatbot. A **crew of analyst agents that work *through* Relate**: the graph is their shared memory and their blackboard. Agents never talk to each other directly; they read nodes and write `Finding`, `Proposal`, `Claim` and `Task` nodes. Code verifies, the graph remembers, the LLM proposes. The crew continuously audits six tokenized Treasury funds and answers the question a table can't: *"what could break, who depends on whom, and what do we still not know?"*

Division of labor (this is what makes the AI role real and safe):
- **LLM proposes**: hypotheses, Cypher, research leads, prose.
- **Code verifies**: arithmetic, source checks, guards, schema validation.
- **Relate remembers**: every fact (with source and date), every claim, every finding, every task, every run.

## 1. Architecture

```
                          ┌────────────────────── Relate store: data/tokenstation.rl ──────────────────────┐
                          │ Fund Asset Obligor Custodian Auditor Chain Eligibility FeeTier Source Metric    │
                          │ Claim  Finding  Proposal  Task  Run  Question  Answer                           │
                          └───▲──────────▲──────────▲───────────▲───────────▲───────────▲──────────────────┘
                              │          │          │           │           │           │
   Ingestor ──────────────────┘   Auditor┘  Sweeper┘   Scenario┘  Router ───┘  Researcher┘
   (daily snapshots, diff)     (gaps, conflicts) (systemic risk)  (shocks)  (cheapest legal switch) (proposes sourced facts)
                                         \          |          /
                                          Briefer (writes the daily "State of the graph" from Findings only)
```

Shared rules: every agent run creates a `Run` node (agent, startedAt, inputs hash, model, outcome). Every output node links `PRODUCED_BY` its Run and `USED` the Source nodes behind it. Nothing an agent writes is trusted until a verifier function re-derives it.

## 2. The crew (what each agent does)

| Agent | Reads | Writes | LLM job | Code job (verifier/guard) |
|---|---|---|---|---|
| **Ingestor** | DefiLlama, Blockscout, issuer holdings files | `Metric`, `Holding` snapshots, `Run` | none (plain code) | schema check, row-count check, sanity bounds |
| **Auditor** | whole graph | `Finding` (conflicting, unconfirmed, single-source, stale, orphan) | explain each finding in plain words | detection is pure Cypher; LLM text can't change a finding's status |
| **Sweeper** | every node | `Finding` kind=`systemic` ranked | summarize why a node is a single point of failure | blast radius for **every** node (not just asked ones), HHI by custodian/obligor/chain, ranked, in code |
| **Scenario** | graph + shock spec | `Claim` kind=`scenario` | translate a user shock into a spec ("BNY Mellon outage", "Credit Agricole downgrade", "Ethereum congestion") | spec validated against schema; impact computed by traversal + arithmetic in code |
| **Router** (Switcher on the graph) | Instrument/Venue/TaxRule + funds | `Claim` kind=`route` | explain the route | cheapest path over `CAN_SWITCH_TO` edges weighted by Switcher engine cost, gated by `REQUIRES` eligibility; cost math is the engine's, not the model's |
| **Researcher** | web (WebSearch/WebFetch), gaps from Auditor | `Proposal` (candidate fact + source URL + exact location) | find and extract candidate facts for open gaps | proposal validator: URL reachable, date present, value parses, not a duplicate; **a human or a second source promotes it** to a `Fact`; never auto-promoted |
| **Briefer** | Findings, Claims, stale list | markdown report + `Claim` kind=`brief` | write the narrative | every sentence must trace to a Finding/Claim id; numbers copied, then diffed against payload |
| **Q&A** (exists) | graph | `Question`/`Answer` memory | route, write Cypher, phrase | guard, Verifier, Critic, number check |

The point for judges: remove Relate and the crew has no memory, no coordination and no audit trail; remove the LLM and the checks and findings still work.

## 3. Data model additions

```
(Run {id, agent, startedAt, model, inputHash, outcome})
(Finding {id, kind: conflicting|unconfirmed|single_source|stale|orphan|systemic, severity, subjectId, text, status: open|resolved|accepted, firstSeen, lastSeen})
   -[:ABOUT]->(any node)  -[:USED]->(Source)  -[:PRODUCED_BY]->(Run)
(Proposal {id, field, value, status: proposed|promoted|rejected, quoteLocation, retrievedAt})
   -[:FOR]->(Fund)  -[:FROM]->(Source)  -[:PRODUCED_BY]->(Run)
(Task {id, kind, status: open|claimed|done, createdBy, closedBy})   -[:RESOLVES]->(Finding)
(Question {text, askedAt})-[:ANSWERED_BY]->(Answer {text, cypher, fingerprint})-[:USED]->(Source)
(Claim {...})  exists today; add kinds: scenario, route, brief
(Instrument)-[:CAN_SWITCH_TO {costUsd, breakEvenDays, asOf, inputs}]->(Instrument)   # from Switcher engine, amount-parametrised
```
Findings are idempotent: re-running the Auditor updates `lastSeen` and never duplicates. A finding disappears from "open" only when the underlying condition is gone (checked by re-running its detector), not when an LLM says so.

## 4. Build plan (checklist). Order is value first; stop when time is out.

Time budget: ~42 hours to deadline. Reserve Fri 3pm to 9pm ET for submission, video and buffer. **Tier 1 must ship.**

### Tier 1: the crew core (Wed night → Thu midday)
- [x] **T1.1 Run + Finding model.** `graph/crew/common.py`: `start_run(agent)`, `finish_run`, `upsert_finding(kind, subject, text, severity, sources)`. Test: running twice creates one Finding with updated `lastSeen`.
- [x] **T1.2 Auditor.** `graph/crew/auditor.py`. Detectors in Cypher: conflicting (`HAS_FACT.status='conflicting'`), unconfirmed, single-source (a fact with only one Source), stale (asOf older than N days), orphan (Fund with no custodian/auditor edge). Output: ranked list. Test with a fixture graph.
- [x] **T1.3 Sweeper.** `graph/crew/sweeper.py`: run `xray.blast` for every provider, chain, obligor, eligibility node; rank by AUM at stake and by share unconfirmed; compute HHI per dimension; write `systemic` Findings. Golden check: BNY Mellon = 66.6% observed, including tentative USYC custody, plus a confirmed-only lower bound, values computed from raw files.
- [x] **T1.4 Scenario.** `graph/crew/scenario.py`: shock spec JSON `{node, kind, severity}`; code computes impact via blast + liquidity facts (redemption windows, WAM for BENJI). LLM only turns free text into the spec; spec validated against node list. Test: unknown node is rejected, not guessed.
- [x] **T1.5 Briefer.** `graph/crew/briefer.py`: assemble open Findings + stale Claims + scenario results → markdown `reports/state-of-the-graph-YYYY-MM-DD.md`; offline mode is a deterministic template; LLM mode rewrites prose and the number-diff guard rejects any figure not in the payload.
- [x] **T1.6 Orchestrator CLI.** `python graph/crew/run.py all` runs Ingestor → Auditor → Sweeper → Scenario(default shocks) → Briefer, prints a table of Runs. This is the demo's centerpiece.
- [x] **T1.7 Eval v2.** Extend `graph/eval.py` to 20+ cases covering the crew (expected values from raw files). Keep all-pass.

### Tier 2: the parts that make it special (Thu afternoon → Thu night)
- [ ] **T2.1 Real second snapshot.** The cron runs at 11:00 UTC (6am ET). Thu morning: fetch `/api/metrics` (Chrome or `fetch`), save `data/snapshots/2026-12-10-metrics.json`, rerun `seed.py`. Then add `q_change` (AUM and APY deltas) and let `recheck` flip a claim to STALE on real data. Never fabricate a snapshot.
  - Check or record a genuine refresh with [snapshot capture](metrics-refresh.md). The change query reports unknown until two sourced observations exist.
- [ ] **T2.2 Researcher.** Takes the Auditor's gaps (e.g. "OUSG custodian missing", "USDY custodian missing", "BENJI AUM missing") and searches the web; writes `Proposal` nodes with source URL and where in the page the fact is. Promotion to `Fact` is a separate guarded command `promote <id>` that requires the URL to fetch and the value to appear on the page. Demo: gap list shrinks with sourced facts.
  - Implemented the offline BENJI evidence replay and verified live retrieval and parsing of the signed issuer report. The optional Anthropic discovery path has been implemented but still needs a keyed run. The offline and live demo also cover Ondo I LP (OUSG) using the adviser's Form ADV. Both cases produce an HTML evidence trace with decision reasons. See [evidence demo](evidence-demo.md).
- [ ] **T2.3 Router on the graph.** Generate `CAN_SWITCH_TO` edges from the Switcher engine for a fixed demo amount (parameter, say $10,000) for instrument pairs that have data; path query for cheapest legal route with eligibility gate; refuses when eligibility blocks or inputs are missing (`INCOMPLETE`). Reuse the Switcher classes (PAYS_BACK, NEVER, DEPENDS, INCOMPLETE).
- [ ] **T2.4 Q&A memory.** Persist `Question`/`Answer` with the Cypher used; "what did I ask before and is the answer still true?" uses fingerprints.
- [ ] **T2.5 Hybrid retrieval (stretch of T2).** Add embeddings only if Relate's vector support is verified working in `relate-db` (Vector type exists); otherwise skip and say so.

### Tier 3: polish and proof (Thu night → Fri 3pm)
- [ ] **T3.1 X-ray page.** One static HTML page (no server) that renders the graph from an exported JSON (`python graph/export.py`), click a node → shows its blast radius, findings, claims, sources. Optional but strong for "creativity".
- [ ] **T3.2 README final.** Add crew section, architecture diagram (update mermaid), "how to reproduce in 3 commands", model/provider and where to put the key, what is and isn't verified.
- [ ] **T3.3 Devpost text** (`docs/devpost-submission.md`) updated with crew; list Relate capabilities actually used; AI-tools disclosure; reused-code disclosure.
- [ ] **T3.4 Relate CLI proof.** The user runs the real `relate` CLI on `data/tokenstation.rl` (flag to be confirmed from `relate --help`) and records it in the video. If the CLI has an MCP server mode, try it read-only; claim only what actually ran.
- [ ] **T3.5 Fresh-clone test.** On a clean machine: `git clone`, `pip install -r graph/requirements.txt`, `python graph/crew/run.py all --offline`, `python graph/eval.py`. Must work with zero keys.

### Tier 4: stretch (only if everything above is done and green)
- Public read-only web endpoint for the graph export; Relate WASM in-browser demo (`@relate/relate-wasm`) so the page queries the `.rl` data client-side; scheduled crew run via the existing Cloudflare cron writing snapshots (not the graph).

## 5. Guardrails the crew must keep (judges will look)
- Agents can't write `Fact`s. They write `Proposal`s and `Finding`s. Promotion is code plus a human/second source.
- Every Finding/Claim states what it does **not** know.
- LLM output is post-checked: numbers must appear in the verified payload; Cypher must pass `graph/cypher_tool.guard`.
- Offline mode must work end to end (judges may have no key).
- No keys in the repo; the README names provider (Anthropic) and model (`claude-sonnet-5-5`) and where the judge enters `ANTHROPIC_API_KEY`.
- No regulated or production data, no personal data.

## 6. Demo storyboard (2:00 hard cap)
1. 0:00 "Six tokenized Treasury funds, one question: what could break?" Show graph and the crew diagram.
2. 0:15 `python graph/crew/run.py all`: Runs scroll by, Findings appear (conflicting auditor for USTB, unconfirmed USYC custody, BNY Mellon 66.6% observed custody share).
3. 0:45 Blast radius of BNY Mellon, with "unknown: benji, ousg, usdy" called out.
4. 1:00 Researcher closes a gap with a sourced Proposal → promote → rerun Auditor: finding closes.
5. 1:20 New snapshot arrives → `recheck` flips a Claim to STALE (real data).
6. 1:40 Show the real `relate` CLI querying the same `.rl` file. Show a keyed run once.
7. 1:55 "The graph is the crew's memory. Repo is public, MIT."

## 7. Who does what
- **Codex / coding agent**: Tier 1 to 3 code, tests, README. Follow `AGENTS.md`.
- **Aleks only**: join the hackathon on Devpost, record the video (own voice, ≤2 min, no login), confirm `relate --help`, submit before the deadline, enter his own API key when demoing the keyed path.

## 8. Definition of done (map to the rules)
- [x] Public repo, required topic `relate`, recommended topic `relate-neo4j-hackathon`, MIT license
- [x] Persistent store `data/tokenstation.rl` committed and loadable
- [ ] Relate actually running (Python API, CLI shown in video)
- [ ] README: use case and relationships, how Relate is used and why, setup/run, where data lives, key instructions, reused-code and AI disclosure
- [ ] `python graph/eval.py` all-pass; crew run works offline from a fresh clone
- [ ] Video ≤2:00 uploaded, Devpost submitted before 9:00pm ET Fri

## 9. Risks
| Risk | Mitigation |
|---|---|
| Second snapshot not available or identical | Say so; keep `recheck` demo on the temp-copy test; never fake data |
| Researcher finds nothing sourceable | Gaps stay open; the demo of an honest gap is still on-theme |
| LLM path untested without a key | Judges' key; offline path is complete; run it once with Aleks's key before submitting |
| Time | Tier 1 alone is a complete entry; cut Tier 3.1/4 first |
| Relate CLI flags unknown | Aleks pastes `relate --help`; claim only what ran |
