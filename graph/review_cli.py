"""Operate a review workspace from the command line."""
import argparse
import json
from pathlib import Path

import relate
from fee_watch import update_fee
from candidates import stage, decide

from review import WORKSPACE, apply_on, curated_publications, history, initialize, list_audits, record, transaction


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("--first-snapshot", action="store_true")
    save = commands.add_parser("record")
    for name in ("origin", "target", "persona"):
        save.add_argument(name)
    intake = commands.add_parser("ingest")
    intake.add_argument("publication", type=Path)
    replay = commands.add_parser("ingest-curated")
    replay.add_argument("fund")
    replay.add_argument("as_of")
    fee = commands.add_parser("publish-fee")
    for field in ("fund", "scope", "rate", "as_of", "source"):
        fee.add_argument(field)
    table = commands.add_parser("stage-table")
    table.add_argument("csv", type=Path)
    table.add_argument("--source", required=True)
    table.add_argument("--coverage", choices=["partial", "complete_tracked"], default="partial")
    decision = commands.add_parser("decide")
    decision.add_argument("candidate")
    decision.add_argument("decision", choices=["accept", "reject"])
    decision.add_argument("--reviewer", required=True)
    decision.add_argument("--reason", required=True)
    decision.add_argument("--supersedes")
    show = commands.add_parser("history")
    show.add_argument("id")
    commands.add_parser("list")
    args = parser.parse_args()
    if args.command == "init":
        initialize(args.workspace, bootstrap_latest=not args.first_snapshot)
        result = {"workspace": str(args.workspace)}
    elif args.command in ("history", "list"):
        with relate.connect(str(args.workspace), read_only=True) as conn:
            result = history(conn, args.id) if args.command == "history" else list_audits(conn)
    else:
        with relate.connect(str(args.workspace)) as conn:
            with transaction(conn):
                if args.command == "publish-fee":
                    result = update_fee(conn, args.fund, args.scope, args.rate, args.as_of, args.source)
                elif args.command == "stage-table":
                    result = stage(conn, args.csv.read_bytes().decode("utf-8-sig"), args.source, args.coverage)
                elif args.command == "decide":
                    result = decide(conn, args.candidate, args.decision == "accept", args.reviewer,
                                    args.reason, args.supersedes)
                elif args.command == "ingest":
                    publication = json.loads(args.publication.read_text(encoding="utf-8"))
                    result = apply_on(conn, publication)
                elif args.command == "ingest-curated":
                    candidates = [pub for pub in curated_publications()
                                  if (pub["fund"], pub["as_of"]) == (args.fund, args.as_of)]
                    if len(candidates) != 1:
                        raise ValueError("Expected exactly one curated publication for fund and date.")
                    result = apply_on(conn, candidates[0])
                else:
                    key, changed = record(conn, args.origin, args.target, args.persona)
                    result = {"id": key, "changed": changed}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc))
