from test_review import ReviewTest, publication
from review import list_audits, set_limit, transaction


class ExposureTest(ReviewTest):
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
