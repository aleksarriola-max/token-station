"""Fund dependency traversal and custody stress scenarios on Relate."""
import argparse
import json
from datetime import date
from pathlib import Path

import relate
from queries import DB_PATH

LINKS = Path(__file__).resolve().parents[1] / "data" / "curated" / "fund-links.json"
DIRECT = """
MATCH (f:Fund)-[c:CUSTODIED_BY]->(p:Custodian)
WHERE p.name = $provider AND (c.asOf IS NULL OR c.asOf <= $as_of)
RETURN f.id AS fund, [f.id] AS funds, [] AS holdings, properties(c) AS custody
"""
INDIRECT = """
MATCH path = (f:Fund)-[:INVESTS_IN*1..4]->(u:Fund)-[c:CUSTODIED_BY]->(p:Custodian)
WHERE p.name = $provider AND (c.asOf IS NULL OR c.asOf <= $as_of)
  AND all(r IN relationships(path) WHERE type(r) <> 'INVESTS_IN' OR
          ((r.asOf IS NULL OR r.asOf <= $as_of) AND (r.validUntil IS NULL OR $as_of < r.validUntil)))
RETURN f.id AS fund, [n IN nodes(path) WHERE n.id IS NOT NULL | n.id] AS funds,
       [r IN relationships(path) WHERE type(r) = 'INVESTS_IN' | properties(r)] AS holdings,
       properties(last(relationships(path))) AS custody
"""


def add_fund_links(conn):
    with LINKS.open(encoding="utf-8") as data:
        positions = json.load(data)["positions"]
    snapshot_dates = {}
    for position in positions:
        snapshot_dates.setdefault(position["origin"], set()).add(position["as_of"])
    next_dates = {}
    for origin, dates in snapshot_dates.items():
        ordered = sorted(dates)
        next_dates[origin] = dict(zip(ordered, ordered[1:]))
    conn.autocommit = False
    try:
        for position in positions:
            result = conn.execute(
                "MATCH (f:Fund {id:$origin}), (u:Fund {id:$underlying}) "
                "MERGE (s:Source {url:$source, date:$as_of}) SET s.publisher='ondo.finance' "
                "MERGE (f)-[r:INVESTS_IN {asOf:$as_of, source:$source}]->(u) "
                "SET r.status='confirmed', r.weightBps=$weight_bps, r.validUntil=$valid_until "
                "MERGE (f)-[:HAS_FACT {field:'underlying_positions', status:'confirmed', asOf:$as_of}]->(s) "
                "RETURN f.id",
                {**position, "valid_until": next_dates[position["origin"]].get(position["as_of"])},
            ).fetchall()
            if len(result) != 1:
                raise ValueError(f"Expected one pair for {position['origin']} → {position['underlying']}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True


def _complete(edge):
    return edge.get("status") == "confirmed" and edge.get("source") and edge.get("asOf")


def custody_scenario(conn, provider, *, indirect=True, as_of=None):
    """Find dated paths to a provider. Path presence establishes dependency evidence only."""
    cutoff = date.fromisoformat(as_of).isoformat() if as_of else "9999-12-31"
    params = {"provider": provider, "as_of": cutoff}
    direct = conn.execute(DIRECT, params).fetchall()
    nested = conn.execute(INDIRECT, params).fetchall() if indirect else []
    evidence = []
    for row in direct + nested:
        path = row.to_dict()
        # Repeated fund IDs describe a loop, rather than a new exposure path.
        if len(set(path["funds"])) != len(path["funds"]):
            continue
        path["confidence"] = ("confirmed" if all(map(_complete, [*path["holdings"], path["custody"]]))
                              else "unconfirmed")
        evidence.append(path)
    evidence.sort(key=lambda p: (p["fund"], len(p["funds"]), p["funds"], json.dumps(p, sort_keys=True)))
    universe = {row["fund"] for row in conn.execute("MATCH (f:Fund) RETURN f.id AS fund").fetchall()}
    found = {p["fund"] for p in evidence}
    return {"provider": provider, "as_of": as_of, "max_fund_hops": 4 if indirect else 0, "paths": evidence,
            "funds_without_documented_path": sorted(universe - found)}


def compare_custody(conn, origin, target, providers):
    results = []
    for provider in sorted(set(providers)):
        paths = custody_scenario(conn, provider)["paths"]
        related = [p for p in paths if p["fund"] in (origin, target)]
        confirmed = {p["fund"] for p in related if p["confidence"] == "confirmed"}
        if not related:
            continue
        results.append({
            "provider": provider,
            "status": "retained" if {origin, target} <= confirmed else "unresolved",
            "paths": related,
        })
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider")
    parser.add_argument("--database", default=DB_PATH)
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--direct-only", action="store_true")
    args = parser.parse_args()
    with relate.connect(args.database, read_only=True) as connection:
        print(json.dumps(custody_scenario(connection, args.provider, indirect=not args.direct_only,
                                          as_of=args.as_of.isoformat() if args.as_of else None), indent=2))
