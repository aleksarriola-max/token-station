"""Deterministic scale probe for Relate custody paths; synthetic data stays in memory."""
import argparse
from hashlib import sha256
import json
import platform
from statistics import median, quantiles
from time import perf_counter

import relate

from dependencies import custody_scenario


def benchmark(width, repeats):
    with relate.connect(":memory:") as conn:
        started = perf_counter()
        conn.execute(
            "CREATE (hub:Fund {id:'hub'})-[:CUSTODIED_BY "
            "{status:'confirmed', source:'synthetic', asOf:'2026-01-01'}]->(:Custodian {name:'Fixture'})"
        )
        conn.autocommit = False
        try:
            conn.executemany(
                "MATCH (hub:Fund {id:'hub'}) "
                "CREATE (:Fund {id:$outer})-[:INVESTS_IN {status:'confirmed', source:'synthetic', asOf:'2026-01-01'}]"
                "->(:Fund {id:$inner})-[:INVESTS_IN {status:'confirmed', source:'synthetic', asOf:'2026-01-01'}]->(hub)",
                [{"inner": f"inner-{i}", "outer": f"outer-{i}"} for i in range(width)],
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.autocommit = True
        load_ms = (perf_counter() - started) * 1000
        expected = {"hub"} | {f"{layer}-{i}" for layer in ("inner", "outer") for i in range(width)}
        timings = []
        for i in range(repeats + 1):
            started = perf_counter()
            result = custody_scenario(conn, "Fixture")
            elapsed = (perf_counter() - started) * 1000
            seen = {row["fund"] for row in result["paths"] if row["confidence"] == "confirmed"}
            if seen != expected or len(result["paths"]) != len(expected):
                raise AssertionError("Traversal disagrees with fixture topology")
            if i:
                timings.append(elapsed)
        fingerprint = sha256(json.dumps(result, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        direct = custody_scenario(conn, "Fixture", indirect=False)
        if [row["fund"] for row in direct["paths"]] != ["hub"]:
            raise AssertionError("Direct-only baseline disagrees with fixture topology")
        return {"engine": relate.__version__, "synthetic": True, "fund_count": len(expected),
                "result_sha256": fingerprint, "direct_only": 1, "with_lookthrough": len(seen), "measured_runs": repeats,
                "load_ms": round(load_ms, 2), "median_ms": round(median(timings), 2),
                "p95_ms": round(quantiles(timings, n=20, method="inclusive")[18], 2),
                "samples_ms": [round(sample, 2) for sample in timings]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--width", type=int, default=500)
    size.add_argument("--widths", type=int, nargs="+", help="Measure several synthetic graph sizes")
    parser.add_argument("--runs", type=int, default=20)
    args = parser.parse_args()
    widths = args.widths or [args.width]
    if any(width < 1 for width in widths) or args.runs < 2:
        parser.error("width must be positive and runs must be at least two")
    if args.widths:
        report = {"engine": relate.__version__, "python": platform.python_version(),
                  "platform": platform.system(), "architecture": platform.machine(),
                  "workloads": [{"width": width, **benchmark(width, args.runs)} for width in widths]}
    else:
        report = benchmark(args.width, args.runs)
    print(json.dumps(report, indent=2))
