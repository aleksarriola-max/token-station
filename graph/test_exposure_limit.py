from test_review import ReviewTest, publication
from review import evidence_fingerprints, list_audits, set_limit, transaction
from unittest import TestCase


class HistoricalExportTest(TestCase):
    def test_fresh_replay_rejects_a_consistently_altered_baseline(self):
        from replay_switch_audit import run, verify_against_rebuilt_audit
        from review import digest
        from verify_audit_packet import replay_crossings, replay_exposure_events

        packet = run()
        self.assertEqual(verify_against_rebuilt_audit(packet)["alerts"], 1)
        payload = packet["payload"]
        payload["audit"]["alerts"][0]["prior"] = 3100
        baseline, approved = payload["exposure_events"]
        baseline["weight"] = baseline["disclosure"]["positions"]["buidl"] = approved["prior"] = 3100
        holdings = payload["revisions"][-1]["result"]["portfolio_positions"]
        holding = next(item for item in holdings if (item["fund"], item["underlying"]) == ("ousg", "buidl"))
        holding["weight_bps"] = 3100
        edited_revision = payload["revisions"][-1]
        edited_revision["evidence_sha256"] = evidence_fingerprints(edited_revision["result"])
        packet["sha256"] = digest(payload)
        self.assertEqual(replay_crossings(packet)[0]["previous_bps"], 3100)
        self.assertEqual(replay_exposure_events(packet)["crossings"], 1)
        with self.assertRaisesRegex(ValueError, "differs from a fresh Relate replay"):
            verify_against_rebuilt_audit(packet)


