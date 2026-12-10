import unittest

from switch_audit import audit
from verify import custody_concentration


class SwitchAuditTest(unittest.TestCase):
    def test_shared_custody_and_matching_access(self):
        result = audit("buidl", "ustb", "us_qualified_purchaser")
        self.assertEqual(result["custody"]["status"], "shared")
        self.assertEqual(result["custody"]["shared"], ["The Bank of New York Mellon"])
        self.assertEqual(result["access"]["status"], "matched")
        self.assertEqual({row["fund"] for row in result["custody"]["evidence"]}, {"buidl", "ustb"})
        self.assertTrue(all(row["source"] and row["date"] for row in result["custody"]["evidence"]))

    def test_missing_direct_custody_and_access_stay_unresolved(self):
        result = audit("buidl", "ousg", "us_retail")
        self.assertEqual(result["custody"]["status"], "unresolved")
        self.assertEqual(result["access"]["status"], "unresolved")

    def test_same_fund_is_rejected(self):
        with self.assertRaises(ValueError):
            audit("ustb", "ustb", "us_retail")

    def test_custody_excludes_uncertain_exposure_from_confirmed_share(self):
        rows = [
            {"fund": "a", "custodian": "Bank", "status": "confirmed"},
            {"fund": "a", "custodian": "Bank", "status": "confirmed"},
            {"fund": "b", "custodian": "Bank", "status": "unconfirmed"},
        ]
        amounts = [{"fund": "a", "aum": 40}, {"fund": "b", "aum": 35}, {"fund": "c", "aum": 25}]
        result = custody_concentration(rows, amounts)
        self.assertEqual(result["custodians"][0]["share_of_total_pct"], 40)
        self.assertEqual(result["custodians"][0]["possible_additional_share_pct"], 35)
        self.assertEqual(result["aum_without_confirmed_custody"], 60)
