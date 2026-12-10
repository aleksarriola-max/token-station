"""Check concentration against the raw AUM snapshot."""
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.sweeper import sweep
from graph.crew.test_common import DATA


class SweeperTest(unittest.TestCase):
    def test_bny_observed_and_confirmed_shares(self):
        raw = [row for path in sorted((DATA / "snapshots").glob("*-metrics.json"))
               for row in json.loads(path.read_text())["rows"]]
        aum = {r["product_id"]: r["value"] for r in raw if r["metric"] == "aum_usd"}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.rl"
            copyfile(DATA / "tokenstation.rl", path)
            g = relate.Database(str(path))
            bny = next(r for r in sweep(g)["ranked_by_aum"]
                       if r["node"] == "The Bank of New York Mellon")
            total = sum(aum.values())
            self.assertEqual(bny["share_of_total_aum_pct"],
                             round(100 * sum(aum[f] for f in ("buidl", "usyc", "ustb")) / total, 1))
            self.assertEqual(bny["confirmed_lower_bound_pct"],
                             round(100 * (aum["buidl"] + aum["ustb"]) / total, 1))
            self.assertEqual(bny["of_which_unconfirmed_usd"], aum["usyc"])
