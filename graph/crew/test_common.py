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
            runs = []
            for _ in range(2):
                run = start_run(g, "test", raw)
                runs.append(run)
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
            self.assertEqual(g.execute("MATCH (f:Finding {id:$id}) RETURN count(f) AS n",
                                       {"id": finding}).data, [{"n": 1}])
            self.assertEqual(g.execute(
                "MATCH (:Finding {id:$id})-[:PRODUCED_BY]->(r:Run {outcome:'success'}) "
                "WHERE r.id IN $runs RETURN count(r) AS n", {"id": finding, "runs": runs}
            ).data, [{"n": 2}])
            self.assertEqual(g.execute(
                "MATCH (:Finding {id:$id})-[u:USED]->(s:Source) "
                "RETURN s.url AS url, s.date AS date, u.asOf AS asOf", {"id": finding}
            ).data, [{"url": source, "date": raw["as_of"], "asOf": raw["as_of"]}])
            g.close()
