"""Verify that on-record evidence only changes the supported relationship."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import json
import re
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.evidence_view import evidence_view
from graph.crew.research_demo import demo
from graph.crew.researcher import read_evidence
from graph.crew.test_common import DATA


class ImpactTest(unittest.TestCase):
    def test_two_real_funds_have_a_bounded_review_impact(self):
        evidence = read_evidence(DATA / "research")
        for candidate in evidence:
            fund = candidate["fund"]
            with self.subTest(fund=fund), TemporaryDirectory() as temp:
                root = Path(temp)
                path = root / "audit.rl"
                copyfile(DATA / "tokenstation.rl", path)
                graph = relate.Database(str(path))
                try:
                    day = date.fromisoformat(candidate["published"])
                    with redirect_stdout(StringIO()):
                        demo(graph, evidence, root, day, fund=fund)
                    original = evidence_view(graph, fund, root).read_bytes()
                finally:
                    graph.close()
                reopened = relate.Database(str(path))
                try:
                    self.assertEqual(evidence_view(reopened, fund, root / "reopened").read_bytes(), original)
                    html = original.decode()
                    self.assertEqual(re.findall(r'data-edge="([A-Z_]+)"', html),
                                     ["PRODUCED_BY", "FOR_TASK", "RESOLVES", "ABOUT",
                                      "FROM", "HAS_FACT", "AUDITED_BY"])
                    self.assertEqual(html.count("Graph relationships behind approval"), 1)
                    self.assertIn(f'Published {candidate["published"]}', html)
                    reopened.execute(
                        "MATCH (:Fund {id:$fund})-[fact:HAS_FACT]->"
                        "(:Source {url:$url,date:$as_of}) "
                        "WHERE fact.field=$role AND fact.asOf=$as_of DELETE fact",
                        candidate,
                    )
                    fallback = evidence_view(reopened, fund, root / "missing-fact").read_text()
                    self.assertNotIn('data-edge=', fallback)
                    self.assertIn("Exact approval path unavailable.", fallback)
                finally:
                    reopened.close()
                comparison = json.loads((root / "impact.json").read_text())
                self.assertEqual(comparison["before"], comparison["after_rejection"])
                after = comparison["after_approval"]
                self.assertEqual(comparison["after_retry"], after)
                self.assertEqual(comparison["before"]["auditor_effects"], 0)
                self.assertEqual(after["auditor_effects"], 1)
                self.assertEqual(after["auditor"], [candidate["value"]])
                self.assertEqual(after["auditor_dates"], [candidate["as_of"]])
                self.assertEqual(after["auditor_sources"], [candidate["url"]])
                self.assertEqual(after["auditor_finding"], "resolved")
                self.assertEqual(after["custodian"], ["Unknown"])
                self.assertEqual(after["custody_finding"], "open")
                self.assertEqual(after["bny_custody_claim"], "FRESH")
