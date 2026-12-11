import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import relate

from candidates import decide, stage
from dependencies import LINKS
from review import apply_on, audit_packet, digest, curated_publications, history, initialize, list_audits, read, record, set_limit, sync_publications, transaction

from verify_audit_packet import verify

PERSONA = "us_qualified_purchaser"


def publication(as_of):
    rows = [row for row in json.loads(LINKS.read_text(encoding="utf-8"))["positions"] if row["as_of"] == as_of]
    return {"fund": "ousg", "as_of": as_of, "source": rows[0]["source"], "coverage": "partial",
            "positions": {row["underlying"]: row["weight_bps"] for row in rows}}


class ReviewTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        path = Path(directory) / "audit.rl"
        initialize(path, bootstrap_latest=False)
        self.conn = self.enterContext(relate.connect(str(path)))
        with transaction(self.conn):
            self.related = record(self.conn, "buidl", "ousg", PERSONA)[0]
            self.unrelated = record(self.conn, "buidl", "ustb", PERSONA)[0]

    def test_private_backup_recovers_history_and_rolls_back_tampering(self):
        from review_backup import export_backup, restore_backup

        with transaction(self.conn):
            read(self.conn, "CREATE (:BrowserSeed {version:1})")
            set_limit(self.conn, self.related, 3200)
            apply_on(self.conn, publication("2026-12-09"))
        original = audit_packet(self.conn, self.related)
        backup = export_backup(self.conn)
        with relate.connect(":memory:") as restored:
            tampered = json.loads(json.dumps(backup))
            tampered["payload"]["edges"][-1]["b"] = -1
            with self.assertRaisesRegex(ValueError, "checksum"):
                with transaction(restored):
                    restore_backup(restored, tampered)
            tampered["sha256"] = digest(tampered["payload"])
            with self.assertRaisesRegex(ValueError, "unknown node"):
                with transaction(restored):
                    restore_backup(restored, tampered)
            self.assertEqual(read(restored, "MATCH (n) RETURN count(n) AS total"), [{"total": 0}])
            with transaction(restored):
                self.assertEqual(restore_backup(restored, backup)["audits"], 2)
            self.assertEqual(audit_packet(restored, self.related), original)
            with transaction(restored):
                changed = original["payload"]["revisions"][0]
                changed["result"]["portfolio_positions"][0]["weight_bps"] = 99
                read(restored, "MATCH (v:AuditRevision {id:$id}) SET v.result=$result",
                     id=changed["id"], result=json.dumps(changed["result"]))
            internally_inconsistent = export_backup(restored)
            with self.assertRaisesRegex(ValueError, "empty workspace"):
                with transaction(restored):
                    restore_backup(restored, backup)
        with relate.connect(":memory:") as empty:
            with self.assertRaisesRegex(ValueError, "evidence fingerprints"):
                with transaction(empty):
                    restore_backup(empty, internally_inconsistent)
            self.assertEqual(read(empty, "MATCH (n) RETURN count(n) AS total"), [{"total": 0}])

    def test_evidence_fingerprints_detect_changed_observations(self):
        packet = audit_packet(self.conn, self.related)
        revision = packet["payload"]["revisions"][0]
        self.assertIn("portfolio_positions", revision["evidence_sha256"])
        self.assertEqual(verify(packet)["revision"], 1)

        revision["result"]["portfolio_positions"][0]["date"] = "2026-01-01"
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "evidence fingerprints"):
            verify(packet)

    def test_export_links_review_decision_to_publication(self):
        pub = publication("2026-12-09")
        rows = ["fund,as_of,underlying,weight_percent"]
        rows.extend(f"ousg,{pub['as_of']},{fund},{weight / 100:.2f}"
                    for fund, weight in pub["positions"].items())
        with transaction(self.conn):
            candidate = stage(self.conn, "\n".join(rows), pub["source"])
            decide(self.conn, candidate["id"], True, "QA", "Compared issuer observation")
        packet = audit_packet(self.conn, self.related)
        approval, = packet["payload"]["publication_approvals"]
        self.assertEqual(approval["candidate"], candidate["id"])
        self.assertEqual(approval["reviewer"], "QA")
        self.assertEqual(verify(packet)["revision"], 2)
        approval["sequence"] = 1
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "publication approval or revision link"):
            verify(packet)

    def accept(self, pub):
        with transaction(self.conn):
            return apply_on(self.conn, pub)

    def test_issuer_feed_sync_only_applies_approved_publications(self):
        from scripts.ousg_monitor import fingerprint, update

        feed = {"approved": [], "candidates": []}
        candidate = {**publication("2026-12-09"), "as_of": "2026-12-10", "positions": {"buidl": 3344}}
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
            sync_publications(self.conn, curated_publications())
        baseline = list_audits(self.conn)
        detection = {"source": candidate["source"], "body_sha256": "a" * 64, "body_bytes": 100,
                     "locator": "Portfolio Overview"}
        update(feed, candidate, "scan", capture=detection)
        self.assertEqual(feed["candidates"][0]["detection_capture"]["captured_at"], "scan")
        before = json.dumps(feed, sort_keys=True)
        with self.assertRaisesRegex(ValueError, "predates"):
            update(feed, publication("2026-10-05"), "stale")
        with self.assertRaisesRegex(ValueError, "current pending fingerprint"):
            update(feed, candidate, "invalid", "approve", "wrong-id", "QA", "Review")
        self.assertEqual(json.dumps(feed, sort_keys=True), before)
        with transaction(self.conn):
            pending = sync_publications(self.conn, curated_publications() + feed["approved"])
        self.assertEqual(pending["changes"], [])
        self.assertEqual(pending["audits"], baseline)
        update(feed, candidate, "2026-12-11T00:00:00+00:00", "approve", fingerprint(candidate), "QA", "Test feed synchronization",
               capture={**detection, "body_sha256": "b" * 64})
        self.assertEqual(feed["candidates"][0]["decision_capture"]["body_sha256"], "b" * 64)
        self.assertEqual(feed["candidates"][0]["id"], fingerprint(candidate))
        with transaction(self.conn):
            approved = sync_publications(self.conn, curated_publications() + feed["approved"])
            repeated = sync_publications(self.conn, curated_publications() + feed["approved"])
        self.assertEqual([change["revised"] for change in approved["changes"]], [[self.related]])
        self.assertEqual(repeated["changes"], [])
        self.assertEqual(repeated["audits"], approved["audits"])
        self.assertEqual(len(history(self.conn, self.unrelated)), 1)
        audited = next(audit for audit in approved["audits"] if audit["id"] == self.related)
        self.assertEqual(audited["weight"], 3344)
        capture = history(self.conn, self.related)[0]["issuer_capture"]
        self.assertEqual(capture["body_sha256"], "b" * 64)
        self.assertEqual(capture["source"], candidate["source"])
        packet = audit_packet(self.conn, self.related)
        self.assertEqual(verify(packet)["revision"], 3)
        packet["payload"]["revisions"][0]["issuer_capture"]["source"] = "https://example.com/"
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "Invalid issuer capture"):
            verify(packet)
        modified = packet["payload"]["revisions"][0]["issuer_capture"]
        modified["source"] = capture["source"]
        modified["captured_at"] = "2026-12-09T00:00:00+00:00"
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "cover the publication cutoff"):
            verify(packet)
        self.assertEqual(len(audited["alerts"]), 1)

    def test_returning_issuer_candidate_requires_fresh_review(self):
        from scripts.ousg_monitor import fingerprint, update

        feed = {"approved": [], "candidates": []}
        first = {**publication("2026-12-09"), "as_of": "2026-12-10", "positions": {"buidl": 3344}}
        second = {**first, "positions": {"buidl": 3350}}
        update(feed, first, "first scan")
        original = json.dumps(feed, sort_keys=True)
        with self.assertRaisesRegex(ValueError, "current pending fingerprint"):
            update(feed, second, "changed before approval", "approve", fingerprint(first), "QA", "Review")
        self.assertEqual(json.dumps(feed, sort_keys=True), original)
        update(feed, second, "second scan")
        self.assertEqual([item["status"] for item in feed["candidates"]], ["superseded", "pending"])
        with self.assertRaisesRegex(ValueError, "current pending fingerprint"):
            update(feed, first, "returned before scan", "approve", fingerprint(first), "QA", "Review")
        update(feed, first, "return scan")
        self.assertEqual([item["status"] for item in feed["candidates"]], ["pending", "superseded"])
        self.assertEqual(feed["candidates"][0]["returned_at"], "return scan")
        self.assertEqual(feed["approved"], [])
        update(feed, first, "approval", "approve", fingerprint(first), "QA", "Checked the returning observation")
        self.assertEqual(feed["approved"], [first])

    def test_selective_reaudit_replays_real_snapshots(self):
        self.assertEqual(self.accept(publication("2026-10-05"))["replayed"], True)
        result = self.accept(publication("2026-12-09"))
        self.assertEqual(result["evaluated"], [self.related])
        self.assertEqual(result["revised"], [self.related])
        revisions = history(self.conn, self.related)
        before, after = revisions[1], revisions[0]
        self.assertEqual([row["sequence"] for row in revisions], [2, 1])
        weights = [
            next(p["weight_bps"] for p in row["result"]["portfolio_positions"] if p["underlying"] == "buidl")
            for row in (before, after)
        ]
        self.assertEqual(weights, [3170, 3341])
        self.assertEqual(after["publication"], result["publication"])
        self.assertEqual(len(history(self.conn, self.unrelated)), 1)
        used = read(self.conn, """
            MATCH (:AuditRevision {id:$id})-[:USED_EVIDENCE]->(e:AuditEvidence {category:'portfolio_positions'})
            RETURN e.payload AS payload
            """, id=before["id"])
        self.assertEqual(sorted(json.loads(r["payload"])["weight_bps"] for r in used), [1286, 3170])
        self.assertTrue(self.accept(publication("2026-12-09"))["replayed"])
        self.assertEqual(history(self.conn, self.related), revisions)

    def test_partial_omission_keeps_previous_observation(self):
        pub = publication("2026-12-09")
        del pub["positions"]["benji"]
        self.accept(pub)
        evidence = history(self.conn, self.related)[0]["result"]["portfolio_positions"]
        self.assertEqual(next(row["date"] for row in evidence if row["underlying"] == "benji"), "2026-10-05")

    def test_failed_reaudit_rolls_back_publication_and_is_retryable(self):
        pub = publication("2026-12-09")
        with patch("review.record", side_effect=RuntimeError("injected failure")):
            with self.assertRaises(RuntimeError):
                self.accept(pub)
        self.assertEqual(len(history(self.conn, self.related)), 1)
        self.assertEqual(read(self.conn, """
            MATCH (p:PortfolioPublication {asOf:'2026-12-09'}) RETURN count(p) AS count
            """), [{"count": 0}])
        self.assertEqual(self.accept(pub)["revised"], [self.related])

    def test_rejects_same_day_conflict_and_bad_weights(self):
        pub = publication("2026-12-09")
        self.accept(pub)
        with self.assertRaises(ValueError):
            self.accept({**pub, "positions": {"buidl": 12000}})
        with self.assertRaises(ValueError):
            self.accept({**pub, "positions": {"buidl": 3200}})
        self.assertEqual(len(history(self.conn, self.related)), 2)

    def test_complete_tracked_can_close_an_omitted_position(self):
        pub = publication("2026-12-09")
        pub["coverage"] = "complete_tracked"
        del pub["positions"]["benji"]
        self.accept(pub)
        history_rows = history(self.conn, self.related)
        latest, previous = (r["result"]["portfolio_positions"] for r in history_rows)
        self.assertEqual([r["underlying"] for r in latest], ["buidl"])
        self.assertEqual([r["underlying"] for r in previous], ["benji", "buidl"])

    def test_same_cutoff_explicit_correction_preserves_original(self):
        december = publication("2026-12-09")
        old = self.accept(december)["publication"]
        corrected = {**december, "supersedes": old, "positions": {**december["positions"], "buidl": 3300}}
        result = self.accept(corrected)
        self.assertEqual(result["revised"], [self.related])
        self.assertEqual(len(history(self.conn, self.unrelated)), 1)
        versions = history(self.conn, self.related)
        self.assertEqual([next(p["weight_bps"] for p in v["result"]["portfolio_positions"]
                               if p["underlying"] == "buidl") for v in versions], [3300, 3341, 3170])
        links = read(self.conn, "MATCH (:PortfolioPublication {id:$id})-[:SUPERSEDES]->(p) RETURN p.id AS id",
                     id=result["publication"])
        self.assertEqual(links, [{"id": old}])
        self.assertTrue(self.accept(corrected)["replayed"])
        with self.assertRaises(ValueError):
            self.accept({**corrected, "positions": {"buidl": 3310}})
