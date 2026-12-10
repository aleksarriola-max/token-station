"""Exercise Finding identity and provenance on a temporary copy."""
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.common import finish_run, start_run, upsert_finding

DATA = Path(__file__).resolve().parents[2] / "data"


class FindingTest(unittest.TestCase):
    def test_repeated_detection_keeps_identity_and_run_history(self):
        raw = json.loads((DATA / "snapshots/benji-holdings-2026-11-30.json").read_text())
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.rl"
            copyfile(DATA / "tokenstation.rl", path)
            g = relate.Database(str(path))
            source = raw["source_url"]
            dates = []
            for _ in range(2):
                run = start_run(g, "test", raw)
                finding = upsert_finding(
                    g, run, "single_source", ("Fund", "benji"), "Holdings extraction is unaudited.",
                    "low", [(source, raw["as_of"])], payload={"count": len(raw["rows"])},
                )
                finish_run(g, run)
                dates.append(g.execute(
                    "MATCH (f:Finding {id:$id}) RETURN f.firstSeen AS first, f.lastSeen AS last",
                    {"id": finding},
                ).data)
            self.assertEqual(dates[0][0]["first"], dates[1][0]["first"])
            self.assertLess(dates[0][0]["last"], dates[1][0]["last"])
            self.assertEqual(g.execute("MATCH (f:Finding) RETURN count(f) AS n").data, [{"n": 1}])
            self.assertEqual(g.execute(
                "MATCH (:Finding)-[:PRODUCED_BY]->(r:Run {outcome:'success'}) RETURN count(r) AS n"
            ).data, [{"n": 2}])
            self.assertEqual(g.execute(
                "MATCH (:Finding)-[:USED]->(s:Source) RETURN s.url AS url"
            ).data, [{"url": source}])
