"""Check metric comparisons against the checked-in source rows."""
from decimal import Decimal
import json
from pathlib import Path
import unittest

import queries


class ChangeTest(unittest.TestCase):
    def test_change_uses_latest_two_dated_raw_observations(self):
        directory = Path(__file__).resolve().parents[1] / "data/snapshots"
        raw = [row for path in sorted(directory.glob("*-metrics.json"), reverse=True)
               for row in json.loads(path.read_text())["rows"]]
        graph = queries.open_db()
        try:
            result = queries.q_change(graph, "buidl")
        finally:
            graph.close()
        for metric, entry in result.items():
            expected = [{"asOf": row["fetched_at"][:10], "value": row["value"],
                         "source": row["source_url"]} for row in raw
                        if row["product_id"] == "buidl" and row["metric"] == metric][:2]
            self.assertEqual(entry["observations"], expected)
            if len(expected) == 2:
                delta = Decimal(str(expected[0]["value"])) - Decimal(str(expected[1]["value"]))
                self.assertEqual(entry["delta"], float(delta))
                self.assertIsNone(entry["unknown"])
            else:
                self.assertIsNone(entry["delta"])
                self.assertEqual(entry["unknown"], "Fewer than two sourced observation dates.")


if __name__ == "__main__":
    unittest.main()
