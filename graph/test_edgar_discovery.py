import json
import os
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.edgar_discovery import FUND_NAME, INDEX, SERIES, discover, fetch_sec, inspect_local_filing, verify_document


def document(series=SERIES, related_series="S000000999", cik="0001786958", form="N-MFP3"):
    return (f'<edgarSubmission xmlns="urn:fixture"><headerData><submissionType>{form}</submissionType>'
            f'</headerData><formData><generalInfo><seriesId>{series}</seriesId>'
            f'<nameOfSeries>{FUND_NAME}</nameOfSeries><reportDate>2026-10-31</reportDate><cik>{cik}</cik>'
            '</generalInfo><seriesLevelInfo><feederFund>'
            f'<seriesId>{related_series}</seriesId></feederFund></seriesLevelInfo></formData></edgarSubmission>').encode()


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
            form = "N-MFP3/A" if amendment.replace("-", "") in url else "N-MFP3"
            return document(series=series, form=form)

        state = {}
        discover(state, "first", fetch)
        self.assertEqual(list(state["documents"]), [target])
        discover(state, "repeat", fetch)
        self.assertEqual(len(requests), 4)
        source["form"].insert(0, "N-MFP3/A")
        source["accessionNumber"].insert(0, amendment)
        discover(state, "amendment", fetch)
        self.assertEqual(set(state["documents"]), {target, amendment})
        self.assertEqual(state["documents"][amendment]["form"], "N-MFP3/A")
        source["form"][1] = "N-MFP3/A"
        source["form"][2] = "N-MFP3/A"
        discover(state, "mismatch", fetch)
        self.assertEqual(state["status"], "partial")
        self.assertEqual(state["failures"], [{"accession": target, "kind": "ValueError"}])
        self.assertEqual(state["documents"][target]["form"], "N-MFP3")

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
            return document()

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

    def test_uses_filing_identity_and_ignores_related_series(self):
        self.assertEqual(verify_document(document())["series"], SERIES)
        self.assertIsNone(verify_document(document(series="S000000001", related_series=SERIES)))
        self.assertIsNone(verify_document(document(cik="0001000000")))
        with self.assertRaisesRegex(ValueError, "generalInfo"):
            verify_document(b"<edgarSubmission/>")

    def test_local_copy_is_labeled_without_claiming_online_provenance(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "primary_doc.xml"
            path.write_bytes(document())
            output = inspect_local_filing(path, "0002071691-26-025490")
            self.assertEqual(output["capture"], "operator_supplied")
            self.assertFalse(output["accession_verified_online"])
            self.assertEqual(output["as_of"], "2026-10-31")
            with self.assertRaises(ValueError):
                inspect_local_filing(path, "wrong-id")
            path.write_bytes(document(series="S000000001", related_series=SERIES))
            with self.assertRaisesRegex(ValueError, "does not identify"):
                inspect_local_filing(path, "0002071691-26-025490")

    def test_extracts_unique_accountant_only_from_series_level(self):
        source = document()
        original = verify_document(source)
        self.assertNotIn("reported_accountant", original)
        observed = source.replace(b"<feederFund>", b"<indpPubAccountant><name>Example LLP</name></indpPubAccountant><feederFund>")
        self.assertEqual(verify_document(observed)["reported_accountant"]["name"], "Example LLP")
        ambiguous = observed.replace(b"</indpPubAccountant>", b"<name>Another LLP</name></indpPubAccountant>")
        self.assertNotIn("reported_accountant", verify_document(ambiguous))

    def test_schedule_keeps_missing_values_out_of_reported_totals(self):
        def row(category, value):
            return (f"<scheduleOfPortfolioSecuritiesInfo><investmentCategory>{category}</investmentCategory>"
                    f"<includingValueOfAnySponsorSupport>{value}</includingValueOfAnySponsorSupport>"
                    "</scheduleOfPortfolioSecuritiesInfo>").encode()

        rows = row("Treasury", "1.25") + row("Treasury", "2.75") + row("Repo", "")
        filing = document().replace(b"</formData>", rows + b"</formData>")
        schedule = verify_document(filing)["portfolio_schedule"]
        self.assertEqual(schedule["rows"], 3)
        self.assertEqual(schedule["incomplete_rows"], 1)
        self.assertEqual(schedule["categories"], [{"name": "Treasury", "rows": 2, "reported_value_usd": "4.00"}])

    def test_reviewed_schedule_updates_only_audits_with_the_dependency(self):
        filing = verify_document(document().replace(b"</formData>", (
            b"<scheduleOfPortfolioSecuritiesInfo><investmentCategory>Treasury</investmentCategory>"
            b"<includingValueOfAnySponsorSupport>4.00</includingValueOfAnySponsorSupport>"
            b"</scheduleOfPortfolioSecuritiesInfo></formData>")))
        filing.update(accession="0002071691-26-025490", url="https://www.sec.gov/Archives/edgar/data/1786958/000207169126025490/0002071691-26-025490-index.htm")
        amendment = {**filing, "accession": "0002071691-26-025491", "form": "N-MFP3/A", "sha256": "a" * 64,
                     "url": "https://www.sec.gov/Archives/edgar/data/1786958/000207169126025491/0002071691-26-025491-index.htm"}
        self.check_replacement(filing, amendment)

    @unittest.skipUnless(os.getenv("SEC_CONTACT_EMAIL"), "EDGAR live replay requires SEC_CONTACT_EMAIL")
    def test_historical_benji_amendment(self):
        filings = []
        for accession, form in (("0001752724-24-171438", "N-MFP3"), ("0001752724-24-208573", "N-MFP3/A")):
            base = "https://www.sec.gov/Archives/edgar/data/1786958/" + accession.replace("-", "")
            filing = verify_document(fetch_sec(base + "/primary_doc.xml", os.environ["SEC_CONTACT_EMAIL"]))
            self.assertIsNotNone(filing)
            self.assertEqual((filing["as_of"], filing["form"]), ("2024-07-31", form))
            filing.update(accession=accession, url=f"{base}/{accession}-index.htm")
            filings.append(filing)
        self.assertNotEqual(filings[0]["sha256"], filings[1]["sha256"])
        self.check_replacement(*filings)

    def check_replacement(self, filing, amendment):
        from test_review import ReviewTest
        from review import evidence_fingerprints, approve_regulatory_schedule, audit_packet, digest, history, record, transaction
        from verify_audit_packet import verify
        case = ReviewTest()
        self.addCleanup(case.doCleanups)
        case.setUp()
        with transaction(case.conn):
            key, _ = record(case.conn, "benji", "ustb", "us_qualified_purchaser")
        with self.assertRaisesRegex(ValueError, "Confirm"):
            with transaction(case.conn):
                approve_regulatory_schedule(case.conn, filing, "QA", "Fixture", False)
        with transaction(case.conn):
            approved = approve_regulatory_schedule(case.conn, filing, "QA", "Fixture", True)
            repeated = approve_regulatory_schedule(case.conn, filing, "QA", "Retry", True)
        self.assertIn(key, approved["revised"])
        self.assertNotIn(case.unrelated, approved["revised"])
        self.assertTrue(repeated["replayed"])
        newest, previous = history(case.conn, key)
        self.assertEqual(newest["result"]["portfolio_positions"], previous["result"]["portfolio_positions"])
        self.assertEqual(newest["result"]["reviewed_schedules"][0]["evidence"]["sha256"], filing["sha256"])
        with self.assertRaisesRegex(ValueError, "explicitly naming"):
            with transaction(case.conn):
                approve_regulatory_schedule(case.conn, amendment, "QA", "Missing predecessor", True)
        with self.assertRaisesRegex(ValueError, "explicitly naming"):
            with transaction(case.conn):
                approve_regulatory_schedule(case.conn, {**amendment, "form": "N-MFP3"}, "QA", "Wrong form",
                                            True, filing["accession"])
        with transaction(case.conn):
            replaced = approve_regulatory_schedule(case.conn, amendment, "QA", "Compared both schedules",
                                                   True, filing["accession"])
            repeats = approve_regulatory_schedule(case.conn, amendment, "QA", "Retry", True, filing["accession"])
        self.assertIn(key, replaced["revised"])
        self.assertNotIn(case.unrelated, replaced["revised"])
        self.assertTrue(repeats["replayed"])
        latest, prior, baseline = history(case.conn, key)
        self.assertEqual(latest["result"]["reviewed_schedules"][0]["evidence"]["accession"], amendment["accession"])
        self.assertEqual(prior, newest)
        self.assertEqual(baseline, previous)
        packet = audit_packet(case.conn, key)
        self.assertEqual(verify(packet)["regulatory_filings"], 2)
        packet["payload"]["revisions"][0]["result"]["reviewed_schedules"][0]["evidence"]["portfolio_schedule"]["rows"] += 1
        edited_revision = packet["payload"]["revisions"][0]
        edited_revision["evidence_sha256"] = evidence_fingerprints(edited_revision["result"])
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "category counts do not reconcile"):
            verify(packet)

