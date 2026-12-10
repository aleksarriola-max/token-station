"""Regression checks for the audit's rebuild, provider, evidence and routing cases."""
from contextlib import closing, redirect_stdout
from datetime import date
from io import StringIO
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import relate

from graph import agent, queries, seed
from graph.crew import benchmark
from graph.crew.auditor import audit
from graph.crew.benchmark_cases import raw_inputs
from graph.crew.benji_release import withdraw_for_demo
from graph.crew.briefer import brief
from graph.crew.common import finish_run, start_run, upsert_finding
from graph.crew.evidence_view import approval_relationships, evidence_view
from graph.crew.research_demo import demo
from graph.crew.researcher import promote, read_evidence, research
from graph.crew.test_common import DATA

DAY = date(2026, 12, 9)
EVIDENCE = read_evidence(DATA / "research")
BENJI = next(row for row in EVIDENCE if row["fund"] == "benji")


class AuditRegressions(unittest.TestCase):
    def test_refresh_keeps_reviewed_bindings_and_operational_history(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "reseed.rl"
            copyfile(DATA / "tokenstation.rl", path)
            with closing(relate.Database(str(path))) as g:
                with redirect_stdout(StringIO()):
                    demo(g, EVIDENCE, root, DAY)
                evidence = evidence_view(g, "benji", root).read_bytes()
                before = g.execute(
                    "MATCH (n)-[r]->(m) WHERE n:Run OR n:Task OR n:Finding OR n:Claim OR n:Proposal "
                    "OR m:Run OR m:Task OR m:Finding OR m:Claim OR m:Proposal "
                    "RETURN n.id AS start,type(r) AS edge,m.id AS end ORDER BY start,edge,end",
                ).data
                g.execute("MATCH (f:Fund {id:'buidl'}) SET f.aum_usd=-1")
            with patch.object(seed, "OUT", str(path)), redirect_stdout(StringIO()):
                seed.main()
            with closing(relate.Database(str(path), read_only=True)) as g:
                self.assertEqual(evidence_view(g, "benji", root / "reopened").read_bytes(), evidence)
                after = g.execute(
                    "MATCH (n)-[r]->(m) WHERE n:Run OR n:Task OR n:Finding OR n:Claim OR n:Proposal "
                    "OR m:Run OR m:Task OR m:Finding OR m:Claim OR m:Proposal "
                    "RETURN n.id AS start,type(r) AS edge,m.id AS end ORDER BY start,edge,end",
                ).data
                self.assertEqual(after, before)
                [raw] = [r for r in json.loads((DATA / "snapshots/2026-12-09-metrics.json").read_text())["rows"]
                         if (r["product_id"], r["metric"]) == ("buidl", "aum_usd")]
                self.assertEqual(g.execute("MATCH (f:Fund {id:'buidl'}) RETURN f.aum_usd AS aum").data,
                                 [{"aum": raw["value"]}])

    def test_failed_reseed_leaves_original_bytes(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "reseed.rl"
            copyfile(DATA / "tokenstation.rl", path)
            original = path.read_bytes()
            with patch.object(seed, "OUT", str(path)), patch.object(seed, "build", side_effect=ValueError("bad input")):
                with self.assertRaisesRegex(ValueError, "bad input"):
                    seed.main()
            self.assertEqual(path.read_bytes(), original)

    def test_current_provider_and_offline_routing(self):
        root = DATA.parent
        task = {"kind": "provider", "fund": "buidl", "role": "auditor"}
        expected = benchmark.flat(task, raw_inputs(root))
        with closing(relate.Database(str(DATA / "tokenstation.rl"), read_only=True)) as g:
            observed = benchmark.cypher(g, task)
            self.assertEqual(observed["evidence"], expected["evidence"])
            self.assertEqual(observed["reason"], expected["reason"])
            assertions = queries.q_provider_facts(g, "auditor", fund="buidl")
            self.assertEqual([row["status"] for row in assertions], ["unconfirmed", "confirmed"])
            self.assertTrue(assertions[1]["periodOnly"])
        current = agent.answer("Who currently audits BUIDL?", offline=True)
        self.assertTrue(current["abstained"])
        self.assertIn("current auditor: unknown", current["answer"])
        self.assertIn(assertions[0]["url"], current["answer"])
        custody = agent.answer("Who is the custodian of OUSG?", offline=True)
        self.assertEqual(custody["plan"]["tool"], "provider")
        self.assertTrue(custody["abstained"])
        self.assertIn("OUSG current custodian: unknown", custody["answer"])
        change = agent.answer("How has BUIDL AUM changed since yesterday?", offline=True)
        self.assertEqual(change["plan"]["tool"], "change")
        self.assertTrue(change["abstained"])
        self.assertIn("today and yesterday", change["answer"])

    def test_review_retry_and_explicit_reapproval(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "audit.rl"
            copyfile(DATA / "tokenstation.rl", path)
            with closing(relate.Database(str(path))) as g:
                audit(g, DAY)
                first = research(g, "benji", "auditor", EVIDENCE)
                with redirect_stdout(StringIO()):
                    demo(g, EVIDENCE, root, DAY)
                proof = approval_relationships(g, "benji", "auditor", first)
                self.assertEqual(proof.count('data-edge="PRODUCED_BY"'), 2)
                self.assertIn(BENJI["value"], proof)
                impact = json.loads((root / "impact.json").read_text())
                withdraw_for_demo(g, BENJI, impact, DAY)
                with self.assertRaisesRegex(ValueError, "no longer has an open task"):
                    promote(g, first, EVIDENCE, approved=True)
                reviewed_again = research(g, "benji", "auditor", EVIDENCE)
                self.assertNotEqual(first, reviewed_again)
                self.assertTrue(promote(g, reviewed_again, EVIDENCE, approved=True))
                self.assertFalse(promote(g, reviewed_again, EVIDENCE, approved=True))
                self.assertEqual(g.execute(
                    "MATCH (:Fund {id:'benji'})-[r:AUDITED_BY]->(:Auditor {name:$name}) RETURN count(r) AS n",
                    {"name": BENJI["value"]},
                ).data, [{"n": 1}])
                self.assertEqual(g.execute(
                    "MATCH (p:Proposal {id:$id}) RETURN p.status AS status", {"id": first},
                ).data, [{"status": "withdrawn"}])

    def test_new_brief_excludes_superseded_dated_sources(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "audit.rl"
            copyfile(DATA / "tokenstation.rl", path)
            with closing(relate.Database(str(path))) as g:
                sourced = [BENJI, next(row for row in EVIDENCE if row["fund"] == "ousg")]
                histories = []
                for doc in sourced:
                    g.execute("MERGE (:Source {url:$url,date:$as_of})", doc)
                    run = start_run(g, "Fixture")
                    finding = upsert_finding(g, run, "orphan", ("Fund", "benji"), "Fixture",
                                             "medium", [(doc["url"], doc["as_of"])], field="fixture")
                    finish_run(g, run)
                    brief(g, root, DAY)
                    histories.append(finding)
                self.assertEqual(histories[0], histories[1])
                expected = [{"url": r["url"], "date": r["as_of"]} for r in sourced]
                receipts = g.execute(
                    "MATCH (b:Claim {kind:'brief'})-[:ABOUT]->(:Finding {id:$id}) "
                    "MATCH (b)-[:USED]->(s:Source) WHERE s.url IN $urls "
                    "RETURN s.url AS url,s.date AS date ORDER BY b.computedAt",
                    {"id": histories[0], "urls": [row["url"] for row in sourced]},
                ).data
                self.assertEqual(receipts, expected)
                self.assertCountEqual(g.execute(
                    "MATCH (:Finding {id:$id})-[u:USED]->(s:Source) "
                    "RETURN s.url AS url,u.current AS current", {"id": histories[0]},
                ).data, [{"url": sourced[0]["url"], "current": False},
                          {"url": sourced[1]["url"], "current": True}])
