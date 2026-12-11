import unittest

from scripts.provider_monitor import REPORTS, scan


class ProviderMonitorTest(unittest.TestCase):
    def test_semantic_change_survives_rechecks_and_outage(self):
        state = {}

        def baseline(url):
            fund = next(fund for fund, source in REPORTS.items() if source == url)
            return {"fund": fund, "role": "auditor", "url": url, "value": "Firm A"}, fund + "-1"

        def corrected(url):
            evidence, fingerprint = baseline(url)
            if evidence["fund"] == "benji":
                return {**evidence, "value": "Firm B"}, "benji-2"
            return evidence, fingerprint

        def outage(url):
            raise OSError("fixture outage")

        scan(state, "first", baseline)
        scan(state, "correction", corrected)
        scan(state, "repeat", corrected)
        scan(state, "failure", outage)
        benji = state["benji"]
        self.assertEqual(benji["verified"]["checked_at"], "repeat")
        self.assertEqual(benji["attempts"][-1]["status"], "verification_failed")
        self.assertEqual(len(benji["changes"]), 1)
        self.assertEqual(benji["changes"][0]["status"], "pending_review")
        self.assertEqual(benji["changes"][0]["changed"], ["value"])
        self.assertNotIn("changes", state["ousg"])
