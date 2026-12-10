"""Verify the recovery demo against the raw provider inputs and the reopened store."""
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.recovery import ROOT, demo
from graph.seed import replay_token_station


class RecoveryTest(unittest.TestCase):
    def test_stopped_worker_leaves_one_finding_and_two_attempts_after_resume(self):
        with closing(replay_token_station()) as raw:
            sql_auditors = raw.execute(
                "SELECT value FROM facts WHERE product_id='benji' AND field='auditor' AND superseded_at IS NULL"
            ).fetchall()
        curated = json.loads((ROOT / "data/curated/service-providers.json").read_text())["rows"]
        self.assertFalse(sql_auditors or [r for r in curated if (r["fund"], r["role"]) == ("benji", "auditor")])
        with TemporaryDirectory() as directory:
            root = Path(directory)
            receipt = demo(root)
            before, after = receipt["after_stop"], receipt["after_resume"]
            self.assertEqual(receipt["stopped_worker_exit_code"], 75)
            self.assertTrue(receipt["repeat_resume_unchanged"])
            self.assertEqual(before["findings"][0]["id"], after["findings"][0]["id"])
            with closing(relate.Database(str(root / "recovery.rl"), read_only=True)) as g:
                self.assertEqual(g.execute(
                    "MATCH (:Fund {id:'benji'})-[a:AUDITED_BY]->(:Auditor) RETURN count(a) AS count"
                ).data, [{"count": 0}])
                self.assertEqual(g.execute(
                    "MATCH (:Finding {kind:'orphan',subjectId:'benji',field:'auditor',status:'open'})"
                    "-[:PRODUCED_BY]->(r:Run)-[:ATTEMPTED]->(:Task {id:$id,status:'done'}) "
                    "RETURN r.outcome AS outcome ORDER BY r.outcome", {"id": after["task"]["id"]},
                ).data, [{"outcome": "interrupted"}, {"outcome": "success"}])
