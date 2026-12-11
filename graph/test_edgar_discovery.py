import json
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.edgar_discovery import FUND_NAME, INDEX, SERIES, discover


class EdgarDiscoveryTest(unittest.TestCase):
    def test_verifies_exact_series_and_preserves_documents_on_source_failure(self):
        target = "0002071691-26-025490"
        other = "0002071691-26-025491"
        amendment = "0002071691-26-025492"
        source = {"form": ["N-MFP3", "N-MFP3"], "accessionNumber": [other, target]}
        requests = []

        def fetch(url):
            requests.append(url)
            if url == INDEX:
                return json.dumps({"filings": {"recent": source}}).encode()
            exact = other.replace("-", "") not in url
            series = SERIES if exact else "S000000001"
            return (f"<filing><seriesId>{series}</seriesId><nameOfSeries>{FUND_NAME}</nameOfSeries>"
                    "<reportDate>2026-10-31</reportDate></filing>").encode()

        state = {}
        discover(state, "first", fetch)
        self.assertEqual(list(state["documents"]), [target])
        discover(state, "repeat", fetch)
        self.assertEqual(len(requests), 4)
        source["form"].insert(0, "N-MFP3/A")
        source["accessionNumber"].insert(0, amendment)
        discover(state, "amendment", fetch)
        self.assertEqual(set(state["documents"]), {target, amendment})

        def outage(_):
            raise OSError("simulated source block")

        discover(state, "failure", outage)
        self.assertEqual(state["status"], "unavailable")
        self.assertEqual(state["last_success"], "amendment")
        self.assertEqual(set(state["documents"]), {target, amendment})

    def test_invalid_document_does_not_hide_other_filings_and_retries(self):
        stale = "0002071691-26-025490"
        good = "0002071691-26-025491"
        state = {}
        repaired = False

        def fetch(url):
            if url == INDEX:
                return json.dumps({"filings": {"recent": {
                    "form": ["N-MFP3", "N-MFP3"], "accessionNumber": [stale, good]}}}).encode()
            if stale.replace("-", "") in url and not repaired:
                return b"<html/>"
            return (f"<filing><seriesId>{SERIES}</seriesId><nameOfSeries>{FUND_NAME}</nameOfSeries>"
                    "<reportDate>2026-10-31</reportDate></filing>").encode()

        discover(state, "partial", fetch)
        self.assertEqual(state["status"], "partial")
        self.assertEqual(state["checked_in_window"], 1)
        self.assertEqual(list(state["documents"]), [good])
        repaired = True
        discover(state, "recovered", fetch)
        self.assertEqual(state["status"], "checked")
        self.assertEqual(state["checked_in_window"], 2)
        self.assertEqual(state["last_success"], "recovered")
        self.assertEqual(set(state["documents"]), {stale, good})
