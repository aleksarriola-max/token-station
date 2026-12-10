from review import read, transaction
from candidates import stage, decide
import test_review
import unittest


class CandidateTest(unittest.TestCase):
    setUp = test_review.ReviewTest.setUp

    def test_staging_is_private_to_review_until_approved(self):
        table = "fund,as_of,underlying,weight_percent\nousg,2026-12-09,buidl,33.41\n"
        with transaction(self.conn):
            candidate = stage(self.conn, table, "https://ondo.finance/ousg")
            self.assertEqual(candidate, stage(self.conn, table, "https://ondo.finance/ousg"))
        with transaction(self.conn):
            approved = decide(self.conn, candidate["id"], True, "test reviewer", "Matched issuer table.")
        self.assertEqual(approved["result"]["revised"], [self.related])
        traced = read(self.conn, """
            MATCH (:PortfolioPublication {id:$id})-[:VERIFIED_FROM]->(:Candidate)-[:EXTRACTED]->(r:SourceRow)
            RETURN r.line AS line, r.instrument AS instrument
            """, id=approved["result"]["publication"])
        self.assertEqual(traced, [{"line": 2, "instrument": "buidl"}])
