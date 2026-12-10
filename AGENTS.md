# AGENTS.md (read this first, Codex or any coding agent)

Project: Token Station × Relate, a hackathon entry (Relate by Neo4j Hackathon, deadline Fri 2026-12-11 9:00pm ET). Read `docs/WORKFLOW.md` for the plan and pick the first unchecked task.

## Non-negotiable rules
1. **No invented data.** Every fact needs a source URL and a date. If it can't be sourced it stays missing and the system says "unknown". Never fill a gap with a guess.
2. **The LLM never does arithmetic and never writes to the graph unchecked.** Numbers are recomputed in plain code (`graph/verify.py`); agent output enters the graph only as `Proposal`/`Finding` nodes through guarded code.
3. **Missing edge means unknown, not "unaffected".** Keep that wording everywhere.
4. **Never commit secrets.** Keys come from env vars (`ANTHROPIC_API_KEY`). `.env*` is git-ignored.
5. **Don't reproduce copyrighted text** from sources; record facts and URLs.
6. Keep the demo-critical path working at every commit: `python graph/eval.py` must stay all-pass.
7. Only work done inside the contest window is judged. Keep the reused-code disclosure in the README accurate.

## Commands
    pip install -r graph/requirements.txt     # relate-db >= 1.6.0 (Python API)
    python graph/seed.py                       # rebuild data/tokenstation.rl (keeps Claim nodes)
    python graph/eval.py                       # golden questions, must pass
    python graph/test_xray.py                  # ledger staleness test
    python graph/crew/test_loop.py             # Analyst Loop mechanics, offline
    python graph/crew/loop.py audit            # open gaps; `run` needs GROQ_API_KEY or ANTHROPIC_API_KEY
    python graph/agent.py "question" --offline
    python graph/xray.py blast "The Bank of New York Mellon"
    npm install && npm test                    # Token Station engine tests (TypeScript)

## Layout
`graph/` seed, queries, verify, agent, cypher_tool, xray · `data/tokenstation.rl` the Relate store · `data/snapshots/` fetched data as-is · `data/curated/` hand-sourced facts · `switcher/` vendored Switcher data · `eval/` recorded eval · `docs/` plan, Devpost text, video script · `d1/`, `src/`, `worker/` the original Token Station app.

## Conventions
Python 3.11+, type hints, small functions, no new dependencies without a reason in the PR. Cypher with parameters, never string-built values. Every new analysis gets a test or a golden question with the expected value computed from raw files, not from the code under test.
