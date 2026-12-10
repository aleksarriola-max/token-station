"""Auditor: finds what the graph does not know. Pure Cypher + code, no LLM.

A gap is a (fund, provider role) pair that has no edge, or only an edge that is not confirmed. Each gap is the agent's work order.
"""
from __future__ import annotations
import os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from crew.memory import ROLE, read

MAX_ATTEMPTS = 3


def gaps(g, evs: list[dict] | None = None) -> list[dict]:
    evs = evs if evs is not None else read()
    funds = g.execute("MATCH (f:Fund) RETURN f.id AS id, f.name AS name, f.ticker AS ticker, f.issuer_text AS issuer ORDER BY f.id").data
    decided = {e["proposal"] for e in evs if e["type"] == "decision"}
    pending = {(e["fund"], e["field"]) for e in evs if e["type"] == "proposal" and e["id"] not in decided and e["state"] == "pending"}
    attempts: dict[tuple, int] = {}
    for e in evs:
        if e["type"] == "proposal":
            attempts[(e["fund"], e["field"])] = attempts.get((e["fund"], e["field"]), 0) + 1
    out = []
    for f in funds:
        for field, (label, rel) in ROLE.items():
            rows = g.execute(f"MATCH (f:Fund {{id:$f}})-[e:{rel}]->(x:{label}) RETURN x.name AS name, e.status AS status", {"f": f["id"]}).data
            if any(r["status"] == "confirmed" for r in rows):
                continue
            key = (f["id"], field)
            if key in pending or attempts.get(key, 0) >= MAX_ATTEMPTS:
                continue
            out.append({"fund": f["id"], "fund_name": f["name"], "ticker": f["ticker"], "issuer": f["issuer"], "field": field,
                        "kind": "unconfirmed" if rows else "missing", "on_record": rows, "attempts": attempts.get(key, 0)})
    return out