class ExposureTest(ReviewTest):
    def test_export_replays_limit_changes_and_detects_missing_alert(self):
        from review import audit_packet, digest
        from verify_audit_packet import replay_exposure_events

        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
        published = publication("2026-12-09")
        self.accept(published)
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3500)
        self.accept(dict(published, as_of="2026-12-10", positions={"benji": 880}))
        self.accept(dict(published, as_of="2026-12-11", positions={"buidl": 3600}))
        packet = audit_packet(self.conn, self.related)
        self.assertEqual(replay_exposure_events(packet), {
            "coverage": "since_first_recorded_limit", "events": 5, "crossings": 1,
        })
        packet["payload"]["audit"]["alerts"] = []
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "alerts differ"):
            replay_exposure_events(packet)
        events = packet["payload"]["exposure_events"]
        del events[1]
        for sequence, event in enumerate(events, 1):
            event["sequence"] = sequence
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "omits a publication"):
            replay_exposure_events(packet)

    def test_crossing_and_replay(self):
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
        self.assertFalse(any(a.get("alerts") for a in list_audits(self.conn)))
        pub = publication("2026-12-09")
        self.accept(pub)
        self.accept(pub)
        cases = {a["id"]: a for a in list_audits(self.conn)}
        alerts = cases[self.related]["alerts"]
        self.assertEqual([(e["prior"], e["weight"], e["maximum"]) for e in alerts], [(3170, 3341, 3200)])
        self.assertFalse(cases[self.unrelated].get("alerts"))
        self.accept(dict(pub, as_of="2026-12-10", positions={"benji":880}))
        case = next(a for a in list_audits(self.conn) if a["id"] == self.related)
        self.assertIsNone(case["weight"])

    def test_read_only_comparison(self):
        from review import compare_destinations
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
        self.accept(publication("2026-12-09"))
        original = list_audits(self.conn)
        result = compare_destinations(self.conn, self.related)
        self.assertEqual(result["maximum"], 3200)
        self.assertEqual(result["persona"], "us_qualified_purchaser")
        rows = {r["target"]: r for r in result["rows"]}
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows["ousg"]["position"]["weight"], 3341)
        self.assertIsNone(rows["ustb"]["position"])
        self.assertEqual(list_audits(self.conn), original)

    def test_investigation_persists_without_modifying_the_audit(self):
        from review import exposure_investigation
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
        before = list_audits(self.conn)
        self.assertFalse(exposure_investigation(self.conn, self.related)["saved"])
        with transaction(self.conn):
            for _ in range(2):
                self.assertTrue(exposure_investigation(self.conn, self.related, save=True)["saved"])
        investigation = exposure_investigation(self.conn, self.related)
        self.assertEqual(investigation["status"], "unverified")
        holdings = next(row for row in investigation["findings"] if row["id"].startswith("superstate-ustb-holdings"))
        self.assertEqual(holdings["reason"], "insufficient_disclosure")
        self.assertIsNone(holdings["weight"])
        self.assertEqual(list_audits(self.conn), before)

    def test_legacy_investigation_can_be_versioned_without_new_evidence(self):
        from review import canonical, digest, exposure_investigation

        legacy = {"status": "unverified", "findings": []}
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
            self.conn.execute("""
                MATCH (a:SwitchAudit {id:$audit})
                CREATE (a)-[:HAS_INVESTIGATION]->(:ExposureInvestigation {id:$key, result:$result})
                """, {"audit": self.related, "key": digest([self.related, "ustb", "buidl"]), "result": canonical(legacy)})
            self.assertTrue(exposure_investigation(self.conn, self.related)["needs_save"])
            current = exposure_investigation(self.conn, self.related, save=True)
            retry = exposure_investigation(self.conn, self.related, save=True)
        self.assertFalse(current["needs_save"])
        self.assertEqual(current["revisions"], [{"sequence": 1, "saved_at": None, "sha256": digest(legacy), "result": legacy}])
        self.assertEqual(retry["revisions"], current["revisions"])

    def test_monitored_disclosure_requires_current_table_and_human_approval(self):
        from candidates import decide, stage_monitored_ustb
        from review import compare_destinations

        observed = {"fund": "ustb", "as_of": "2026-12-10", "source": "https://superstate.com/assets/ustb",
                    "buidl_weight_bps": 1250, "table_sha256": "a" * 64}
        monitor = {"verified": {"evidence": observed}, "attempt": {"status": "checked"}}
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
            with self.assertRaisesRegex(ValueError, "explicitly report"):
                stage_monitored_ustb(self.conn, self.related, "b" * 64, monitor)
            candidate = stage_monitored_ustb(self.conn, self.related, "a" * 64, monitor)
            self.assertEqual(candidate, stage_monitored_ustb(self.conn, self.related, "a" * 64, monitor))
            before = next(row for row in compare_destinations(self.conn, self.related)["rows"] if row["target"] == "ustb")
            self.assertIsNone(before["position"])
            with self.assertRaisesRegex(ValueError, "Confirm the issuer document"):
                decide(self.conn, candidate["id"], True, "QA", "Pending", monitor=monitor)
            with self.assertRaisesRegex(ValueError, "changed or is unavailable"):
                decide(self.conn, candidate["id"], True, "QA", "Stale", source_checked=True)
            decide(self.conn, candidate["id"], True, "QA", "Checked source", source_checked=True, monitor=monitor)
        after = next(row for row in compare_destinations(self.conn, self.related)["rows"] if row["target"] == "ustb")
        self.assertEqual(after["position"]["weight"], 1250)

    def test_live_monitor_evidence_requires_explicit_save_and_preserves_approved_weights(self):
        from review import audit_packet, compare_destinations, digest, exposure_investigation
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from verify_audit_packet import verify_issuer_response

        from scripts.ustb_holdings import extract

        body = b"""<h3 id="holdings">Holdings</h3><p>As of 12/10/2026</p>
        <table><tr><th>Security Name</th><th>Base Value/Cost</th><th>Maturity</th>
        <th>Current Yld</th><th>% of Fund</th></tr>
        <tr><td>BlackRock BUIDL</td><td>$100</td><td>Dec 24</td><td>4%</td><td>12.50%</td></tr></table>"""
        observation = extract(body.decode())
        table_hash = observation["table_sha256"]
        response = Path(self.enterContext(TemporaryDirectory())) / "source.html"
        response.write_bytes(body)

        monitor = {"verified": {"evidence": {"fund": "ustb", "as_of": "2026-12-10",
                    "source": "https://superstate.com/assets/ustb", "buidl_weight_bps": 1250,
                    "table_sha256": table_hash, "capture": {"source": "https://superstate.com/assets/ustb",
                    "body_sha256": sha256(body).hexdigest(), "body_bytes": len(body), "locator": "Holdings",
                    "captured_at": "2026-12-11T00:00:00Z"}}}, "attempt": {"status": "checked"}}
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
            exposure_investigation(self.conn, self.related, save=True)
            preview = exposure_investigation(self.conn, self.related, monitor=monitor)
            self.assertEqual(preview["status"], "supported")
            self.assertTrue(preview["needs_save"])
            self.assertEqual(audit_packet(self.conn, self.related)["payload"]["investigation"]["status"], "unverified")
            saved = exposure_investigation(self.conn, self.related, save=True, monitor=monitor)
            self.assertFalse(saved["needs_save"])
            monitor["verified"]["evidence"]["capture"]["body_sha256"] = "c" * 64
            refreshed = exposure_investigation(self.conn, self.related, save=True, monitor=monitor)
            observed = next(item for item in refreshed["findings"] if item.get("table_sha256"))
            self.assertEqual(observed["issuer_capture"]["body_sha256"], sha256(body).hexdigest())
            self.assertEqual(len(refreshed["revisions"]), 2)
            outage = exposure_investigation(self.conn, self.related, save=True, monitor={"attempt": {"status": "unavailable"}})
        self.assertEqual(outage["status"], "supported")
        self.assertEqual(outage["monitor_status"], "unavailable")
        self.assertEqual([(row["sequence"], row["result"]["status"]) for row in outage["revisions"]],
                         [(1, "unverified"), (2, "supported")])
        from verify_audit_packet import verify
        packet = audit_packet(self.conn, self.related)
        verify(packet)
        reconstructed = verify_issuer_response(packet, response)
        self.assertEqual(reconstructed["body_sha256"], sha256(body).hexdigest())
        self.assertEqual(reconstructed["observations"]["ustb"]["buidl_weight_bps"], 1250)
        from replay_ustb_investigation import rebuild
        from scripts.archive_issuer import write_archive
        capture = observed["issuer_capture"]
        archive = write_archive(observation, body, capture, response.parent)
        rebuilt = rebuild(archive, "us_qualified_purchaser", 3200)["payload"]["investigation"]
        self.assertEqual(rebuilt["findings"], packet["payload"]["investigation"]["findings"])
        self.assertEqual(rebuilt["status"], "supported")
        response.write_bytes(body.replace(b"12.50%", b"13.50%"))
        with self.assertRaisesRegex(ValueError, "Response bytes do not match"):
            verify_issuer_response(packet, response)
        response.write_bytes(body)
        investigation = packet["payload"]["investigation"]
        latest_saved = investigation["revisions"][-1]
        for findings in (investigation["findings"], latest_saved["result"]["findings"]):
            next(item for item in findings if item.get("issuer_capture"))["weight"] = 1350
        latest_saved["sha256"] = digest(latest_saved["result"])
        packet["sha256"] = digest(packet["payload"])
        verify(packet)
        with self.assertRaisesRegex(ValueError, "Extracted holdings differ"):
            verify_issuer_response(packet, response)
        packet["payload"]["investigation"]["revisions"][0]["result"]["status"] = "supported"
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "Investigation revision sequence or fingerprint"):
            verify(packet)
        ustb = next(row for row in compare_destinations(self.conn, self.related)["rows"] if row["target"] == "ustb")
        self.assertIsNone(ustb["position"])

    def test_submitted_disclosure_changes_comparison_only_after_approval(self):
        from candidates import decide, stage_ustb_evidence
        from review import compare_destinations, exposure_investigation
        source = "https://docs.superstate.com/synthetic-test"
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
            proposal = stage_ustb_evidence(self.conn, self.related, "2026-12-09", "12.34", source, "Page 3", "BUIDL 12.34%")
        def position():
            return next(row["position"] for row in compare_destinations(self.conn, self.related)["rows"]
                        if row["target"] == "ustb")
        self.assertIsNone(position())
        with self.assertRaisesRegex(ValueError, "Confirm the issuer document"):
            with transaction(self.conn):
                decide(self.conn, proposal["id"], True, "Fixture reviewer", "Synthetic test disclosure")
        self.assertIsNone(position())
        with transaction(self.conn):
            decide(self.conn, proposal["id"], True, "Fixture reviewer", "Synthetic test disclosure", source_checked=True)
        self.assertEqual(position()["weight"], 1234)
        saved = exposure_investigation(self.conn, self.related)
        self.assertEqual(saved["submissions"][0]["status"], "accepted")
        self.assertEqual(saved["submissions"][0]["excerpt"], "BUIDL 12.34%")
        self.assertTrue(saved["submissions"][0]["source_checked"])
        self.assertIsNotNone(saved["submissions"][0]["decided_at"])

    def test_rejection_keeps_exposure_unknown_and_retry_keeps_decision(self):
        from candidates import decide, stage_ustb_evidence
        from review import compare_destinations, exposure_investigation
        args = (self.related, "2026-12-09", "12.34", "https://docs.superstate.com/synthetic-rejection", "Table 2", "BUIDL 12.34%")
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
            proposal = stage_ustb_evidence(self.conn, *args)
            decide(self.conn, proposal["id"], False, "Fixture reviewer", "Not a holdings disclosure")
            self.assertEqual(stage_ustb_evidence(self.conn, *args)["status"], "rejected")
        ustb = next(row for row in compare_destinations(self.conn, self.related)["rows"] if row["target"] == "ustb")
        self.assertIsNone(ustb["position"])
        self.assertEqual(len(exposure_investigation(self.conn, self.related)["submissions"]), 1)

    def test_investigation_rejects_invalid_evidence_before_creating_candidates(self):
        from candidates import pending, stage_ustb_evidence
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
        base = dict(audit=self.related, date="2026-12-09", percent="12.34",
                    source="https://docs.superstate.com/synthetic-test", locator="Table 2", excerpt="BUIDL 12.34%")
        cases = [
            {"source": "https://example.test/ustb"},
            {"locator": ""},
            {"excerpt": ""},
            {"excerpt": "BENJI 12.34%"},
            {"excerpt": "BUIDL 1.23%"},
            {"date": "2099-01-01"},
            {"percent": "12.345"},
        ]
        for invalid in cases:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                with transaction(self.conn):
                    stage_ustb_evidence(self.conn, **{**base, **invalid})
        self.assertEqual(pending(self.conn), [])

    def test_export_matches_saved_audit_and_detects_alteration(self):
        from review import audit_packet
        from verify_audit_packet import replay_crossings, verify
        with transaction(self.conn):
            set_limit(self.conn, self.related, 3200)
        self.accept(publication("2026-12-09"))
        before = list_audits(self.conn)
        packet = audit_packet(self.conn, self.related)
        self.assertEqual(verify(packet)["alerts"], 1)
        crossing, = replay_crossings(packet)
        self.assertEqual((crossing["previous_bps"], crossing["maximum_bps"], crossing["current_bps"]), (3170, 3200, 3341))
        self.assertEqual(list_audits(self.conn), before)
        packet["payload"]["audit"]["limitBps"] = 3500
        with self.assertRaisesRegex(ValueError, "checksum"):
            verify(packet)
        from review import digest
        packet["payload"]["audit"]["alerts"][0]["weight"] = 3400
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "does not match a recorded publication"):
            verify(packet)
        packet["payload"]["audit"]["alerts"][0].update(weight=3341, prior=3100)
        packet["sha256"] = digest(packet["payload"])
        with self.assertRaisesRegex(ValueError, "differs from the preceding revision"):
            replay_crossings(packet)
