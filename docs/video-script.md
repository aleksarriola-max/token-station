# 2-minute demo script (you record; screen + voice, no login)

Keep it under 2:00. Terminal in the repo, README open in a second tab. Have `ANTHROPIC_API_KEY` set to show the keyed path, and run one question with `--offline` too.

**0:00–0:15 Hook.** "On-chain data shows balances, not dependencies. I wanted to know what a tokenized Treasury fund is really exposed to, and who holds the keys. So I put six funds and a cost engine into one Relate graph." Show the architecture diagram.

**0:15–0:40 The graph.** Show README relationship list; run `python graph/seed.py` (prints nodes, relationships, sources). Say: every amount has a date, every fact points to a source.

**0:40–1:10 Exposure.** `python graph/agent.py "What is BENJI ultimately exposed to?"` Point at the path, the 36% Treasury share, three banks at 10.8% each (repo counterparties), the concentration index, the caveat line.

**1:10–1:35 Concentration and honesty.** Ask "How concentrated is custody across these funds?" Point at 66.6% BNY Mellon and the "lower bound" caveat. Then "Will BUIDL's yield go up next month?" and show the abstain.

**1:35–1:55 Proof.** Open `eval/golden-questions.md`: 10/10, expected values computed from raw files. Show the keyed run once.

**1:55–2:00 Close.** "Context, connected. Repo is public, MIT, `relate` topic."
