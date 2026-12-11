"""Produce and verify the historical OUSG limit-crossing audit offline."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import relate

from review import apply_on, audit_packet, curated_publications, history, initialize, record, set_limit, transaction
from verify_audit_packet import replay_crossings, replay_exposure_events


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(run(), indent=2) + "\n", encoding="utf-8")
