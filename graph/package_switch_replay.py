"""Package and verify the historical switch replay in an isolated directory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
INPUTS = (
    "data/tokenstation.rl",
    "data/curated/fund-links.json",
    "graph/dependencies.py",
    "graph/queries.py",
    "graph/replay_switch_audit.py",
    "graph/requirements.txt",
    "graph/review.py",
    "graph/switch_audit.py",
    "graph/verify_audit_packet.py",
    "public/audit-packet-v1.schema.json",
    "scripts/ousg_monitor.py",
    "scripts/ustb_holdings.py",
)


def build(packet, output):
    files = {name: (ROOT / name).read_bytes() for name in INPUTS}
    files["switch-audit.json"] = packet.read_bytes()
    files["README.txt"] = (
        "Historical BUIDL to OUSG switch audit\n"
        "Install the pinned Relate dependency with python -m pip install -r graph/requirements.txt.\n"
        "Run python graph/replay_switch_audit.py switch-audit.json --verify from this directory.\n"
        "Expected result: two revisions and one crossing of 32%, from 31.70% to 33.41%.\n"
        "SHA256SUMS lists the exact files packaged for replay. The source data is the committed reference snapshot.\n"
    ).encode("utf-8")
    checksums = "".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items()))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        directory = Path(temporary)
        candidate = directory / output.name
        with ZipFile(candidate, "w", ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
            archive.writestr("SHA256SUMS", checksums)
        unpacked = directory / "unpacked"
        with ZipFile(candidate) as archive:
            for line in archive.read("SHA256SUMS").decode().splitlines():
                expected, name = line.split("  ", 1)
                if sha256(archive.read(name)).hexdigest() != expected:
                    raise ValueError(f"Packaged content checksum differs for {name}")
            archive.extractall(unpacked)
        result = subprocess.check_output(
            [sys.executable, "-E", "graph/replay_switch_audit.py", "switch-audit.json", "--verify"],
            cwd=unpacked,
        )
        print(json.dumps(json.loads(result), indent=2))
        candidate.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.packet, args.output)
