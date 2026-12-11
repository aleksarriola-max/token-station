"""Produce and verify the historical OUSG limit-crossing audit offline."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import relate

from review import apply_on, audit_packet, curated_publications, history, initialize, record, set_limit, transaction
from verify_audit_packet import replay_crossings, replay_exposure_events, verify


def run():
    publication = next(item for item in curated_publications()
                       if (item["fund"], item["as_of"]) == ("ousg", "2026-12-09"))
    with TemporaryDirectory() as directory:
        path = Path(directory) / "switch-audit.rl"
        initialize(path, bootstrap_latest=False)
        with relate.connect(str(path)) as conn, transaction(conn):
            watched, _ = record(conn, "buidl", "ousg", "us_qualified_purchaser")
            unrelated, _ = record(conn, "benji", "ustb", "us_qualified_purchaser")
            set_limit(conn, watched, 3200)
            outcome = apply_on(conn, publication)
            retry = apply_on(conn, publication)
            if outcome["revised"] != [watched] or not retry["replayed"] or len(history(conn, unrelated)) != 1:
                raise ValueError("Relate did not isolate the historical update to the watched audit.")
            packet = audit_packet(conn, watched)
    crossings = replay_crossings(packet)
    coverage = replay_exposure_events(packet)
    expected = (3170, 3200, 3341)
    observed = [(row["previous_bps"], row["maximum_bps"], row["current_bps"]) for row in crossings]
    if observed != [expected] or coverage["events"] != 2 or coverage["crossings"] != 1:
        raise ValueError("Exported evidence did not reproduce the historical crossing.")
    return packet


def verify_against_rebuilt_audit(packet):
    summary = verify(packet)
    replay_exposure_events(packet)
    expected = run()["payload"]
    supplied = packet["payload"]

    def states(revisions):
        return [{field: value for field, value in revision.items() if field not in {"recorded_at", "rules_sha256", "evidence_sha256", "issuer_capture"}}
                for revision in revisions]

    if (supplied["audit"] != expected["audit"] or supplied["exposure_events"] != expected["exposure_events"] or
            states(supplied["revisions"]) != states(expected["revisions"])):
        raise ValueError("Export differs from a fresh Relate replay of the committed OUSG observations.")
    expected_rules = {revision["sequence"]: revision["rules_sha256"] for revision in expected["revisions"]}
    for revision in supplied["revisions"]:
        rules = revision.get("rules_sha256")
        if rules is not None and rules != expected_rules[revision["sequence"]]:
            raise ValueError("Rules fingerprint differs. Replay using the checkout that produced the audit.")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("--verify", action="store_true", help="Compare an existing export with an independent replay")
    args = parser.parse_args()
    if args.verify:
        try:
            print(json.dumps(verify_against_rebuilt_audit(json.loads(args.packet.read_text(encoding="utf-8"))), indent=2))
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.exit(1, f"Historical audit verification failed: {error}\n")
    else:
        args.packet.parent.mkdir(parents=True, exist_ok=True)
        args.packet.write_text(json.dumps(run(), indent=2) + "\n", encoding="utf-8")
