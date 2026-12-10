import unittest
from agent import render_ranked


class EvidenceRankingTest(unittest.TestCase):
    def test_reordering_preserves_complete_claims(self):
        lines = ["Fees", "- A: 2% in May", "- B: 3% in June"]
        self.assertEqual(render_ranked(lines, [1, 2], [1, 0], ["Estimated."]),
                         "Fees\n- B: 3% in June\n- A: 2% in May\nWhat I can't tell you: Estimated.")

    def test_invalid_rankings_fall_back(self):
        for order in ([1, 1], [0], [False, True], [2, 0], ["B: 2%", 0], {}):
            self.assertIsNone(render_ranked(["A", "B"], [0, 1], order, []))
