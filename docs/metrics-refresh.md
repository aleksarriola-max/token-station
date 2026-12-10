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
the old store and stop other writers before reseeding. `python graph/seed.py`
reopens and checks the staged graph before replacing the active store. It carries
forward the crew history and active reviewed bindings. Then run
`python graph/xray.py recheck`. The claim becomes stale only if its verified
payload changes. An unchanged result remains fresh. For new blast claims, the CLI lists previous and current input values whenever the fingerprint changes. Check AUM
and APY separately with `queries.q_change(g, "buidl")`, which returns both
source observations and the delta, or an explanation when evidence is missing
or conflicting.

Run `python graph/eval.py` before publishing a rebuilt store. The existing
December 9 snapshot remains the baseline for the offline evaluation.
