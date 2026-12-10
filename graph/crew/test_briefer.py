"""Check offline report lineage and its scenario numbers."""
from datetime import date
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.auditor import audit
from graph.crew.briefer import brief, check_rewrite
from graph.crew.scenario import scenario
from graph.crew.test_common import DATA


class BrieferTest(unittest.TestCase):
    def test_report_contains_sourced_exposure_and_record_ids(self):
        raw = json.loads((DATA / "snapshots/benji-holdings-2026-11-30.json").read_text())
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "test.rl"
            copyfile(DATA / "tokenstation.rl", path)
            g = relate.Database(str(path))
            day = date.fromisoformat(raw["as_of"])
            findings = audit(g, day)
            node = "Credit Agricole CIB SA"
            result = scenario(g, {"node": node, "kind": "downgrade", "severity": "high"})
            report = brief(g, root, day).read_text()
            expected = sum(r["market_value"] for r in raw["rows"] if r["issuer"] == node)
            self.assertIn(f"${expected / 1e6:.0f}M", report)
            self.assertIn(result["id"], report)
            self.assertIn(findings[0]["id"], report)
            self.assertFalse(check_rewrite("Exposure: $150M", "Exposure: $150M with 9% return"))
