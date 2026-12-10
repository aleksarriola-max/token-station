"""Validate primary-source parsing without network or credentials."""
from pathlib import Path
import json
import unittest

from graph.crew.live_evidence import fetch_report, parse_report

DATA = Path(__file__).resolve().parents[2] / "data/research"


class LiveEvidenceTest(unittest.TestCase):
    def test_requires_fund_period_opinion_and_signature_on_same_page(self):
        raw = json.loads((DATA / "benji-auditor.json").read_text())
        text = ("Report of Independent Registered Public Accounting Firm\n"
                "We have audited Franklin OnChain U.S. Government Money Fund "
                "as of March 31, 2026.\n"
                f"/s/{raw['value']}\nMay 21, 2026\n")
        record = parse_report(["Contents", text])
        for key in ("fund", "role", "as_of", "value"):
            self.assertEqual(record[key], raw[key])
        for missing in ("We have audited", "March 31, 2026", raw["value"],
                        "Franklin OnChain U.S. Government Money Fund"):
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                parse_report([text.replace(missing, ""), missing])

    def test_wrong_url_is_rejected_before_fetch(self):
        with self.assertRaisesRegex(ValueError, "outside the supported"):
            fetch_report("https://www.franklintempleton.com/")
