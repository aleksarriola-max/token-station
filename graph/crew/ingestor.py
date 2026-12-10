"""Validate the checked-in snapshots against the graph before the crew runs."""
from collections import Counter, defaultdict
from datetime import date
import json
import math
from pathlib import Path

from .common import finish_run, start_run


def ingest(g, snapshot_dir: Path) -> dict[str, int]:
    raw = {path.name: json.loads(path.read_text()) for path in sorted(snapshot_dir.glob("*.json"))}
    run = start_run(g, "Ingestor", raw)
    try:
        expected = Counter()
        holdings = defaultdict(list)
        holding_count = 0
        for name, document in raw.items():
            if name.endswith("-metrics.json"):
                for row in document["rows"]:
                    day = date.fromisoformat(row["fetched_at"][:10]).isoformat()
                    value = row["value"]
                    if (not math.isfinite(value) or (row["metric"] != "apy_defillama" and value < 0)
                            or not row["source_url"].startswith(("https://", "http://"))):
                        raise ValueError(f"invalid metric in {name}")
                    expected[row["product_id"], row["metric"], day, value, row["source_url"]] += 1
            elif "-holdings-" in name:
                day = date.fromisoformat(document["as_of"]).isoformat()
                url = document["source_url"]
                if not url.startswith(("https://", "http://")):
                    raise ValueError(f"invalid holdings source in {name}")
                for row in document["rows"]:
                    value = row["market_value"]
                    if not math.isfinite(value) or value < 0:
                        raise ValueError(f"invalid holdings value in {name}")
                    holdings[document["fund"], f'{document["fund"]}:{row["issuer"]}:{row["category"]}',
                             day, url].append(value)
                    holding_count += 1
        metrics = Counter(tuple(row[k] for k in ("fund", "name", "day", "value", "url"))
                          for row in g.execute(
            "MATCH (f:Fund)-[:HAS_METRIC]->(m:Metric) "
            "RETURN f.id AS fund, m.name AS name, m.asOf AS day, m.value AS value, m.source AS url"
        ).data)
        positions = Counter(tuple(row[k] for k in ("fund", "asset", "day", "url", "value", "count"))
                            for row in g.execute(
            "MATCH (f:Fund)-[h:HOLDS]->(a:Asset) "
            "RETURN f.id AS fund, a.id AS asset, h.asOf AS day, h.source AS url, "
            "h.marketValueUsd AS value, a.positions AS count"
        ).data)
        expected_positions = Counter((*key, sum(values), len(values)) for key, values in holdings.items())
        if not expected or not holdings or expected != metrics or expected_positions != positions:
            raise ValueError("checked-in snapshots differ from the graph; rebuild with graph/seed.py")
        finish_run(g, run)
        return {"metrics": expected.total(), "holdings": holding_count}
    except Exception:
        finish_run(g, run, "failed")
        raise
