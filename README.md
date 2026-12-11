# Token Station × Relate: context, connected

**Token Station audits the dependencies behind six tokenized Treasury products.**
It traces who holds or services the assets, what a provider disruption could
touch, and where the evidence runs out. The crew records findings, investigation
tasks and reviewed proposals in one Relate graph alongside market data from
Token Station and fee and tax data from True-Cost Switcher.

## Audit an OUSG switch in the browser

[Open the integrated app](https://token-station.aleksarriola.workers.dev/#/switch) or [try issuer approval in a private example](https://token-station.aleksarriola.workers.dev/?example=issuer#/switch). Relate saves audits on this device. The browser demo requires no account or API key. It runs Relate WASM, with Python audit rules executed in Pyodide.

1. Select **Restart example**, then **Prepare judge walkthrough**. The example opens BUIDL → OUSG with a 32% limit and stages the December 9 publication.
2. In **The evidence desk**, open **Record a decision**, enter a reviewer and rationale, choose **Accept publication** and select **Record decision**.
3. Inspect the review queue. The October baseline of 31.70% crossed the limit at 33.41% in the December 9 observation. BENJI → USTB keeps its original revision. Use **Restart example** to start a fresh historical replay. The personal audit screen shows the separately scheduled Ondo monitor.

## See what the evidence changes

[Open the two-case judge walkthrough](JUDGE.md) to inspect the results in your browser.
The [BENJI release guide](docs/evidence-demo.md#build-the-benji-release) builds
one offline ZIP covering the rejected custody proposal, dated auditor approval,
approval retry, and a simulated withdrawal with the reopened research task.

Token Station shows the same Relate questions **before review, after rejection,
and after approval**. The OUSG example starts with an auditor gap. A real filing
names an auditor, so it cannot resolve the custody gap. Approving the auditor
evidence changes the auditor's dependency path and closes that finding. The
custody finding stays open and the saved BNY Mellon custody claim stays fresh.

Run the replay below with `--fund ousg` for Ondo's regulatory filing or omit it
for BENJI's issuer report. Add `--save-graph reports/audit.rl` to keep a standalone
Relate database. The demo emits an HTML decision view and machine-readable
`impact.json`. The [CI workflow](.github/workflows/evidence-impact.yml) runs the
replay for both funds, reopens both graphs and checks that they regenerate the
same views.

## Try the offline demo

Use Python 3.11 or later on a platform supported by `relate-db`.

```sh
git clone --branch main --single-branch https://github.com/aleksarriola-max/token-station.git
cd token-station
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r graph/requirements.txt
python graph/crew/research_demo.py --reports reports/evidence-demo --approve
python graph/eval.py
```

The demo prints the original BENJI investigation task, a wrong-role evidence
rejection, and the supported auditor relationship with its SEC source. It
resolves the original finding on a temporary graph copy and writes before and
after reports under `reports/evidence-demo/`. No API key is needed. See the
[evidence and recording guide](docs/evidence-demo.md).

For the full crew, run `python graph/crew/run.py all --offline`. That command
writes Run, Finding and Claim records to `data/tokenstation.rl` and a dated brief
to `reports/`. The checked-in store is ready to load. Run `python graph/seed.py`
if you need to rebuild the input graph from source files.

Educational tool. The underlying [Token Station app](https://token-station.aleksarriola.workers.dev)
and [True-Cost Switcher](https://true-cost-switcher.aleksarriola.workers.dev)
are also available online. The integrated audit above includes the cost receipt.

## Why a graph

On-chain transparency shows balances, not dependencies. The question "what is this fund ultimately exposed to, and how much of the category sits with one custodian?" is a multi-hop traversal across funds, assets, obligors, custodians, auditors and chains. In a table you join six ways; in Relate it is a path.

Relationships in `data/tokenstation.rl` (162 nodes, 206 edges):

    (Fund)-[:HOLDS {marketValueUsd, asOf}]->(Asset)-[:ISSUED_BY]->(Obligor)
    (Asset)-[:OF_CLASS]->(AssetClass)
    (Fund)-[:CUSTODIED_BY | AUDITED_BY | ADMINISTERED_BY | TRANSFER_AGENT_IS {status, asOf, source}]->(provider)
    (Fund)-[:ON_CHAIN]->(Chain)   (Fund)-[:REQUIRES]->(Eligibility)   (Fund)-[:CHARGES]->(FeeTier)
    (Fund)-[:REDEEMS_VIA]->(RedemptionWindow)   (Fund)-[:TWIN_OF]->(ETF)   (Fund)-[:HAS_METRIC]->(Metric)
    (Fund|ETF|Instrument)-[:HAS_FACT {field, status, asOf}]->(Source {url, publisher, date})
    (Venue), (TaxRule): the Switcher's curated fee and tax data on the same Instrument nodes

Every amount carries `asOf`. Every curated fact points to a Source node. Status is `confirmed`, `unconfirmed` or `conflicting`, and the agent repeats that status instead of hiding it.

## Dependency analysis and claim history

**Blast radius** (`python graph/xray.py blast "The Bank of New York Mellon"`): pick any node and the graph walks its dependents: which funds, how much AUM, how much of that rests on an *unconfirmed* edge, and which funds the graph cannot see (no edge on record is reported as "unknown", never as "not affected"). Works for custodians, auditors, administrators, chains, issuers, eligibility classes and, through holdings, obligors (`"Credit Agricole CIB SA"` gives BENJI's $150M repo exposure).

**Living ledger** (`record`, `claims`, `recheck`): a blast-radius analysis can be stored back in the same Relate store as a `Claim` node with `ABOUT` edges to what it concerns and `USED` edges to the sources behind it, plus a fingerprint of its verified numbers. When the data changes (a new daily snapshot, a superseded fact), `recheck` recomputes the recorded blast claims from the current graph and marks the ones that no longer hold STALE. Recorded blast claims survive `seed.py` rebuilds, so the store accumulates what the system has asserted and can tell you which assertions to retire. `graph/test_xray.py` proves it on a temp copy: change one fund's AUM and only the claims that depend on it go stale.

    python graph/xray.py blast "The Bank of New York Mellon"
    python graph/xray.py record "The Bank of New York Mellon"
    python graph/xray.py recheck

**In the web app:** `#/network` renders the same graph as an interactive page (click a node for its blast radius), and a slow-drifting copy of it sits behind the hero. Both read `public/graph.json`, exported from Relate by `python graph/export.py`; the numbers come from `graph/xray.py`, not from the browser. `#/anatomy?fund=benji` is a scroll-driven case study per fund (wallet, gate, fund, vault, what is inside, exit) that follows one dollar and draws every stage from that fund's recorded data; gaps render as fog, never as a guess. Motion stops under `prefers-reduced-motion`.

## Analyst crew and evidence handoff

Run `python graph/crew/run.py all --offline` to validate source snapshots, audit
the graph, sweep dependencies, run three scenarios and write a dated brief. Every
stage records a Run in the same Relate store.

The [evidence demo](docs/evidence-demo.md) shows the Auditor finding a missing
BENJI auditor relationship, the Researcher proposing evidence from a reviewed
SEC filing, and the verifier rejecting that evidence for a different role.
Explicit approval records the fiscal-period relationship on an isolated demo
copy. The next audit resolves the original missing-edge Finding.

## How Relate is used

- **Mode:** embedded, via the Python API (`relate.Database("data/tokenstation.rl")`), Cypher with parameters. The persistent store is the single file **`data/tokenstation.rl`**, committed to this repo.
- **Why:** multi-hop exposure, concentration by shared provider, pairwise overlap and eligibility traversal are path queries. Relate keeps them in one file with no server, so a judge runs them with `pip install`.
- **Capabilities used:** MERGE/CREATE writes with parameters, MATCH with multi-hop paths, OPTIONAL MATCH, aggregation (`sum`, `max`, `min`, `count`), `DISTINCT`, and `.rl` file persistence across processes.

## The agent (four stages)

    question -> Retriever -> Verifier -> Critic -> Writer -> answer + path + sources

1. **Retriever** picks a graph query and parameters (LLM routing if a key is set, keyword router otherwise) and runs it on Relate (`graph/queries.py`).
2. **Verifier** recomputes shares, totals, Herfindahl index and custody concentration in plain Python (`graph/verify.py`). The LLM never does arithmetic.
3. **Critic** is a rule-based gate: abstains on forecasts, advice and data the graph lacks; forces gaps (unconfirmed, conflicting, missing coverage) into the answer.
4. **Writer** writes in first person from verified facts only. The optional LLM can rank complete evidence rows by relevance. A missing, repeated or invalid index restores the original order. Figures, labels and caveats are rendered from verified data.

**Free-form Cypher.** When the fixed queries don't cover a question, the Retriever can have the model write Cypher from the graph's live schema (`graph/cypher_tool.py`). A code guard, not a prompt, enforces one statement, read clauses only (no CREATE/MERGE/SET/DELETE/CALL) and a 50-row cap, with one repair retry. You can also run your own query through the same guard and the Verifier/Critic/Writer path:

    python graph/agent.py --cypher "MATCH (f:Fund)-[c:CUSTODIED_BY]->(x:Custodian) RETURN f.id AS fund, x.name AS custodian, c.status AS status, c.source AS source, c.asOf AS asOf" --offline

The guard and the `--cypher` path are tested here; the model-written path needs a judge's key and was not run in my build environment. Relate's own CLI/MCP server was not used (its install script was blocked where I built this).

Queries built: trace and two-hop exposure (BENJI only, the only fund with a sourced full security-level holdings file), custody concentration, concentration index, yield/fees, pairwise comparison, eligibility traversal, freshness and gaps. Dated market comparisons use ingested observations where available. Full security-level coverage remains limited to BENJI in the graph snapshot.

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    A[Token Station facts<br/>d1/migrations + seed.json]
    B[Switcher curated data<br/>switcher/migrations]
    C[DefiLlama snapshot<br/>AUM, APY]
    D[BENJI holdings file<br/>2026-11-30]
  end
  A & B & C & D --> S[graph/seed.py]
  S --> R[(Relate store<br/>data/tokenstation.rl)]
  Q[Question] --> RT[Retriever<br/>Cypher on Relate]
  R --> RT --> V[Verifier<br/>recompute in code] --> CR[Critic<br/>abstain, gaps] --> W[Writer<br/>first person + sources]
  W --> ANS[Answer with path and sources]
```

## Optional Anthropic integration

**LLM key (optional, for routing and evidence ranking):** the agent uses the Anthropic API, model `claude-sonnet-5-5`. Judges enter their own key with `export ANTHROPIC_API_KEY=...` (also `pip install anthropic`) before running `python graph/agent.py "<question>"`. Keys are never committed (`.env*` is git-ignored). Without a key everything runs offline with the deterministic router and writer, and the recorded answers in `eval/golden-questions.md` show the output.

Where persistent data lives: `data/tokenstation.rl` (graph), `data/snapshots/` (live metrics and holdings as fetched), `data/curated/` (extra sourced facts), `d1/migrations/` and `data/seed.json` (Token Station facts), `switcher/migrations/` (Switcher curated data).

## Evaluation

The [recorded evaluation](eval/golden-questions.md) covers 25 offline cases across
Q&A and the crew. Expected financial values come from the raw source snapshots.
The separate Researcher test covers reviewer approval, role mismatch, changed
evidence and abstention. The demo uses reviewed evidence from `data/research/`.
The BENJI demo also supports a tested no-key fetch and verification of the issuer's annual report. The optional Anthropic web discovery and evidence-selection paths have not been verified. See the [live verification commands](docs/evidence-demo.md#live-issuer-verification).

## Data honesty

- BENJI holdings are the **whole fund** as of 2026-11-30 (about $1.38B), not only the tokenized share class, and were extracted from the issuer's published file with an LLM-assisted fetch; they are unaudited. 113 rows, matched to the document's row count.
- Custody concentration reports confirmed AUM and possible additional AUM separately against the same five-fund denominator: no custodian is on record for OUSG and USDY, and USYC's custody is unconfirmed. BENJI has no AUM in the DefiLlama snapshot.
- AUM and APY: DefiLlama, fetched 2026-12-09. RWA.xyz data is not redisplayed.

## Reused code and AI disclosure

Both projects were started 2026-12-08 and 2026-12-09, inside the contest window, by the same author. `switcher/` vendors curated data from [true-cost-switcher](https://github.com/aleksarriola-max/true-cost-switcher), which stays a standalone app. Token Station's engine, Worker and UI predate the graph work and are not the contest entry; the graph (`graph/`, `data/tokenstation.rl`, `eval/`) is.

Significant AI use: development used Anthropic Claude Code and OpenAI Codex under the author's direction. Codex helped implement and test the crew, the evidence replay, and the submission documentation. Third-party tools: relate-db, Cloudflare Workers and D1, DefiLlama API, Blockscout, vitest, React/Vite, decimal.js; optional runtime LLM: Anthropic API.

## Token Station (original project)

### Layout

- `src/engine/` verdict engine v2. A pure function: `computeVerdict(product, user)`. Rules run R1 eligibility, R2 minimum, R3 cost without benefit, R4 YES institution, R5 YES retail, R6 default. Flags run separately.
- `d1/migrations/0001_init.sql` Cloudflare D1 (SQLite) tables: products, twins, facts, metrics, verdicts, changes. Only the cron Worker writes.
- `data/seed.json` Phase 0 facts with source URLs and a confirmed/unconfirmed/conflicting status.

## Run

    npm install
    npm test

## Rules in one paragraph

Eligibility gate first (CANNOT BUY, not NO). Then a minimum barrier when the user gives a budget. Then NO if comparable net yield is below the twin's and no benefit is verified. Benefits: B1 24/7 redemption, B2 collateral acceptance, B3 registered fund with on-chain access (retail personas only). YES for an institution needing 24/7 collateral, YES for a retail persona buying a registered on-chain fund, otherwise NO CLEAR EDGE. LOW HOLDERS flags at 100 or fewer holders.

## Data

RWA.xyz data is not redisplayed (its terms bar it). Sources are issuer pages and filings, chain explorers, and DefiLlama.

## Run the integrated switch audit

The audit opens the committed Relate snapshot in read-only mode and checks the
origin's redemption terms, the destination's investor profile and minimum,
and custody across both funds. The browser runs the original True-Cost
Switcher decimal engine from revision '083f0a5' against the selected fee tiers
and user-supplied execution cost estimates. The graph endpoint only receives
the two instrument IDs and the investor category. The original Switcher form
and receipt render against each selected revision's evidence, including the
versioned tax rule and recorded calculation date. A user can enter a private
fee estimate if the revision lacks a confirmed annual rate. The active cost
scenario stays in browser memory while switching between revisions of the same
audit.

    python -m pip install -r graph/requirements.txt
    npm ci
    npm run build
    python graph/serve_audit.py

Open http://127.0.0.1:8765/#/switch. Choose BUIDL to USTB and US qualified
purchaser to see the confirmed shared-custodian path. Compare BUIDL to OUSG
to see unresolved custody. Leave an execution estimate blank to see the
incomplete cost receipt, or enter explicit estimates to see a fees-only
scenario. The estimates are illustrative inputs. Choose fee tiers that match
the share class and account. Other Token Station views use the Cloudflare D1 API.

Run the same graph check without the UI:

    python graph/switch_audit.py buidl ustb us_qualified_purchaser
    python -m unittest discover -s graph -p "test_*.py"


## Trace a custody dependency through underlying funds

Relate follows up to four fund-to-fund holding links and then a custody edge.
Each hop carries its own source, date and status. On the December 9 portfolio
snapshot, OUSG held 33.41% in BUIDL. A direct-only query misses the resulting
path from OUSG through BUIDL to BNY Mellon. USYC's link remains unconfirmed.
Results describe documented relationships, and portfolio weights are neither
loss estimates nor a measure of the amount a custody outage would block.

    python graph/dependencies.py "The Bank of New York Mellon"
    python graph/dependencies.py "The Bank of New York Mellon" --direct-only
    python graph/dependencies.py "The Bank of New York Mellon" --as-of 2026-10-05
    python graph/benchmark_dependencies.py --width 2500 --runs 20

The historical cutoff filters evidence in this store. Only the curated OUSG
fund positions have multiple dated snapshots. The portfolio data covers
selected fund-to-fund links, rather than every OUSG asset. The issuer product
page updates its portfolio table over time. The stored values and dates record
the snapshots reviewed for this dataset.

The import uses a transaction and builds a replacement store separately before
publishing it locally. A failed import leaves the previous snapshot available.
The benchmark uses a synthetic two-layer tree and checks every returned fund
against an independent expected set on every measured run.

## Versioned review queue

The local web server initializes a separate `data/audit-workspace.rl` on
first run. The committed graph remains the source for new workspaces. A
review stores the fund pair, investor category, and immutable evidence-backed
revisions. Amounts and personal cost inputs stay in the browser.

To reproduce the two real OUSG positions in a fresh workspace:

    python graph/review_cli.py --workspace data/audit-workspace.rl init --first-snapshot
    python graph/review_cli.py record buidl ousg us_qualified_purchaser
    python graph/review_cli.py record buidl ustb us_qualified_purchaser
    python graph/review_cli.py ingest-curated ousg 2026-12-09
    python graph/review_cli.py list
    python graph/serve_audit.py

Open the switch view and select the two-revision audit in the queue. The
before/after positions show 31.70% to 33.41% for OUSG's BUIDL holding. The
unrelated BUIDL to USTB audit retains one revision. Marking an update reviewed
records the viewed revision locally in the current browser. Repeating the intake
returns an idempotent replay.

For reviewed data from another publication, use
`python graph/review_cli.py ingest publication.json`. Its fields are
`fund`, `as_of` (ISO date), `source` (HTTPS), `coverage` (`partial`
or `complete_tracked`), and `positions` (tracked fund IDs to integer basis
points). Only declare complete tracked coverage when the reviewed source
proves all tracked positions. Partial publications preserve unmentioned
observations. A source URL records provenance. Operators verify the source
and data before acceptance.

### Review issuer corrections and subscribe to fee updates

Stage a UTF-8 CSV with columns `fund,as_of,underlying,weight_percent`.
Use one portfolio and cutoff per file. Percentages support up to two decimal
places. Staging preserves the submitted table and line numbers.

    python graph/review_cli.py stage-table positions.csv --source https://example.org/source

Open Publication review in the local switch view. Compare the current and
candidate positions, inspect the submitted rows, and record a reviewer and
rationale. Accepted corrections identify the active publication they supersede.
Intake verifies the table structure and values. The reviewer verifies that
the submitted table corresponds to the cited issuer document.

Choose a confirmed annual fee in the latest revision and use Watch fee.
Publish a reviewed fee observation through the CLI, then use Refresh watched
fees in the receipt. Only the public audit ID, fund and tier are sent when
subscribing. The local receipt recalculates against the updated tier.

    python graph/review_cli.py publish-fee FUND SCOPE RATE_PERCENT YYYY-MM-DD HTTPS_SOURCE
    python graph/eval_candidates.py

The evaluation uses synthetic candidate rows in a temporary copy of the graph.
It checks the exact affected audit IDs, preserved partial coverage, rejected
conflicts, idempotency, and row-level provenance.

### Browser review workspace

The hosted switch view runs the same Python audit rules through Pyodide and the
Relate 1.6.0 WebAssembly engine in a dedicated worker. The first visit imports
the shipped evidence snapshot. Each browser profile keeps its own review
history and fee subscriptions in OPFS. Clearing site data removes that history.
Use a current browser with OPFS support over HTTPS. No API key is required.

Open **Workspace backup and recovery** in the personal audit workspace to download
its Relate graph. Restore the JSON into a separate browser workspace and open
the resulting link to review the recovered audits. The backup covers the review
graph. Receipt inputs and other browser display preferences are stored separately.

For the shared operator queue and new issuer publications use the native
Python workspace described above. Regenerate the browser seed with
`python graph/export_browser.py` after updating the native snapshot.

Opening personal switch audits checks the published, reviewed portfolio feed.
“Check for new publications” fetches it again. Each accepted batch is applied
transactionally; only dependent audits with changed evidence receive revisions.
Updates awaiting review stay in the device’s queue until acknowledged. The
historical example uses manual checks so its October baseline stays inspectable.
The feed comes from the curated fund-links file bundled at deployment.

### OUSG issuer monitoring and owner review

The public repository runs the OUSG issuer review workflow every six hours.
It reads the Portfolio Overview on https://ondo.finance/ousg, records its
effective date and the two tracked weights (BUIDL and BENJI), and timestamps
the observation separately. An incomplete table fails the check. The issuer
monitor shows the latest successful observation and pending candidates.
Observation and decision history are stored on the issuer-feed branch.

To publish a decision, the repository owner opens OUSG issuer review in
GitHub Actions, chooses Run workflow on main, selects approve or reject,
and supplies the displayed fingerprint and a public rationale. The job
checks the issuer again before accepting the decision. On the next check
each browser consumes approved publications and recomputes affected audits.
A correction at the same cutoff identifies the publication it replaces.
The private issuer example uses the live monitor observation against an
October baseline and records decisions only in that browser's example store.

### Investigate USTB exposure evidence

In the issuer example, save a BUIDL exposure limit, compare destinations and select **Investigate USTB exposure**. Relate checks the local source summaries against the fund and evidence type. The Ondo portfolio concerns OUSG. The Superstate fee document covers income and fees, and Superstate's December 7 USTB holdings table provides no explicit BUIDL weight. The result is scoped to these checked sources, and the USTB weight remains unknown.

Run the native benchmark after installing the graph requirements:

    python graph/benchmark_evidence.py --rounds 20 --distractors 1000

It compares a simple BUIDL keyword match with the same Relate classification query used in the app. The eleven labeled cases combine the shipped corpus with synthetic controls, including wrong or unidentified holdings, invalid date and weight, and explicit zero. The same-metadata reference filter checks classification independently. Timings cover query execution and evidence assembly in native Python, and depend on the machine.

The benchmark then applies a synthetic same-cutoff correction to a workload stored in a temporary Relate file. It reports extra and missed revisions across all ordered fund pairs and profiles, compared with an exhaustive recomputation, and verifies idempotent replay.

### Primary auditor document monitoring

The issuer workflow checks the supported Franklin annual report and Ondo Form ADV adapters and records the SHA-256 fingerprint, checked time, document location and provider role. An unavailable or unrecognized document records a failed check and retains the last verified observation. These checks monitor the configured document URLs and do not approve holdings changes.

For a local check, install the PDF reader and run the provider monitor against a copy of the issuer feed:

    python -m pip install pypdf==6.7.0
    python scripts/provider_monitor.py path/to/copied-issuer-feed.json

Optional BENJI filing discovery uses EDGAR's registrant index and verifies the exact
fund series and submission type in each N-MFP3 or amendment. Set the GitHub Actions repository variable
SEC_CONTACT_EMAIL to an authorized contact address for the SEC request user agent.
The monitor reports missing configuration or access failures and retains previous
discoveries. Complete extracted schedules can be approved as dated audit evidence.
The reported category totals do not establish the look-through portfolio weights
used by the exposure calculation.

Run **Relate evidence impact** manually on `main` to replay the SEC's July 2024
BENJI original and amendment in a temporary Relate database. The test checks that
approval revises an affected audit, preserves history, and leaves an unrelated
audit alone. The scheduled monitor continues to check its recent filing window.

To test provider verifiers against real primary documents, run
`python scripts/eval_provider_documents.py` with pypdf installed. The evaluation
checks two supported auditor documents and four mismatched fund or document
cases. It reports unavailable sources separately from parser errors.

### Native and browser-engine parity

The application-quality job compares the canonical custody results from Python
native and Relate WASM with Pyodide on the same synthetic graph of 5,001 funds.
The Windows local run measured medians of 196 ms native and 237 ms WASM.
The Linux CI run measured 300 ms native and 407 ms WASM. Both produced the same
result checksum. Timing depends on the host and excludes the app startup;
WASM is run under Node.js for this reproducible engine comparison.

A separate desktop browser check of the deployed historical walkthrough measured
five fresh example workspaces with assets already loaded. Time from clicking
Prepare judge walkthrough until the pending publication appeared had a median
of 1.84 s and a range of 1.80–1.94 s, including browser automation overhead.
This is a desktop smoke measurement; cold asset loading and mobile are separate.

A separate narrow-viewport smoke check measured the document at 375 CSS pixels.
It completed the historical approval, opened the destination comparison and saved
a USTB investigation. The document width stayed at 375 pixels with the excerpt
form visible. This check validates narrow layout behavior on desktop browser
automation and does not measure performance on a physical phone.

For an operator-supplied N-MFP3 XML copy, run:

    python scripts/edgar_discovery.py primary_doc.xml 0002071691-26-025490

The command checks the BENJI series and filer in the XML, prints the cutoff and
file checksum, and labels the accession as supplied by the operator. Automatic
discovery is tracked separately.
