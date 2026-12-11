"""Observe the two OUSG portfolio positions tracked in Token Station."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

SOURCE = "https://ondo.finance/ousg"
MAX_SOURCE_BYTES = 6_000_000
ROOT = Path(__file__).resolve().parents[1]
NAMES = {"BlackRock USD Institutional Digital Liquidity Fund BUIDL": "buidl",
         "Franklin OnChain U.S. Government Money Fund BENJI": "benji"}


class PortfolioText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks = []
        self.tag = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("h2", "h3", "h4", "p"):
            self.tag, self.parts = tag, []

    def handle_data(self, text):
        if self.tag:
            self.parts.append(text)

    def handle_endtag(self, tag):
        if self.tag == tag:
            self.blocks.append((tag, " ".join(" ".join(self.parts).split())))
            self.tag = None


def extract(html):
    parser = PortfolioText()
    parser.feed(html)
    blocks = parser.blocks
    start, = [i for i, (_, text) in enumerate(blocks) if text == "Portfolio Overview"]
    rows = []
    for tag, text in blocks[start + 1:]:
        if tag != "p":
            break
        rows.append(text)
    date_text = re.fullmatch(r"As of ([A-Za-z]+ \d{1,2}, \d{4}) (.+)", rows[0])
    if not date_text:
        raise ValueError("Missing issuer cutoff")
    cutoff = datetime.strptime(date_text[1], "%B %d, %Y").date().isoformat()
    positions = {}
    for i, name in enumerate(rows):
        if name in NAMES:
            if i == 0 or NAMES[name] in positions or not re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?%", rows[i-1]):
                raise ValueError("Ambiguous issuer weight")
            positions[NAMES[name]] = int(Decimal(rows[i-1][:-1]) * 100)
    if set(positions) != set(NAMES.values()) or sum(positions.values()) > 10000:
        raise ValueError("Incomplete or invalid tracked portfolio table")
    return {"fund":"ousg", "as_of":cutoff, "source":SOURCE, "coverage":"partial", "positions":positions}


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def fetch_response():
    with urlopen(Request(SOURCE, headers={"User-Agent":"TokenStation/1.0 (portfolio monitor)"}), timeout=30) as r:
        if r.geturl().rstrip("/") != SOURCE:
            raise ValueError("Unexpected issuer URL")
        body = r.read(MAX_SOURCE_BYTES + 1)
        if len(body) > MAX_SOURCE_BYTES:
            raise ValueError("Issuer response exceeds the capture limit")
        return body


def observe(*, archive_dir=None, captured_at=None):
    body = fetch_response()
    observation = extract(body.decode())
    capture = {
        "source": SOURCE,
        "body_sha256": hashlib.sha256(body).hexdigest(),
        "body_bytes": len(body),
        "locator": "Portfolio Overview",
    }
    if archive_dir is not None:
        if __package__:
            from .archive_issuer import write_archive
        else:
            from archive_issuer import write_archive
        capture["captured_at"] = captured_at or datetime.now(timezone.utc).isoformat()
        write_archive(observation, body, capture, archive_dir)
    return observation, capture


def baseline():
    rows = json.loads((ROOT / "data/curated/fund-links.json").read_text())["positions"]
    day = max(r["as_of"] for r in rows if r["origin"] == "ousg")
    latest = [r for r in rows if r["origin"] == "ousg" and r["as_of"] == day]
    return {"fund":"ousg","as_of":day,"source":latest[0]["source"],"coverage":"partial",
            "positions":{r["underlying"]:r["weight_bps"] for r in latest}}


def update(state, pub, now, action="scan", candidate="", reviewer="", reason="", *, capture=None):
    current = state["approved"][-1] if state["approved"] else baseline()
    identity = fingerprint(pub)
    if pub["as_of"] < current["as_of"]:
        raise ValueError("Issuer cutoff predates the approved portfolio")
    found = next((item for item in state["candidates"] if item["id"] == identity), None)
    if action != "scan" and (
        action not in ("approve", "reject") or not found or found["status"] != "pending"
        or candidate != identity or not reviewer.strip() or not reason.strip()
    ):
        raise ValueError("Decision requires a current pending fingerprint, reviewer and rationale")
    state["observed"] = {"publication":pub, "checked_at":now, "id":identity}
    if capture:
        state["observed"]["capture"] = {**capture, "captured_at": now}
    if (pub["as_of"], pub["positions"]) != (current["as_of"], current["positions"]) and not found:
        found = {"id":identity, "publication":pub,"prior":current,"status":"pending","detected_at":now}
        if capture:
            found["detection_capture"] = state["observed"]["capture"]
        state["candidates"].append(found)
    elif (action == "scan" and found and found["status"] == "superseded"
          and (pub["as_of"], pub["positions"]) != (current["as_of"], current["positions"])):
        found.update(status="pending", prior=current, returned_at=now)
    for item in state["candidates"]:
        if item["status"] == "pending" and item["id"] != identity:
            item["status"] = "superseded"
    if action == "scan":
        return
    found.update(status="approved" if action == "approve" else "rejected", reviewer=reviewer, reason=reason, decided_at=now)
    if capture:
        found["decision_capture"] = state["observed"]["capture"]
    if action == "approve":
        event = dict(pub)
        if current["as_of"] == pub["as_of"]:
            previous = {key: current[key] for key in ("fund", "as_of", "source", "coverage", "positions")}
            event["supersedes"] = fingerprint([previous, current["supersedes"]]) if "supersedes" in current else fingerprint(previous)
        if capture:
            event["issuer_capture"] = found["decision_capture"]
        state["approved"].append(event)


def record_attempt(state, at, status, cutoff=None):
    attempts = state.setdefault("attempts", [])
    attempts.append({"at": at, "status": status, "cutoff": cutoff})
    del attempts[:-48]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--archive-dir", type=Path)
    args = parser.parse_args()
    state = json.loads(args.file.read_text()) if args.file.exists() else {"schema":1,"candidates":[],"approved":[]}
    now = datetime.now(timezone.utc).isoformat()
    action = os.getenv("DECISION") or "scan"
    try:
        pub, capture = observe(archive_dir=args.archive_dir, captured_at=now)
    except Exception as exc:
        record_attempt(state, now, "source_failed")
        args.file.write_text(json.dumps(state, indent=2)+"\n")
        raise SystemExit("Issuer source check failed: " + type(exc).__name__) from exc
    previous_pending = {item["id"] for item in state["candidates"] if item["status"] == "pending"}
    try:
        update(state, pub, now, action,
               os.getenv("CANDIDATE",""), os.getenv("GITHUB_ACTOR",""), os.getenv("RATIONALE",""), capture=capture)
    except ValueError as exc:
        record_attempt(state, now, "observation_rejected" if action == "scan" else "decision_blocked", pub["as_of"])
        args.file.write_text(json.dumps(state, indent=2)+"\n")
        raise SystemExit(str(exc)) from exc
    pending_ids = {item["id"] for item in state["candidates"] if item["status"] == "pending"}
    status = "new_pending" if pending_ids - previous_pending else "pending_review" if pending_ids else "no_change"
    record_attempt(state, now, status if action == "scan" else action, pub["as_of"])
    args.file.write_text(json.dumps(state, indent=2)+"\n")
    print("Verified issuer portfolio", pub["as_of"], pub["positions"])
