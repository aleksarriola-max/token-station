"""Check the single-snapshot result against dated source rows."""
import json
from pathlib import Path
import unittest

import queries


class ChangeTest(unittest.TestCase):
    def test_change_is_unknown_with_one_observation_date(self):
        path = Path(__file__).resolve().parents[1] / "data/snapshots/2026-12-09-metrics.json"
        raw = json.loads(path.read_text())["rows"]
        graph = queries.open_db()
        try:
            result = queries.q_change(graph, "buidl")
        finally:
            graph.close()
        for metric, entry in result.items():
            expected = [{"asOf": row["fetched_at"][:10], "value": row["value"],
                         "source": row["source_url"]} for row in raw
                        if row["product_id"] == "buidl" and row["metric"] == metric]
            self.assertEqual(entry["observations"], expected)
            self.assertIsNone(entry["delta"])
            self.assertEqual(entry["unknown"], "Fewer than two sourced observation dates.")


if __name__ == "__main__":
    unittest.main()
