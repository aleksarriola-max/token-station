# Devpost submission text (paste into the form)

**Project name:** Token Station × Relate: context, connected

**Tagline:** A sourced graph of six tokenized Treasury funds that answers exposure and concentration questions by walking edges, and says "I don't know" when the data isn't there.

## Inspiration
On-chain data shows balances, not dependencies. Before moving money into a tokenized Treasury fund I wanted to know what it is ultimately exposed to and how much of the category sits with one custodian. I already had two projects, Token Station (what is inside each fund, what it costs, can you get out) and the True-Cost Switcher (what a switch really costs). Relate let me unite them into one graph.

## What it does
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
Embedded Python API; MERGE/CREATE with parameters; multi-hop MATCH; OPTIONAL MATCH; aggregation (sum, max, min, count); DISTINCT; `.rl` single-file persistence across processes.

## Challenges
Honest gaps: only BENJI publishes positions I could source; custodians are known for four of six funds; the live API holds a single dated snapshot, so I did not build a temporal query. The graph and agent report these gaps instead of filling them. BENJI holdings were extracted with an LLM-assisted fetch and are unaudited, and cover the whole fund, not just the tokenized class.

## Accomplishments
25/25 offline golden questions, with expected values computed independently from the raw files, and failures found and fixed along the way.

## What's next
Source positions for the other five funds, a temporal query once there are two real snapshots, and a read-only MCP server so any agent can query the graph.

## Built with
Relate (relate-db), Python, Cloudflare Workers and D1, DefiLlama API, Blockscout, TypeScript, React, Vite, vitest, decimal.js, Anthropic API (optional, runtime).

## AI tools used (disclosure)
Development used Anthropic Claude Code and OpenAI Codex under my direction. Codex helped implement and test the crew and evidence replay and prepare the submission documentation. Optional runtime LLM: Anthropic claude-sonnet-5-5 with the judge's own key (`ANTHROPIC_API_KEY`); offline mode needs no key.

## Reused work (disclosure)
Token Station and True-Cost Switcher are my own earlier repositories, both started 2026-12-08/09 inside the contest period. The graph, agent, eval and README are the contest work. The Switcher remains a standalone app.

## Links
No-install judge walkthrough: https://github.com/aleksarriola-max/token-station/blob/relate-cypher/JUDGE.md

Submission code and setup: https://github.com/aleksarriola-max/token-station/tree/relate-cypher

Repo: https://github.com/aleksarriola-max/token-station · Live app: https://token-station.aleksarriola.workers.dev · Switcher: https://true-cost-switcher.aleksarriola.workers.dev
