# Devpost submission text (paste into the form)

**Project name:** Token Station × Relate

**Tagline:** See what a fund switch leaves you exposed to, then find out which saved decisions change when new evidence arrives.

## Inspiration
On-chain data shows balances, not dependencies. Before moving money into a tokenized Treasury fund I wanted to know what it is ultimately exposed to and how much of the category sits with one custodian. I already had two projects, Token Station (what is inside each fund, what it costs, can you get out) and the True-Cost Switcher (what a switch really costs). Relate let me unite them into one graph.

## What it does
An analyst saves a proposed switch and a maximum exposure. Relate traces shared custody and portfolio dependencies, identifies the saved audits a new disclosure would affect, and revises them after approval. In the interactive example, BUIDL exposure through OUSG moves from 31.70% to 33.41%, crossing a 32% limit. Relate revises BUIDL → OUSG and preserves the existing BENJI → USTB revision. The downloadable audit can be replayed offline against its recorded limit history, publication and revisions.

The live monitor checks OUSG holdings, primary auditor disclosures for OUSG and BENJI, and BENJI's EDGAR filings. Pending OUSG observations support a private impact preview. The owner workflow publishes shared approvals after a fresh source check, and the browser synchronizes those approvals into its local audit graph.

One Relate store (`data/tokenstation.rl`) holds funds, assets, obligors, custodians, auditors, chains, eligibility, fee tiers, redemption windows, ETF twins and the Switcher's venue and tax data. Every amount has an `asOf` date and every curated fact points to a Source node. A four-stage agent (Retriever, Verifier, Critic, Writer) answers questions from the graph: BENJI's exposure by obligor with a concentration index, custody concentration across funds, pairwise comparison, eligibility traversal, yield and fees, data freshness. Numbers are recomputed in code, not by the model, and the Critic abstains on forecasts, advice and anything the graph does not hold.

The Analyst Crew uses Relate to pass work between runs. In the evidence demo,
the Auditor opens a task for BENJI's missing auditor relationship. A Researcher
proposes a reviewed SEC filing for a specific fiscal period. The verifier
rejects a wrong-role proposal and a reviewer approves the supported relationship.
A second audit closes the original finding. The demo compares the same graph
results before review, after rejection, and after approval for BENJI and OUSG.
The rejected proposal changes none of the watched results. Approved evidence
adds the auditor dependency while custody remains unknown and the saved BNY
Mellon custody claim stays fresh. Each replay can save a Relate database and
export a browser-readable decision view.

## How we built it
Python with relate-db 1.6.0 (embedded, Cypher with parameters, single `.rl` file). `graph/seed.py` rebuilds the graph from the repo's own data: D1 migrations replayed in SQLite, a dated DefiLlama snapshot, BlackRock's BUIDL launch release for custodian, administrator and auditor, Franklin Templeton's published BENJI holdings (2026-11-30), and the Switcher's curated migrations. Optional LLM (Anthropic, claude-sonnet-5-5) only routes and phrases; a post-check rejects any number not in the verified payload.

## Relate capabilities used
The embedded Python API and browser WASM run the same audit logic. Parameterized Cypher traversals resolve custody and portfolio paths, select affected audits and preserve versioned evidence. Transactions commit reviewed evidence and its revisions. Browser storage keeps personal audits on the device, and the native evidence replay can save a portable `.rl` file.

## Challenges
Portfolio observations have explicit dates and coverage. A partial disclosure can support a reported position while leaving omitted weights unknown. The cost receipt also leaves unsourced fees and user-specific costs unresolved. BENJI's regulatory schedule covers the whole fund, and its category totals cannot establish a look-through exposure weight.

## Accomplishments
25/25 offline golden questions, with expected values computed independently from the raw files, and failures found and fixed along the way.

The synthetic correction benchmark evaluated 50 of 150 saved audits with zero missed or extra revisions versus exhaustive recomputation. Native and WASM custody traversals returned identical canonical results for up to 10,001 synthetic funds. A separate live-source replay verified the SEC's original and amended BENJI filings in an isolated Relate database.

## What's next
Expand dated disclosure coverage to additional funds. The current historical replay already bundles the pinned Relate database, dated observations, verifier and execution instructions.

## Built with
Relate (relate-db), Python, Cloudflare Workers and D1, DefiLlama API, Blockscout, TypeScript, React, Vite, vitest, decimal.js, Anthropic API (optional, runtime).

## AI tools used (disclosure)
Development used Anthropic Claude Code and OpenAI Codex under my direction. Codex helped implement and test the crew and evidence replay and prepare the submission documentation. Optional runtime LLM: Anthropic claude-sonnet-5-5 with the judge's own key (`ANTHROPIC_API_KEY`); offline mode needs no key.

## Reused work (disclosure)
Token Station and True-Cost Switcher are my own earlier repositories, both started 2026-12-08/09 inside the contest period. The graph, agent, eval and README are the contest work. The Switcher remains a standalone app.

## Links
Interactive working demo, no account or key: https://token-station.aleksarriola.workers.dev/?example=issuer#/switch

Independent replay and downloadable ZIP: https://github.com/aleksarriola-max/token-station/actions/runs/48809320479#artifacts

Latest CI and reproducibility checks: https://github.com/aleksarriola-max/token-station/actions/workflows/evidence-impact.yml

Evidence walkthrough: https://github.com/aleksarriola-max/token-station/blob/main/JUDGE.md

Submission code and setup: https://github.com/aleksarriola-max/token-station/blob/main/README.md
