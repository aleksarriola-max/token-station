from functools import partial
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts.provider_monitor import REPORTS, scan
from scripts.ustb_holdings import extract, fetch, scan as scan_ustb


class ProviderMonitorTest(unittest.TestCase):
    def test_ustb_monitor_keeps_unreported_weight_and_last_verified_table(self):
        table = """<table><tr><th>Other table</th></tr></table>
        <h3 id="holdings">Holdings</h3><p>As of 12/07/2026</p>
        <table><tr><th>Security Name</th><th>Base Value/Cost</th><th>Maturity</th>
        <th>Current Yld</th><th>% of Fund</th></tr>
        <tr><td>Treasury bill</td><td>$100</td><td>Dec 24</td><td>4%</td><td>2.50%</td></tr></table>"""
        self.assertIsNone(extract(table)["buidl_weight_bps"])
        self.assertEqual(extract(table.replace("Treasury bill", "BlackRock BUIDL"))["buidl_weight_bps"], 250)
        state = {}
        scan_ustb(state, "first", lambda: extract(table))
        capture = {"body_sha256": "a" * 64, "body_bytes": 999}
        scan_ustb(state, "repeated", lambda: {**extract(table), "capture": capture})
        self.assertEqual(state["attempt"]["status"], "unchanged")
        scan_ustb(state, "failure", lambda: extract(table.replace("% of Fund", "Unknown column")))
        self.assertEqual(state["attempt"]["status"], "unavailable")
        self.assertEqual(state["verified"]["checked_at"], "repeated")
        self.assertEqual(state["verified"]["evidence"]["capture"], {**capture, "captured_at": "repeated"})

        output = Path(self.enterContext(TemporaryDirectory()))
        first = "2026-12-11T10:00:00Z"
        with patch("scripts.ustb_holdings.fetch_response", return_value=table.encode()) as download:
            scan_ustb(state, first, partial(fetch, archive_dir=output, captured_at=first))
            download.assert_called_once()
        archived, = output.glob("*.zip")
        original = state["verified"]
        with ZipFile(archived) as bundle:
            manifest = json.loads(bundle.read("observation.json"))
            self.assertEqual(bundle.read("response.html"), table.encode())
            self.assertEqual(manifest["capture"], original["evidence"]["capture"])
            self.assertEqual(manifest["observation"], extract(table))
        with patch("scripts.ustb_holdings.fetch_response", return_value=b"<p>Issuer layout changed</p>"):
            scan_ustb(state, "2026-12-11T11:00:00Z", partial(fetch, archive_dir=output))
        self.assertEqual(state["attempt"]["status"], "unavailable")
        self.assertEqual(state["verified"], original)
        self.assertEqual(list(output.glob("*.zip")), [archived])
        now = "2026-12-11T12:00:00Z"
        with patch("scripts.ustb_holdings.fetch_response", return_value=(table + "<footer>changed</footer>").encode()):
            scan_ustb(state, now, partial(fetch, archive_dir=output, captured_at=now))
        self.assertEqual(state["attempt"]["status"], "unchanged")
        self.assertIsNone(state["verified"]["evidence"]["buidl_weight_bps"])
        self.assertEqual(len(list(output.glob("*.zip"))), 2)
        self.assertNotEqual(state["verified"]["evidence"]["capture"]["body_sha256"], manifest["capture"]["body_sha256"])

    def test_partial_outage_and_returning_document_are_independent(self):
        state = {}

        def fetch(benji, ousg):
            def verify(url):
                fund, value = ("benji", benji) if url == REPORTS["benji"] else ("ousg", ousg)
                if value is None:
                    raise OSError("fixture outage")
                return {"fund": fund, "role": "auditor", "url": url, "value": value}, fund + value
            return verify

        scan(state, "initial", fetch("A", "X"))
        scan(state, "partial", fetch("B", None))
        self.assertEqual(state["ousg"]["verified"]["checked_at"], "initial")
        self.assertEqual(state["ousg"]["attempts"][-1]["status"], "verification_failed")
        self.assertEqual(state["benji"]["verified"]["checked_at"], "partial")
        scan(state, "restored", fetch("A", "Y"))
        scan(state, "returned", fetch("B", "Y"))
        scan(state, "repeat", fetch("B", "Y"))
        changes = state["benji"]["changes"]
        self.assertEqual([item["current"]["evidence"]["value"] for item in changes], ["B", "A", "B"])
        self.assertEqual(len({item["id"] for item in changes}), 3)
        self.assertEqual(state["ousg"]["changes"][0]["previous"]["checked_at"], "initial")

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

    def test_graph_review_survives_feed_reimport_and_does_not_mutate_audits(self):
        from test_review import ReviewTest
        from review import (acknowledge_provider_finding, audit_packet, list_audits,
                            provider_findings, record, sync_provider_findings, transaction, withdraw_provider_finding)

        case = ReviewTest()
        self.addCleanup(case.doCleanups)
        case.setUp()
        conn = case.conn
        before = list_audits(conn)
        source = REPORTS["benji"]
        old = {"fund": "benji", "role": "auditor", "url": source, "value": "Fixture A"}
        item = {"id": "fixture", "previous": {"evidence": old},
                "current": {"evidence": {**old, "value": "Fixture B"}}}
        docs = {"benji": {"changes": [item]}}
        with transaction(conn):
            sync_provider_findings(conn, docs)
            found, = provider_findings(conn)
            self.assertEqual(found["status"], "pending")
            acknowledge_provider_finding(conn, found["id"], "Checked the synthetic amendment")
            sync_provider_findings(conn, docs)
        reviewed, = provider_findings(conn)
        self.assertEqual(reviewed["status"], "reviewed")
        self.assertEqual(reviewed["reason"], "Checked the synthetic amendment")
        self.assertEqual(list_audits(conn), before)
        self.assertEqual(audit_packet(conn, case.unrelated)["payload"]["provider_findings"], [])
        with transaction(conn):
            affected, _ = record(conn, "benji", "ustb", "us_qualified_purchaser")
        exported, = audit_packet(conn, affected)["payload"]["provider_findings"]
        self.assertEqual(exported["reason"], "Checked the synthetic amendment")
        self.assertEqual(exported["evidence"]["current"]["evidence"]["value"], "Fixture B")
        item["current"]["evidence"]["role"] = "custodian"
        with self.assertRaisesRegex(ValueError, "expected issuer, fund and role"):
            with transaction(conn):
                sync_provider_findings(conn, docs)

    def test_verified_report_creates_one_gap_finding_without_claiming_approval(self):
        from test_review import ReviewTest
        from review import provider_findings, sync_provider_findings, transaction
        case = ReviewTest()
        self.addCleanup(case.doCleanups)
        case.setUp()
        conn = case.conn
        docs = {"benji": {"verified": {"sha256": "fixture-report", "checked_at": "2026-12-11",
                "evidence": {"fund": "benji", "role": "auditor", "url": REPORTS["benji"],
                             "value": "Fixture auditor", "as_of": "2026-03-31"}}}}
        with transaction(conn):
            sync_provider_findings(conn, docs)
            sync_provider_findings(conn, docs)
        finding, = provider_findings(conn)
        self.assertEqual(finding["status"], "pending")
        self.assertIsNone(finding["evidence"]["previous"])
        self.assertEqual(finding["evidence"]["changed"], ["audit_evidence_gap"])

    def test_promotion_requires_review_and_revises_only_related_audits(self):
        from test_review import ReviewTest
        from review import (acknowledge_provider_finding, approve_provider_finding, history,
                            provider_findings, record, sync_provider_findings, transaction, withdraw_provider_finding)
        case = ReviewTest()
        self.addCleanup(case.doCleanups)
        case.setUp()
        conn = case.conn
        docs = {"benji": {"verified": {"sha256": "fixture-report", "checked_at": "2026-12-11",
                "evidence": {"fund": "benji", "role": "auditor", "url": REPORTS["benji"],
                             "value": "Fixture auditor", "as_of": "2026-03-31"}}}}
        with transaction(conn):
            related, _ = record(conn, "benji", "ustb", "us_qualified_purchaser")
            sync_provider_findings(conn, docs)
        finding, = provider_findings(conn)
        with self.assertRaisesRegex(ValueError, "Review the original"):
            with transaction(conn):
                approve_provider_finding(conn, finding["id"], "QA", "Fixture approval")
        with transaction(conn):
            acknowledge_provider_finding(conn, finding["id"], "Checked fixture")
            approved = approve_provider_finding(conn, finding["id"], "QA", "Fixture approval")
        self.assertIn(related, approved["revised"])
        self.assertNotIn(case.unrelated, approved["revised"])
        before, after = reversed(history(conn, related))
        self.assertNotIn("reviewed_auditors", before["result"])
        self.assertEqual(after["result"]["reviewed_auditors"][0]["name"], "Fixture auditor")
        with transaction(conn):
            replay = approve_provider_finding(conn, finding["id"], "QA", "Retry")
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["revised"], [])
        with transaction(conn):
            withdrawn = withdraw_provider_finding(conn, finding["id"], "QA", "Fixture disclosure withdrawn")
            sync_provider_findings(conn, docs)
        self.assertIn(related, withdrawn["revised"])
        self.assertNotIn(case.unrelated, withdrawn["revised"])
        newest, preserved, original = history(conn, related)
        self.assertEqual([row["sequence"] for row in (newest, preserved, original)], [3, 2, 1])
        self.assertNotIn("reviewed_auditors", newest["result"])
        self.assertEqual(preserved["result"]["reviewed_auditors"][0]["name"], "Fixture auditor")
        self.assertEqual(provider_findings(conn)[0]["withdrawal_reason"], "Fixture disclosure withdrawn")
        from review import audit_packet, digest, evidence_fingerprints
        from verify_audit_packet import verify

        packet = audit_packet(conn, related)
        self.assertEqual(verify(packet)["provider_findings"], 1)
        packet["payload"]["revisions"][0]["result"]["reviewed_auditors"] = preserved["result"]["reviewed_auditors"]
        edited_revision = packet["payload"]["revisions"][0]
        edited_revision["evidence_sha256"] = evidence_fingerprints(edited_revision["result"])
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "still uses withdrawn"):
            verify(packet)
        with transaction(conn):
            replay = withdraw_provider_finding(conn, finding["id"], "QA", "Retry")
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["revised"], [])
