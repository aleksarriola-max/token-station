import json
import unittest
from unittest.mock import Mock, mock_open, patch

import relate

from agent import route
from dependencies import add_fund_links, custody_scenario
from queries import DB_PATH
from switch_audit import audit


class DependencyTest(unittest.TestCase):
    def test_real_indirect_path_is_added_with_dated_position(self):
        with relate.connect(DB_PATH, read_only=True) as conn:
            direct = custody_scenario(conn, "The Bank of New York Mellon", indirect=False)
            nested = custody_scenario(conn, "The Bank of New York Mellon")
            historical = custody_scenario(conn, "The Bank of New York Mellon", as_of="2026-10-05")
        self.assertNotIn("ousg", {p["fund"] for p in direct["paths"]})
        path = next(p for p in nested["paths"] if p["funds"] == ["ousg", "buidl"])
        self.assertEqual(path["holdings"][0]["weightBps"], 3341)
        older = next(p for p in historical["paths"] if p["funds"] == ["ousg", "buidl"])
        self.assertEqual(older["holdings"][0]["weightBps"], 3170)
        self.assertEqual(path["holdings"][0]["asOf"], "2026-12-09")
        self.assertEqual(path["confidence"], "confirmed")
        self.assertEqual(next(p for p in nested["paths"] if p["fund"] == "usyc")["confidence"], "unconfirmed")

    def test_comparison_can_retain_provider_without_a_direct_custodian(self):
        result = audit("buidl", "ousg", "us_qualified_purchaser")
        self.assertEqual(result["custody"]["status"], "unresolved")
        bny = next(p for p in result["lookthrough"] if p["provider"] == "The Bank of New York Mellon")
        self.assertEqual(bny["status"], "retained")

    def test_four_hop_bound_and_cyclic_topology(self):
        with relate.connect(":memory:") as conn:
            conn.execute(
                "CREATE (a:Fund {id:'a'}),(b:Fund {id:'b'}),(c:Fund {id:'c'}),"
                "(d:Fund {id:'d'}),(e:Fund {id:'e'}),(f:Fund {id:'f'}),"
                "(a)-[:INVESTS_IN]->(b),(b)-[:INVESTS_IN]->(c),(c)-[:INVESTS_IN]->(d),"
                "(d)-[:INVESTS_IN]->(e),(e)-[:INVESTS_IN]->(f),(e)-[:INVESTS_IN]->(d),"
                "(f)-[:CUSTODIED_BY {status:'confirmed',source:'fixture',asOf:'2026-01-01'}]->(:Custodian {name:'Fixture'})"
            )
            result = custody_scenario(conn, "Fixture")
        self.assertEqual(result["funds_without_documented_path"], ["a"])
        self.assertEqual({p["fund"] for p in result["paths"]}, set("bcdef"))
        self.assertTrue(all(len(set(p["funds"])) == len(p["funds"]) for p in result["paths"]))
        self.assertEqual(next(p for p in result["paths"] if p["fund"] == "b")["confidence"], "unconfirmed")

    def test_failed_import_rolls_back_earlier_rows(self):
        row = {"origin": "a", "underlying": "b", "as_of": "2026-01-01",
               "source": "https://example.com/fixture", "weight_bps": 100}
        source = json.dumps({"positions": [row, {**row, "underlying": "missing"}]})
        with relate.connect(":memory:") as conn:
            conn.execute("CREATE (:Fund {id:'a'}), (:Fund {id:'b'})")
            with patch("dependencies.LINKS", Mock(open=mock_open(read_data=source))):
                with self.assertRaises(ValueError):
                    add_fund_links(conn)
            count = conn.execute("MATCH ()-[r:INVESTS_IN]->() RETURN count(r) AS count").fetchone()
            self.assertEqual(count["count"], 0)

    def test_invalid_llm_plans_fall_back_and_advice_is_gated(self):
        with patch("agent._llm_route", return_value={"tool": "exposure"}) as llm:
            self.assertEqual(route("What does BENJI hold?", True),
                             {"tool": "exposure", "fund": "benji"})
            self.assertEqual(route("Should I buy BENJI?", True), {"tool": "out_of_scope"})
            llm.assert_called_once()
