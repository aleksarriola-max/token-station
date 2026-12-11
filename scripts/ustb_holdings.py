"""Read the dated holdings table on the official Superstate USTB page."""
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from html.parser import HTMLParser
import json
import re
from urllib.request import Request, urlopen


SOURCE = "https://superstate.com/assets/ustb"


class HoldingsTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stage = "before"
        self.prefix = []
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "h3" and dict(attrs).get("id") == "holdings" and self.stage == "before":
            self.stage = "heading"
        elif self.stage == "heading" and tag == "table":
            self.stage = "table"
        elif self.stage == "table" and tag == "tr":
            self.row = []
        elif self.stage == "table" and tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        if self.stage == "heading":
            self.prefix.append(data)
        elif self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "table" and self.stage == "table":
            self.stage = "complete"


def extract(html):
    page = HoldingsTable()
    page.feed(html)
    dates = re.findall(r"\bAs of\s+(\d{2}/\d{2}/\d{4})\b", " ".join(page.prefix))
    header = ["Security Name", "Base Value/Cost", "Maturity", "Current Yld", "% of Fund"]
    if page.stage != "complete" or len(dates) != 1 or not page.rows or page.rows[0] != header:
        raise ValueError("Expected a dated USTB holdings table with the issuer's column labels.")
    positions = page.rows[1:]
    if not positions or any(len(row) != len(header) or not row[0] or
                           not re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?%", row[-1]) for row in positions):
        raise ValueError("Holdings rows are missing or incomplete.")
    weights = [int(Decimal(row[-1][:-1]) * 100) for row in positions]
    if any(weight > 10000 for weight in weights) or sum(weights) > 10100:
        raise ValueError("Holdings percentages exceed the expected table range.")
    buidl = [weight for row, weight in zip(positions, weights) if re.search(r"\bBUIDL\b", row[0], re.I)]
    if len(buidl) > 1:
        raise ValueError("More than one BUIDL position is shown in the issuer table.")
    date = datetime.strptime(dates[0], "%m/%d/%Y").date().isoformat()
    fingerprint = sha256(json.dumps([date, sorted(positions)], separators=(",", ":")).encode()).hexdigest()
    return {"fund": "ustb", "as_of": date, "source": SOURCE, "rows": len(positions),
            "buidl_weight_bps": buidl[0] if buidl else None, "table_sha256": fingerprint}


def fetch_response():
    request = Request(SOURCE, headers={"User-Agent": "TokenStation/1.0 (public holdings monitor)"})
    with urlopen(request, timeout=12) as response:
        if response.geturl().rstrip("/") != SOURCE:
            raise ValueError("Unexpected USTB source URL.")
        data = response.read(8_000_001)
    if len(data) > 8_000_000:
        raise ValueError("USTB response exceeds the supported size.")
    return data


def fetch(*, archive_dir=None, captured_at=None):
    data = fetch_response()
    evidence = extract(data.decode())
    evidence["capture"] = {"source": SOURCE, "locator": "Holdings",
                           "body_sha256": sha256(data).hexdigest(), "body_bytes": len(data)}
    if archive_dir is not None:
        from .archive_issuer import write_archive

        capture = evidence["capture"]
        capture["captured_at"] = captured_at or datetime.now(UTC).isoformat()
        write_archive({key: value for key, value in evidence.items() if key != "capture"}, data, capture, archive_dir)
    return evidence


def scan(state, now, observe=fetch):
    try:
        evidence = observe()
        previous = state.get("verified")
        if previous and evidence["as_of"] < previous["evidence"]["as_of"]:
            raise ValueError("USTB holdings cutoff is older than the last verified observation.")
        status = "checked" if not previous else (
            "unchanged" if evidence["table_sha256"] == previous["evidence"]["table_sha256"] else "changed")
        if "capture" in evidence:
            evidence = {**evidence, "capture": {**evidence["capture"], "captured_at": now}}
        state["verified"] = {"evidence": evidence, "checked_at": now}
        state["attempt"] = {"at": now, "status": status}
    except (OSError, ValueError) as error:
        state["attempt"] = {"at": now, "status": "unavailable", "error_type": type(error).__name__}
