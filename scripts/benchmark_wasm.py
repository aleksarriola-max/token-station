"""Executed by benchmark-wasm.mjs inside Pyodide using the browser engine."""
import hashlib
import json
import sys
import types
from statistics import median, quantiles
from time import perf_counter

sys.modules["relate"] = types.ModuleType("relate")
queries = types.ModuleType("queries")
queries.DB_PATH = ""
sys.modules["queries"] = queries
from dependencies import custody_scenario


class Row(dict):
    def to_dict(self):
        return dict(self)


class Rows(list):
    def fetchall(self):
        return self


class Connection:
    def execute(self, statement, params=None):
        response = json.loads(reviewDb.execute(statement, json.dumps(params or {})))
        if response["error"]:
            raise ValueError(response["error"])
        return Rows(Row(row) for row in response["rows"])


conn = Connection()
conn.execute("CREATE (:Fund {id:'hub'})-[:CUSTODIED_BY {status:'confirmed', source:'synthetic', asOf:'2026-01-01'}]->(:Custodian {name:'Fixture'})")
reviewDb.begin()
try:
    for index in range(width):
        conn.execute("""
            MATCH (hub:Fund {id:$hub})
            CREATE (:Fund {id:$outer})-[:INVESTS_IN {status:'confirmed', source:'synthetic', asOf:'2026-01-01'}]
                ->(:Fund {id:$inner})-[:INVESTS_IN {status:'confirmed', source:'synthetic', asOf:'2026-01-01'}]->(hub)
            """, {"hub": "hub", "inner": f"inner-{index}", "outer": f"outer-{index}"})
    reviewDb.commit()
except Exception:
    reviewDb.rollback()
    raise
expected = {"hub"} | {f"{layer}-{i}" for layer in ("inner", "outer") for i in range(width)}
times = []
for run in range(runs + 1):
    start = perf_counter()
    result = custody_scenario(conn, "Fixture")
    elapsed = (perf_counter() - start) * 1000
    found = {row["fund"] for row in result["paths"] if row["confidence"] == "confirmed"}
    if found != expected or len(result["paths"]) != len(expected):
        raise ValueError("Traversal disagrees with fixture topology")
    if run:
        times.append(elapsed)
fingerprint = hashlib.sha256(json.dumps(result, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
json.dumps({"runtime": "Node.js with Relate WASM and Pyodide", "synthetic": True, "fund_count": len(expected),
            "measured_runs": runs, "median_ms": round(median(times), 2),
            "p95_ms": round(quantiles(times, n=20, method="inclusive")[18], 2),
            "result_sha256": fingerprint}, indent=2)
