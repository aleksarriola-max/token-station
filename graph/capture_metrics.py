"""Capture a new source-dated Token Station metrics snapshot."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

URL = "https://token-station.aleksarriola.workers.dev/api/metrics"
SNAPSHOTS = Path(__file__).resolve().parents[1] / "data/snapshots"
FUNDS = {"buidl", "benji", "ousg", "usdy", "usyc", "ustb"}
METRICS = {"aum_usd", "apy_defillama"}


def snapshot_day(rows: list) -> str:
    """Require a single source day and unique fund/metric observations."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty metrics array")
    dates = set()
    keys = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid metrics row")
        key = row.get("product_id"), row.get("metric")
        value = row.get("value")
        source = urlsplit(row.get("source_url") or "")
        if (key[0] not in FUNDS or key[1] not in METRICS or key in keys
                or type(value) not in (int, float) or not math.isfinite(value)
                or (key[1] == "aum_usd" and value < 0)
                or source.scheme != "https" or not source.hostname or not row.get("source")):
            raise ValueError(f"invalid or duplicate observation: {key}")
        observed = datetime.fromisoformat(row.get("fetched_at", "").replace("Z", "+00:00"))
        if observed.tzinfo is None:
            raise ValueError("observation timestamp requires a timezone")
        dates.add(observed.astimezone(timezone.utc).date().isoformat())
        keys.add(key)
    if len(dates) != 1 or len({row["fetched_at"][:10] for row in rows} | dates) != 1:
        raise ValueError("mixed observation dates; wait for a complete UTC refresh")
    return dates.pop()


def capture(rows: list, directory: Path, *, write: bool = False) -> tuple[str, Path | None]:
    day = snapshot_day(rows)
    snapshots = sorted(directory.glob("*-metrics.json"))
    if snapshots and day <= snapshots[-1].name[:10]:
        return f"No newer source snapshot. Endpoint observation date: {day}.", None
    path = directory / f"{day}-metrics.json"
    if write:
        document = {"api_url": URL, "rows": rows}
        with path.open("x", encoding="utf-8") as out:
            json.dump(document, out, ensure_ascii=False, indent=2)
            out.write("\n")
        return f"Captured source snapshot {day} ({len(rows)} observations).", path
    return f"Available source snapshot {day} ({len(rows)} observations).", path


def main() -> None:
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Save a strictly newer snapshot.")
    args = parser.parse_args()
    try:
        message, path = capture(json.load(sys.stdin), SNAPSHOTS, write=args.write)
    except (ValueError, OSError, TypeError) as error:
        parser.exit(1, f"Capture rejected: {error}\n")
    print(message)
    if path:
        print(path)


if __name__ == "__main__":
    main()
