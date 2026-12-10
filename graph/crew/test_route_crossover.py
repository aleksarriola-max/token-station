"""Check the crossover from unaggregated source records and verify missing-input behavior."""
from contextlib import closing
from fractions import Fraction
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import relate

from graph.crew.route_crossover import ROOT, SNAPSHOT, WITHDRAWALS, calculate, demo, price


class RouteCrossoverTest(unittest.TestCase):
    def test_sourced_boundary_and_reopened_claim(self):
        raw = json.loads(SNAPSHOT.read_text())["rows"]
        [apy] = [Fraction(str(row["value"])) / 100 for row in raw
                 if (row["product_id"], row["metric"]) == ("ustb", "apy_defillama")]
        with closing(sqlite3.connect(":memory:")) as db:
            for path in sorted((ROOT / "switcher/migrations").glob("*.sql")):
                db.executescript(path.read_text())
            [(values,)] = db.execute(
                "SELECT data FROM curated_records WHERE record_type='venue_fee' AND key='kraken_pro_tier1'"
            )
        fees = json.loads(values)
        ach_fee, wire_fee = (Fraction(fees[k]) for k in ("ach_withdrawal", "wire_withdrawal"))
        daily = Fraction(50_000, 365) * apy
        expected_boundary = (wire_fee - ach_fee) / daily
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            result = demo(directory)
            self.assertEqual(Fraction(result["tie_at_ach_calendar_days_exact"]), expected_boundary)
            for name, days, winner in (("before", 0, "ACH"), ("at_tie", expected_boundary, "tie"),
                                       ("after", 1, "FedWire")):
                with self.subTest(name=name):
                    scenario = result[name]
                    self.assertEqual(scenario["modeled_cost_usd_exact"],
                                     {"ACH": str(ach_fee + days * daily), "FedWire": str(wire_fee)})
                    self.assertEqual(scenario["modeled_lower_cost"], winner)
                    self.assertEqual(scenario["all_in_lower_cost"], "unknown")
                    self.assertEqual(scenario["all_in_cost_usd"], {"ACH": None, "FedWire": None})
            self.assertEqual(result["missing_ach_time"]["modeled_lower_cost"], "unknown")
            self.assertEqual(result["missing_ach_time"]["modeled_cost_usd_exact"]["ACH"], None)
            data = json.loads((directory / "switch-crossover.json").read_text())
            with closing(relate.Database(str(directory / "switch-crossover.rl"), read_only=True)) as g:
                sources = g.execute(
                    "MATCH (c:Claim {id:$id})-[u:USED]->(s:Source) "
                    "WHERE u.asOf=s.date RETURN s.url AS url,s.date AS date", {"id": data["claim"]},
                ).data
                self.assertCountEqual(sources, [
                    {"url": fees["bank_withdrawal_source_url"], "date": "2026-12-08"},
                    {"url": "https://yields.llama.fi/pools", "date": "2026-12-09"},
                ])

    def test_missing_fee_or_yield_produces_no_boundary_or_winner(self):
        terms = json.loads(WITHDRAWALS.read_text())
        rails = terms["rails"]
        rails["FedWire"]["fee_usd"] = None
        partial = calculate(terms, {"value": "3.93"})
        self.assertIsNone(partial["tie_at_ach_calendar_days_exact"])
        self.assertEqual(partial["before"]["modeled_lower_cost"], "unknown")
        self.assertEqual(partial["after"]["modeled_cost_usd_exact"], {"ACH": "393/73", "FedWire": None})
        unknown = price(rails, None, Fraction(1), Fraction(0))
        self.assertEqual(unknown["modeled_cost_usd_exact"], {"ACH": None, "FedWire": None})
        self.assertEqual(unknown["modeled_lower_cost"], "unknown")
