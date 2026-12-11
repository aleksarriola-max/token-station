"""Rebuild a USTB/BUIDL evidence investigation from a versioned Superstate capture."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

import relate

from review import (audit_packet, exposure_investigation, initialize, record, set_limit,
                    transaction, validate_issuer_capture)
from switch_audit import PERSONAS
from verify_audit_packet import verify

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.ustb_holdings import extract


def rebuild(path, persona, limit_bps):
    with ZipFile(path) as archive:
        with archive.open("response.html") as source:
            body = source.read(8_000_001)
        with archive.open("observation.json") as source:
            manifest = json.loads(source.read(64_001))
    if len(body) > 8_000_000 or manifest["schema"] != 1 or manifest["fund"] != "ustb":
        raise ValueError("Expected a version 1 Superstate archive within the capture limit.")
    capture = manifest["capture"]
    if (capture["body_sha256"], capture["body_bytes"]) != (sha256(body).hexdigest(), len(body)):
        raise ValueError("Superstate archive bytes do not match the manifest.")
    observation = extract(body.decode("utf-8"))
    if observation != manifest["observation"]:
        raise ValueError("Superstate holdings extracted from the archive differ from the manifest.")
    validate_issuer_capture(capture, observation)

    monitor = {"verified": {"evidence": {**observation, "capture": capture},
                            "checked_at": capture["captured_at"]},
               "attempt": {"status": "checked", "at": capture["captured_at"]}}
    with TemporaryDirectory() as directory:
        store = Path(directory) / "ustb-replay.rl"
        initialize(store)
        with relate.connect(str(store)) as conn, transaction(conn):
            key, _ = record(conn, "buidl", "ousg", persona)
            set_limit(conn, key, limit_bps)
            exposure_investigation(conn, key, save=True, monitor=monitor)
            packet = audit_packet(conn, key)
    verify(packet)
    return packet


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--compare", type=Path, help="Compare against a previously saved audit packet")
    parser.add_argument("--persona", choices=PERSONAS, default="us_qualified_purchaser")
    parser.add_argument("--limit-bps", type=int, default=3200)
    args = parser.parse_args()
    try:
        packet = rebuild(args.archive, args.persona, args.limit_bps)
        investigation = packet["payload"]["investigation"]
        decision = {field: investigation[field] for field in ("status", "findings")}
        if args.compare:
            original = json.loads(args.compare.read_text(encoding="utf-8"))
            verify(original)
            audit = original["payload"]["audit"]
            if audit["id"] != packet["payload"]["audit"]["id"] or audit["limitBps"] != args.limit_bps:
                raise ValueError("The original audit uses a different profile, pair or limit.")
            saved = original["payload"]["investigation"] or {}
            if decision != {field: saved.get(field) for field in decision}:
                raise ValueError("The reconstructed investigation differs from the saved findings.")
        print(json.dumps(decision, indent=2))
    except (BadZipFile, OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"USTB replay failed: {error}\n")
