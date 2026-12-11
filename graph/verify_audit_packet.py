"""Verify a Token Station export checksum and summarize its recorded decision."""
import argparse
import json
from pathlib import Path

from review import digest


def verify(packet):
    payload = packet["payload"]
    if payload["schema"] != 1 or digest(payload) != packet["sha256"]:
        raise ValueError("Audit checksum or schema does not match.")
    audit = payload["audit"]
    revisions = payload["revisions"]
    if not revisions or audit["revisions"] != revisions[0]["sequence"]:
        raise ValueError("Audit header differs from revision history.")
    return {
        "pair": [audit["origin"], audit["target"]],
        "revision": revisions[0]["sequence"],
        "alerts": len(audit.get("alerts", [])),
        "evidence_reviews": len((payload["investigation"] or {}).get("submissions", [])),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(json.loads(args.packet.read_text(encoding="utf-8"))), indent=2))
    except (ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Invalid audit packet: {error}\n")
