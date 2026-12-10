"""Replay the reviewed SEC evidence and exercise promotion boundaries."""
from datetime import date
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.auditor import audit
from graph.crew.researcher import promote, read_evidence, research, task_for, verify_candidate
from graph.crew.test_common import DATA


class ResearchTest(unittest.TestCase):
    def test_reviewed_role_closes_only_the_targeted_gap(self):
        evidence = read_evidence(DATA / "research")
        source = next(row for row in evidence if row["fund"] == "benji")
        with self.assertRaisesRegex(ValueError, "exact fund and provider role"):
            verify_candidate(source, "benji", "custodian", evidence)
        with self.assertRaisesRegex(ValueError, "differs from reviewed evidence"):
            verify_candidate({**source, "value": "different provider"}, "benji", "auditor", evidence)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.rl"
            copyfile(DATA / "tokenstation.rl", path)
            g = relate.Database(str(path))
            try:
                day = date.fromisoformat(source["published"])
                audit(g, day)
                task = task_for(g, "benji", "auditor")
                self.assertIsNone(research(g, "ousg", "custodian", evidence))
                proposal = research(g, "benji", "auditor", evidence)
                self.assertEqual(research(g, "benji", "auditor", evidence), proposal)
                with self.assertRaisesRegex(ValueError, "reviewer must approve"):
                    promote(g, proposal, evidence, approved=False)
                self.assertTrue(promote(g, proposal, evidence, approved=True))
                self.assertFalse(promote(g, proposal, evidence, approved=True))
                audit(g, day)
                actual = g.execute(
                    "MATCH (f:Finding {id:$id}), (:Fund {id:'benji'})-[r:AUDITED_BY]->(a:Auditor) "
                    "RETURN f.status AS status, r.asOf AS asOf, r.source AS source, a.name AS name",
                    {"id": task["id"]},
                ).data
                self.assertEqual(actual, [{"status": "resolved", "asOf": source["as_of"],
                                           "source": source["url"], "name": source["value"]}])
                self.assertEqual(task_for(g, "ousg", "custodian")["role"], "custodian")
            finally:
                g.close()
