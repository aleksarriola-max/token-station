from review import history, read, transaction
from candidates import stage, decide, pending
import test_review
import unittest


class CandidateTest(unittest.TestCase):
    setUp = test_review.ReviewTest.setUp

    def test_staging_is_private_to_review_until_approved(self):
        table = "fund,as_of,underlying,weight_percent\nousg,2026-12-09,buidl,33.41\n"
        with transaction(self.conn):
            candidate = stage(self.conn, table, "https://ondo.finance/ousg")
            self.assertEqual(candidate, stage(self.conn, table, "https://ondo.finance/ousg"))
        before = history(self.conn, self.related)
        preview, = pending(self.conn)
        self.assertEqual(history(self.conn, self.related), before)
        self.assertIsNone(preview["prior"])
        self.assertEqual(preview["baseline_positions"]["buidl"], 3170)
        self.assertEqual(preview["positions"]["buidl"], 3341)
        predicted = [audit["id"] for audit in preview["affected_audits"]]
        self.assertEqual(predicted, [self.related])
        with transaction(self.conn):
            approved = decide(self.conn, candidate["id"], True, "test reviewer", "Matched issuer table.")
        self.assertEqual(approved["result"]["revised"], [self.related])
        self.assertEqual(approved["result"]["evaluated"], predicted)
        traced = read(self.conn, """
            MATCH (:PortfolioPublication {id:$id})-[:VERIFIED_FROM]->(:Candidate)-[:EXTRACTED]->(r:SourceRow)
            RETURN r.line AS line, r.instrument AS instrument
            """, id=approved["result"]["publication"])
        self.assertEqual(traced, [{"line": 2, "instrument": "buidl"}])
