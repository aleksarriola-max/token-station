"""Verify observed shock exposure and reject unknown nodes."""
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.scenario import scenario
from graph.crew.test_common import DATA


class ScenarioTest(unittest.TestCase):
    def test_obligor_and_unknown(self):
        raw = json.loads((DATA / "snapshots/benji-holdings-2026-11-30.json").read_text())
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.rl"
            copyfile(DATA / "tokenstation.rl", path)
            g = relate.Database(str(path))
            spec = {"node": "Credit Agricole CIB SA", "kind": "downgrade", "severity": "high"}
            claims = "MATCH (c:Claim {kind:'scenario'}) RETURN c.id AS id"
            existing = {row["id"] for row in g.execute(claims).data}
            result = scenario(g, spec)
            expected = sum(r["market_value"] for r in raw["rows"] if r["issuer"] == spec["node"])
            self.assertEqual(result["total_exposure_usd"], expected)
            self.assertEqual(result["dependents"][0]["liquidity"]["wam_days"]["value"], raw["wam_days"])
            with self.assertRaisesRegex(ValueError, "unknown or ambiguous"):
                scenario(g, {**spec, "node": "UNKNOWN-FIXTURE"})
            self.assertCountEqual(
                [row["id"] for row in g.execute(claims).data], existing | {result["id"]},
            )
            self.assertEqual(g.execute(
                "MATCH (:Claim {id:$id})-[:PRODUCED_BY]->(r:Run {agent:'Scenario'}) "
                "RETURN r.outcome AS outcome", {"id": result["id"]},
            ).data, [{"outcome": "success"}])
            g.close()
