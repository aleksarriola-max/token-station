# Capture a real metrics refresh

Check the feed from the repository root:

```sh
curl -fsS --max-time 15 https://token-station.aleksarriola.workers.dev/api/metrics > /tmp/token-station-metrics.json
python graph/capture_metrics.py < /tmp/token-station-metrics.json
```

If it reports a newer observation date, rerun with `--write` to save the raw rows
under `data/snapshots/`. A repeated observation day is skipped. A mixed-date
response is rejected so a partial refresh cannot stand in for a full day.

After capture, on an isolated checkout, record the BNY Mellon blast claim against
the old store, rebuild with `python graph/seed.py`, then run
`python graph/xray.py recheck`. The claim becomes stale only if its verified
payload changes. An unchanged result remains fresh. For new blast claims, the CLI lists previous and current input values whenever the fingerprint changes. Check AUM
and APY separately with `queries.q_change(g, "buidl")`, which returns both
source observations and the delta, or an explanation when evidence is missing
or conflicting.

To ask the offline agent for the comparison, run:

```sh
python graph/agent.py "How did BUIDL AUM and APY change?" --offline
```

The reply identifies the two dates and their sources. It reports AUM deltas in
USD and APY deltas in percentage points.

To retain a question and its verified evidence across graph rebuilds, choose a
private ledger path outside the checkout and run:

```sh
python graph/answer_memory.py /tmp/token-station-answers.rl "How did BUIDL AUM and APY change?"
python graph/answer_memory.py /tmp/token-station-answers.rl
```

The second command reruns the saved offline tool and returns the original and
current evidence with a freshness status. Questions are saved only when the
ledger command is used. The ledger is a separate local Relate file.

Run `python graph/eval.py` before publishing a rebuilt store. The December 9
and December 10 snapshots verify real temporal comparisons. The offline
evaluation reads the latest sourced value available for each metric.
