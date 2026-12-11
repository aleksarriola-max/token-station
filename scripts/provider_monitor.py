"""Monitor the primary-source documents checked by the provider evidence adapters."""
from datetime import UTC, datetime
import json
import os
from functools import partial
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from graph.crew.live_evidence import REPORTS, verify_live_report
from scripts.edgar_discovery import discover, fetch_sec
from scripts.ustb_holdings import fetch as fetch_ustb, scan as scan_ustb


def scan(state, now, verify=verify_live_report):
    for fund, url in REPORTS.items():
        source = state.setdefault(fund, {"attempts": []})
        try:
            evidence, fingerprint = verify(url)
            if (evidence["fund"], evidence["role"], evidence["url"]) != (fund, "auditor", url):
                raise ValueError("Unexpected verified evidence identity.")
            previous = source.get("verified")
            status = "verified" if previous is None else (
                "document_changed" if previous["sha256"] != fingerprint else "unchanged"
            )
            source["verified"] = {"evidence": evidence, "sha256": fingerprint, "checked_at": now}
            if previous and status == "document_changed":
                before = previous["evidence"]
                fields = ("value", "as_of", "published", "scope")
                changed = [field for field in fields if before.get(field) != evidence.get(field)]
                changes = source.setdefault("changes", [])
                if changed:
                    identity = json.dumps([fund, previous["sha256"], fingerprint, now], separators=(",", ":"))
                    changes.append({"id": sha256(identity.encode()).hexdigest(), "at": now, "status": "pending_review",
                                    "changed": changed, "previous": previous, "current": source["verified"]})
                del changes[:-12]
            attempt = {"at": now, "status": status}
        except Exception as error:
            attempt = {"at": now, "status": "verification_failed", "error_type": type(error).__name__}
        source["attempts"].append(attempt)
        del source["attempts"][:-24]


if __name__ == "__main__":
    path = Path(sys.argv[1])
    feed = json.loads(path.read_text(encoding="utf-8"))
    now = datetime.now(UTC).isoformat()
    scan(feed.setdefault("provider_documents", {}), now)
    archive_dir = os.getenv("ISSUER_ARCHIVE_DIR")
    observe = partial(fetch_ustb, archive_dir=Path(archive_dir), captured_at=now) if archive_dir else fetch_ustb
    scan_ustb(feed.setdefault("ustb_holdings_discovery", {}), now, observe)
    discovery = feed.setdefault("benji_filing_discovery", {})
    contact = os.getenv("SEC_CONTACT_EMAIL", "").strip()
    if contact:
        discover(discovery, now, partial(fetch_sec, contact=contact))
    else:
        discovery["status"] = "contact_not_configured"
    path.write_text(json.dumps(feed, indent=2) + "\n", encoding="utf-8")
