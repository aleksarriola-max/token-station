"""Archive an official issuer response and its extracted observation for offline verification."""
import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile


def write_archive(observation, body, capture, output):
    fund = observation["fund"]
    captured_at = datetime.fromisoformat(capture["captured_at"]).astimezone(UTC)
    checksum = sha256(body).hexdigest()
    if capture["body_sha256"] != checksum or capture["body_bytes"] != len(body):
        raise ValueError("Archive bytes differ from issuer capture.")
    manifest = {"schema": 1, "fund": fund, "capture": capture, "observation": observation}
    output.mkdir(parents=True, exist_ok=True)
    destination = output / f"{fund}-{captured_at:%Y%m%dT%H%M%S%fZ}-{checksum[:12]}.zip"
    with NamedTemporaryFile(dir=output, suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with ZipFile(temporary, "w", ZIP_DEFLATED) as bundle:
            bundle.writestr("response.html", body)
            bundle.writestr("observation.json", json.dumps(manifest, indent=2) + "\n")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fund", choices=("ousg", "ustb"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    from scripts import ousg_monitor, ustb_holdings

    def archive(fund, output):
        if fund == "ousg":
            _, capture = ousg_monitor.observe(archive_dir=output)
        else:
            observation = ustb_holdings.fetch(archive_dir=output)
            capture = observation["capture"]
        at = datetime.fromisoformat(capture["captured_at"]).astimezone(UTC)
        return output / f"{fund}-{at:%Y%m%dT%H%M%S%fZ}-{capture['body_sha256'][:12]}.zip"

    try:
        print(archive(args.fund, args.output))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Issuer archive failed: {error}\n")
