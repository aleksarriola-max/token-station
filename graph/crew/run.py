"""Run the Token Station crew against the same persistent Relate file."""
import argparse
from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import relate

from graph.crew.auditor import audit
from graph.crew.briefer import brief
from graph.crew.common import timestamp
from graph.crew.ingestor import ingest
from graph.crew.scenario import propose, scenario
from graph.crew.sweeper import sweep

DEFAULT_SHOCKS = (
    {"node": "Custodian:The Bank of New York Mellon", "kind": "outage", "severity": "high"},
    {"node": "Credit Agricole CIB SA", "kind": "downgrade", "severity": "medium"},
    {"node": "Ethereum", "kind": "congestion", "severity": "medium"},
)


def run_all(g, reports: Path, day: date, *, offline: bool) -> Path:
    ingest(g, ROOT / "data" / "snapshots")
    audit(g, day)
    sweep(g)
    for shock in DEFAULT_SHOCKS:
        scenario(g, shock)
    return brief(g, reports, day, offline=offline)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["all", "scenario"])
    parser.add_argument("--database", type=Path, default=ROOT / "data/tokenstation.rl")
    parser.add_argument("--reports", type=Path, default=ROOT / "reports")
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument("--offline", action="store_true")
    shock = parser.add_mutually_exclusive_group()
    shock.add_argument("--shock-json")
    shock.add_argument("--question")
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("database is missing; run graph/seed.py first")
    if args.command == "scenario" and not (args.shock_json or args.question):
        parser.error("scenario requires --shock-json or --question")
    if args.question and args.offline:
        parser.error("free-text shocks require an API key; use --shock-json offline")
    import json
    from graph.agent import MODEL

    g = relate.Database(str(args.database))
    started = timestamp()
    try:
        if args.command == "all":
            path = run_all(g, args.reports, args.as_of, offline=args.offline)
            print(f"Report: {path}")
        else:
            spec = propose(args.question) if args.question else json.loads(args.shock_json)
            print(scenario(g, spec, model=MODEL if args.question else "offline")["id"])
    except (ValueError, KeyError) as error:
        print(f"Crew stopped: {error}", file=sys.stderr)
        return 1
    finally:
        rows = g.execute(
            "MATCH (r:Run) WHERE r.startedAt >= $started "
            "RETURN r.agent AS agent, r.outcome AS outcome, r.id AS id ORDER BY r.startedAt",
            {"started": started},
        ).data
        if rows:
            print(f"{'Agent':<12} {'Outcome':<10} Run")
            for row in rows:
                print(f"{row['agent']:<12} {row['outcome']:<10} {row['id']}")
        g.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
