import unittest
import test_review
from fee_watch import current_fees, update_fee, watch_fee
from review import transaction


class FeeTest(unittest.TestCase):
    setUp = test_review.ReviewTest.setUp

    def test_fee_change_exact_scope_duplicate_and_isolation(self):
        with transaction(self.conn):
            watch_fee(self.conn, self.related, "buidl", "Ethereum")
            watch_fee(self.conn, self.unrelated, "buidl", "Solana")
        previous = current_fees(self.conn, self.unrelated)
        args = ("buidl", "Ethereum", "0.42", "2026-12-10", "https://example.org/fixture")
        with transaction(self.conn):
            event = update_fee(self.conn, *args)
            self.assertEqual(event["affected"], [self.related])
            self.assertTrue(update_fee(self.conn, *args)["replayed"])
        self.assertEqual(current_fees(self.conn, self.related)[0]["rate"], "0.42")
        self.assertEqual(current_fees(self.conn, self.unrelated), previous)
