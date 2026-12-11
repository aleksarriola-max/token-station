"""Check metric comparisons against the checked-in source rows."""
from decimal import Decimal
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

import relate
import queries
from agent import answer
from answer_memory import recheck, remember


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

        response = answer("How did BUIDL AUM and APY change?", offline=True)
        self.assertEqual(response["plan"], {"tool": "market_change", "fund": "buidl"})
        self.assertFalse(response["llm"])
        if result["aum_usd"]["delta"] is not None:
            self.assertIn(f"{result['aum_usd']['delta']:+,.2f} USD", response["answer"])
            for observation in result["aum_usd"]["observations"]:
                self.assertIn(observation["asOf"], response["answer"])
                self.assertIn(observation["source"], response["answer"])

    def test_agent_abstains_when_neither_metric_can_be_compared(self):
        from unittest.mock import patch

        unavailable = {"delta": None, "observations": [], "unknown": "Fewer than two sourced observation dates."}
        with patch.object(queries, "q_change", return_value={"aum_usd": unavailable, "apy_defillama": unavailable}):
            response = answer("How did BENJI AUM change?", offline=True)
        self.assertTrue(response["abstained"])
        self.assertIn("Fewer than two sourced observation dates", response["answer"])

    def test_saved_market_answer_rechecks_without_overwriting_history(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "snapshot.rl"
            copyfile(queries.DB_PATH, source)
            graph = relate.Database(str(source))
            ledger = relate.Database(str(Path(directory) / "answers.rl"))
            try:
                question = "How did BUIDL AUM and APY change?"
                saved = remember(graph, ledger, question)
                self.assertEqual(remember(graph, ledger, question)["id"], saved["id"])
                self.assertEqual([item["status"] for item in recheck(graph, ledger)], ["fresh"])
                graph.execute("""
                    MATCH (:Fund {id:'buidl'})-[:HAS_METRIC]->(m:Metric {name:'aum_usd'})
                    SET m.value=m.value+1
                    """)
                result, = recheck(graph, ledger)
                self.assertEqual(result["status"], "stale")
                self.assertEqual(result["previous"]["evidence"], saved["evidence"])
                self.assertNotEqual(result["current"]["evidence"], saved["evidence"])
                self.assertTrue(ledger.execute("MATCH (:Answer)-[:USED]->(s:Source) RETURN s.date AS date").data)
            finally:
                ledger.close()
                graph.close()


if __name__ == "__main__":
    unittest.main()
