"""Joint acceptance run. All proposed changes are synthetic and use a temporary store."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import relate
from candidates import decide, pending, stage
from review import history, initialize, read, record, transaction

HEADER = "fund,as_of,underlying,weight_percent\n"


def evaluate(conn):
    with transaction(conn):
        target, _ = record(conn, "buidl", "ousg", "us_qualified_purchaser")
        control, _ = record(conn, "buidl", "ustb", "us_qualified_purchaser")
    events = []
    for label, day, rows, approve in [
        ("correction", "2026-12-09", [("buidl", "33.00"), ("benji", "8.80")], True),
        ("duplicate", "2026-12-09", [("buidl", "33.00"), ("benji", "8.80")], True),
        ("disputed", "2026-12-09", [("buidl", "91.00")], False),
        ("partial", "2026-12-10", [("buidl", "32.00")], True),
    ]:
        table = HEADER + "".join(f"ousg,{day},{fund},{weight}\n" for fund, weight in rows)
        source = "https://example.org/" + ("alternate" if label == "disputed" else "issuer")
        with transaction(conn):
            before = history(conn, target)
            candidate = stage(conn, table, source)
            if label == "duplicate":
                assert candidate["status"] == "accepted"
                assert history(conn, target) == before
                events.append({"case": label, "revisions": 0})
                continue
            item = next(c for c in pending(conn) if c["id"] == candidate["id"])
            prior = item["prior"]["id"] if item["prior"] else None
            action = decide(conn, item["id"], approve, "fixture reviewer", "Controlled acceptance scenario", prior)
            if not approve:
                assert prior and action["status"] == "rejected" and history(conn, target) == before
                events.append({"case": label, "revisions": 0})
                continue
            result = action["result"]
            assert result["evaluated"] == result["revised"] == [target]
            links = read(conn, """
                MATCH (:PortfolioPublication {id:$id})-[:VERIFIED_FROM]->(c)-[:EXTRACTED]->(r)
                RETURN c.document AS document, r.line AS line, r.instrument AS instrument ORDER BY line
                """, id=result["publication"])
            assert len(links) == len(rows)
            for link, (fund, weight) in zip(links, rows):
                assert link["instrument"] == fund
                assert link["document"].splitlines()[link["line"]-1] == f"ousg,{day},{fund},{weight}"
            events.append({"case": label, "revisions": 1, "rows_traced": len(links)})
    latest = history(conn, target)[0]["result"]["portfolio_positions"]
    assert next(r for r in latest if r["underlying"] == "benji")["weight_bps"] == 880
    assert len(history(conn, control)) == 1
    return {"cases": events, "expected_reaudits": 2, "actual_reaudits": len(history(conn, target)) - 1,
            "unrelated_reaudits": len(history(conn, control)) - 1,
            "accepted_rows_traced": sum(event.get("rows_traced", 0) for event in events)}


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "acceptance.rl"
        initialize(path)
        with relate.connect(str(path)) as conn:
            print(json.dumps(evaluate(conn), indent=2))
