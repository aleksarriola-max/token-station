# Token Station × Relate: context, connected

**Token Station audits the dependencies behind six tokenized Treasury products.**
It traces who holds or services the assets, what a provider disruption could
touch, and where the evidence runs out. The crew records findings, investigation
tasks and reviewed proposals in one Relate graph alongside market data from
Token Station and fee and tax data from True-Cost Switcher.

## See what the evidence changes

[Build the two-minute offline judge demo](docs/judge-demo.md) to present the BENJI
audit, Relate benchmark, Auditor recovery and switch crossover in one browser
window. The [two-case evidence walkthrough](JUDGE.md) covers BENJI and OUSG in more
detail. The [BENJI release guide](docs/evidence-demo.md#build-the-benji-release) builds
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
git clone --branch relate-cypher --single-branch https://github.com/aleksarriola-max/token-station.git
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
are separate from the graph demo.

## Why a graph

On-chain transparency shows balances, not dependencies. The question "what is this fund ultimately exposed to, and how much of the category sits with one custodian?" is a multi-hop traversal across funds, assets, obligors, custodians, auditors and chains. In a table you join six ways; in Relate it is a path.

Relationships in `data/tokenstation.rl` (160 nodes, 200+ edges, 55 Source nodes):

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

## Analyst crew and evidence handoff

Run `python graph/crew/run.py all --offline` to validate source snapshots, audit
the graph, sweep dependencies, run three scenarios and write a dated brief. Every
stage records a Run in the same Relate store.

The [evidence demo](docs/evidence-demo.md) shows the Auditor finding a missing
BENJI auditor relationship, the Researcher proposing evidence from a reviewed
SEC filing, and the verifier rejecting that evidence for a different role.
Explicit approval records the fiscal-period relationship on an isolated demo
copy. The next audit resolves the original missing-edge Finding.

The [Auditor recovery demo](docs/crew-recovery.md) stops a worker after a
Finding commits and resumes in a fresh process. Relate preserves both attempts,
one current Finding and one open research follow-up.

The [switch crossover demo](docs/switch-crossover.md) holds the USTB snapshot
fixed and recomputes two cash-withdrawal legs from dated Switcher inputs.
It shows an exact modeled crossover and leaves the full fund-switch cost unknown.

## How Relate is used

- **Mode:** embedded, via the Python API (`relate.Database("data/tokenstation.rl")`), Cypher with parameters. The persistent store is the single file **`data/tokenstation.rl`**, committed to this repo.
- **Why:** multi-hop exposure, concentration by shared provider, pairwise overlap and eligibility traversal are path queries. Relate keeps them in one file with no server, so a judge runs them with `pip install`.
- **Capabilities used:** MERGE/CREATE writes with parameters, MATCH with multi-hop paths, OPTIONAL MATCH, aggregation (`sum`, `max`, `min`, `count`), `DISTINCT`, and `.rl` file persistence across processes.

## The agent (four stages)

    question -> Retriever -> Verifier -> Critic -> Writer -> answer + path + sources

1. **Retriever** picks a graph query and parameters (LLM routing if a key is set, keyword router otherwise) and runs it on Relate (`graph/queries.py`).
2. **Verifier** recomputes shares, totals, Herfindahl index and custody concentration in plain Python (`graph/verify.py`). The LLM never does arithmetic.
3. **Critic** is a rule-based gate: abstains on forecasts, advice and data the graph lacks; forces gaps (unconfirmed, conflicting, missing coverage) into the answer.
4. **Writer** writes in first person from verified facts only. With an LLM key it is checked afterwards: any number not in the verified payload makes the system fall back to the deterministic writer.

**Free-form Cypher.** When the fixed queries don't cover a question, the Retriever can have the model write Cypher from the graph's live schema (`graph/cypher_tool.py`). A code guard, not a prompt, enforces one statement, read clauses only (no CREATE/MERGE/SET/DELETE/CALL) and a 50-row cap, with one repair retry. You can also run your own query through the same guard and the Verifier/Critic/Writer path:

    python graph/agent.py --cypher "MATCH (f:Fund)-[c:CUSTODIED_BY]->(x:Custodian) RETURN f.id AS fund, x.name AS custodian, c.status AS status, c.source AS source, c.asOf AS asOf" --offline

The guard and the `--cypher` path are tested here; the model-written path needs a judge's key and was not run in my build environment. Relate's own CLI/MCP server was not used (its install script was blocked where I built this).

Queries built: trace and two-hop exposure (BENJI only, the only fund with sourced positions), custody concentration, concentration index, yield/fees, pairwise comparison, eligibility traversal, freshness and gaps. **Not built, on purpose:** temporal change (the live API holds a single dated snapshot, so there is nothing real to compare) and holdings for the other five funds (no sourced positions found).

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

**LLM key (optional, for routing and prose):** the agent uses the Anthropic API, model `claude-sonnet-5-5`. Judges enter their own key with `export ANTHROPIC_API_KEY=...` (also `pip install anthropic`) before running `python graph/agent.py "<question>"`. Keys are never committed (`.env*` is git-ignored). Without a key everything runs offline with the deterministic router and writer, and the recorded answers in `eval/golden-questions.md` show the output.

Where persistent data lives: `data/tokenstation.rl` (graph), `data/snapshots/` (live metrics and holdings as fetched), `data/curated/` (extra sourced facts), `d1/migrations/` and `data/seed.json` (Token Station facts), `switcher/migrations/` (Switcher curated data).

## Evaluation

The [Relate benchmark](docs/relate-benchmark.md) compares flat retrieval,
read-only Cypher and the offline crew on the same 23 questions. All three
matched the raw-file answers, including 13 expected unknowns. Reopening the
crew store exposed the Findings, Tasks, Claims and Runs behind the decisions.

The [recorded evaluation](eval/golden-questions.md) covers 25 offline cases across
Q&A and the crew. Expected financial values come from the raw source snapshots.
The separate Researcher test covers reviewer approval, role mismatch, changed
evidence and abstention. The demo uses reviewed evidence from `data/research/`.
The BENJI demo also supports a tested no-key fetch and verification of the issuer's annual report. The optional Anthropic web discovery and evidence-selection paths have not been verified. See the [live verification commands](docs/evidence-demo.md#live-issuer-verification).

## Data honesty

- BENJI holdings are the **whole fund** as of 2026-11-30 (about $1.38B), not only the tokenized share class, and were extracted from the issuer's published file with an LLM-assisted fetch; they are unaudited. 113 rows, matched to the document's row count.
- BNY Mellon's **observed custody share is about 66.6%** of the $7.17B in dated AUM across five funds, including tentative USYC custody. The Sweeper reports the confirmed-only lower bound separately. Custody remains unknown for OUSG and USDY. BENJI has no AUM in the DefiLlama snapshot.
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
