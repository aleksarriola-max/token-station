# Token Station × Relate: context, connected

**Token Station** shows what is inside six tokenized Treasury funds (BUIDL, BENJI, OUSG, USDY, USYC, USTB), what they cost, and whether you can get your money out. The **True-Cost Switcher** prices what it costs to move between two instruments. This repo unites both into one graph in **Relate ([relate-db 1.6.0 on PyPI](https://pypi.org/project/relate-db/))**, so questions about exposure, concentration and eligibility are answered by walking edges, each carrying a date and a source.

Educational tool. Not investment advice. Rule: no number without a source and a date; where the graph has no data, the agent says so.

- Live app (Token Station): https://token-station.aleksarriola.workers.dev
- Standalone Switcher app: https://true-cost-switcher.aleksarriola.workers.dev ([repo](https://github.com/aleksarriola-max/true-cost-switcher))
- Submission for the Relate by Neo4j Hackathon. License: MIT.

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

## What is different here: the graph audits itself

This is not a chatbot over a database. Two analyses only make sense on a graph, and they run without any model:

**Blast radius** (`python graph/xray.py blast "The Bank of New York Mellon"`): pick any node and the graph walks its dependents: which funds, how much AUM, how much of that rests on an *unconfirmed* edge, and which funds the graph cannot see (no edge on record is reported as "unknown", never as "not affected"). Works for custodians, auditors, administrators, chains, issuers, eligibility classes and, through holdings, obligors (`"Credit Agricole CIB SA"` gives BENJI's $150M repo exposure).

**Living ledger** (`record`, `claims`, `recheck`): every analysis can be stored back in the same Relate store as a `Claim` node with `ABOUT` edges to what it concerns and `USED` edges to the sources behind it, plus a fingerprint of its verified numbers. When the data changes (a new daily snapshot, a superseded fact), `recheck` recomputes every claim from the current graph and marks the ones that no longer hold STALE. Claims survive `seed.py` rebuilds, so the store accumulates what the system has asserted and can tell you which assertions to retire. `graph/test_xray.py` proves it on a temp copy: change one fund's AUM and only the claims that depend on it go stale.

    python graph/xray.py blast "The Bank of New York Mellon"
    python graph/xray.py record "The Bank of New York Mellon"
    python graph/xray.py recheck

## The Analyst Loop: an AI workflow that improves from what you tell it

The graph has holes (BENJI, OUSG and USDY have no custodian, auditor, administrator or transfer agent on record; several USYC and USTB edges are unconfirmed). The Analyst Loop closes them with an agent, and gets better each round because Relate remembers every decision.

    gaps in Relate --> Researcher (LLM + web search) --> Verifier (code) --> human review --> memory in Relate --+
          ^                                                                                                     |
          +----------------- lessons, trusted/rejected publishers, held sources, closed gaps <------------------+

1. **Auditor** (Cypher, no model) lists every fund x role with no confirmed edge. `python graph/crew/loop.py audit` finds 17 today.
2. **Researcher** (LLM with web search) takes one gap and returns `{value, url, quote}`: the organisation, the page, and a sentence copied verbatim from it. Its prompt includes what the loop has learned: past reviewer rejections for this role with reasons, accepted examples, publishers that passed or failed review. Those lessons are read out of Relate with Cypher (`Decision`, `Proposal`, `Publisher` nodes), not from a text file.
3. **Verifier** (plain code, never an LLM) fetches the URL itself and checks that the quote is on the page, names the organisation, names the role and sits next to the fund. A made-up or paraphrased quote dies here. The agent can never write a fact.
4. **Human review**: `loop.py review` shows the quote, the source tier and the publisher's learned trust. Accept promotes the proposal to a real `CUSTODIED_BY` (etc.) edge carrying the source and the quote. Reject needs a reason (`wrong_entity`, `wrong_role`, `outdated`, `weak_source`, `not_in_source`, `other`).
5. **Learning, in two places.** In the prompt: the next Researcher run sees the rejection reasons. In code: publisher trust moves with decisions, the review queue is sorted by it, and a publisher rejected twice and never accepted is *held* so it stops costing reviewer time. `loop.py report` shows per round how many proposals failed the page check, were held, reviewed and accepted.

Everything is appended to `data/memory/events.jsonl` and replayed into the graph by `seed.py`, so the repo stays the source of truth. `python graph/crew/test_loop.py` proves the mechanics offline with a scripted model and fixture pages (hallucinated and wrong-fund proposals rejected by the Verifier, rejection reason appears in the next prompt, learned hold rule, accepted proposal becomes a sourced edge, rebuild from the log gives the same graph).

    export GROQ_API_KEY=...        # free tier works; model openai/gpt-oss-120b with its built-in browser_search
    # or: export ANTHROPIC_API_KEY=...  (claude-sonnet-5-5 with the web_search tool); GROQ_API_KEYS=k1,k2 rotates keys on rate limits
    python graph/crew/loop.py run --limit 3
    python graph/crew/loop.py review
    python graph/seed.py && python graph/export.py

Honest limits: the test uses a scripted model, so it proves the loop's mechanics, not the quality of any real model's research. The sandbox this was built in had no LLM key or open web access, so real-model results are produced by whoever runs `loop.py run`; accepted facts then appear in the repo as events with their quotes. The learned prompt effect needs real runs to measure; the learned hold rule is deterministic and tested.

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

## Setup and run

    git clone https://github.com/aleksarriola-max/token-station && cd token-station
    pip install -r graph/requirements.txt          # relate-db >= 1.6.0
    python graph/agent.py "What is BENJI ultimately exposed to?" --offline
    python graph/eval.py                           # 10 golden questions, writes eval/golden-questions.md
    python graph/seed.py                           # optional: rebuild data/tokenstation.rl from the repo's own data

**LLM key (optional):** the Q&A agent and the Analyst Loop both take a key from the environment: `GROQ_API_KEY` (free tier, `openai/gpt-oss-120b`) for the loop, or `ANTHROPIC_API_KEY` (`claude-sonnet-5-5`) for either. The Q&A agent below uses Anthropic. Judges enter their own key with `export ANTHROPIC_API_KEY=...` (also `pip install anthropic`) before running `python graph/agent.py "<question>"`. Keys are never committed (`.env*` is git-ignored). Without a key everything runs offline with the deterministic router and writer, and the recorded answers in `eval/golden-questions.md` show the output.

Where persistent data lives: `data/tokenstation.rl` (graph), `data/snapshots/` (live metrics and holdings as fetched), `data/curated/` (extra sourced facts), `d1/migrations/` and `data/seed.json` (Token Station facts), `switcher/migrations/` (Switcher curated data).

## Evaluation

`eval/golden-questions.md`: 10 questions, expected values computed independently from the raw JSON, answers recorded. 10/10 pass. Failures found and fixed while building: a forecast question ("will the yield go up next month?") was routed to the yield tool until forecast triggers were added; a dollar amount printed unformatted in the custody caveat.

## Data honesty

- BENJI holdings are the **whole fund** as of 2026-11-30 (about $1.38B), not only the tokenized share class, and were extracted from the issuer's published file with an LLM-assisted fetch; they are unaudited. 113 rows, matched to the document's row count.
- Custody concentration (BNY Mellon about 66.6% of $7.17B across five funds) is a **lower bound**: no custodian is on record for OUSG and USDY, and USYC's custody is unconfirmed. BENJI has no AUM in the DefiLlama snapshot.
- AUM and APY: DefiLlama, fetched 2026-12-09. RWA.xyz data is not redisplayed.

## Reused code and AI disclosure

Both projects were started 2026-12-08 and 2026-12-09, inside the contest window, by the same author. `switcher/` vendors curated data from [true-cost-switcher](https://github.com/aleksarriola-max/true-cost-switcher), which stays a standalone app. Token Station's engine, Worker and UI predate the graph work and are not the contest entry; the graph (`graph/`, `data/tokenstation.rl`, `eval/`) is.

Significant AI use: the code in this repository was written with Claude (Anthropic) in Claude Code, directed and reviewed by the author. Third-party tools: relate-db, Cloudflare Workers and D1, DefiLlama API, Blockscout, vitest, React/Vite, decimal.js; optional runtime LLM: Anthropic API.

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
