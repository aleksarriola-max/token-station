"""Stage issuer portfolio tables for review before publishing their observations."""
import csv
from datetime import UTC, date as calendar_date, datetime
import re
from decimal import Decimal, InvalidOperation
from io import StringIO
import json

from review import apply_on, canonical, digest, exposure_investigation, monitored_ustb_evidence, publication_impact, read, validate

FIELDS = ["fund", "as_of", "underlying", "weight_percent"]


def stage(conn, text, source, coverage="partial", *, locator=None, excerpt=None):
    reader = csv.DictReader(StringIO(text, newline=""), strict=True)
    if reader.fieldnames != FIELDS:
        raise ValueError("Required columns: " + ", ".join(FIELDS))
    positions = {}
    rows = []
    identity = None
    try:
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("Malformed table row.")
            current = (row["fund"], row["as_of"])
            if identity is not None and current != identity:
                raise ValueError("One fund and cutoff are required per table.")
            identity = current
            instrument = row["underlying"]
            if instrument in positions:
                raise ValueError("Duplicate underlying instrument.")
            bps = Decimal(row["weight_percent"]) * 100
            if not bps.is_finite() or not 0 <= bps <= 10000 or bps != bps.to_integral_value():
                raise ValueError("Weights must resolve to whole basis points.")
            positions[instrument] = int(bps)
            rows.append((reader.line_num, instrument, canonical(row)))
    except (csv.Error, InvalidOperation) as exc:
        raise ValueError("Invalid source table.") from exc
    if identity is None:
        raise ValueError("No source rows.")
    pub = validate({"fund": identity[0], "as_of": identity[1], "source": source,
                    "coverage": coverage, "positions": positions})
    key = digest([text, source, coverage, locator, excerpt] if locator else [text, source, coverage])
    existing = read(conn, "MATCH (c:Candidate {id:$key}) RETURN c.status AS status", key=key)
    if existing:
        return {"id": key, "status": existing[0]["status"]}
    read(conn, """
        CREATE (:Candidate {id:$key, document:$text, source:$source, payload:$payload, status:'pending', locator:$locator, excerpt:$excerpt, submittedAt:$at})
        """, key=key, text=text, source=source, payload=canonical(pub), locator=locator,
         excerpt=excerpt, at=datetime.now(UTC).isoformat())
    for line, instrument, raw in rows:
        read(conn, """
            MATCH (c:Candidate {id:$key})
            CREATE (c)-[:EXTRACTED]->(:SourceRow {line:$line, instrument:$instrument, payload:$raw})
            """, key=key, line=line, instrument=instrument, raw=raw)
    return {"id": key, "status": "pending"}


def decide(conn, key, approve, reviewer, reason, supersedes=None, *, source_checked=False, monitor=None):
    if not reviewer.strip() or not reason.strip():
        raise ValueError("Record reviewer and decision rationale.")
    rows = read(conn, "MATCH (c:Candidate {id:$key}) RETURN c.payload AS payload, c.status AS status, c.locator AS locator, c.excerpt AS excerpt, c.monitorFingerprint AS monitor_fingerprint", key=key)
    if not rows or rows[0]["status"] != "pending":
        raise ValueError("Candidate must be pending.")
    result = None
    if approve:
        if rows[0]["monitor_fingerprint"]:
            observed = monitored_ustb_evidence(monitor)
            if (not observed or monitor["attempt"]["status"] == "unavailable" or
                    observed["table_sha256"] != rows[0]["monitor_fingerprint"]):
                raise ValueError("The monitored table changed or is unavailable. Recheck the source before approval.")
        if needs_source_check(conn, key):
            if not rows[0]["locator"] or not rows[0]["excerpt"]:
                raise ValueError("Resubmit this disclosure with its document location and excerpt.")
            if source_checked is not True:
                raise ValueError("Confirm the issuer document matches the fund, cutoff and reported weight.")
        pub = json.loads(rows[0]["payload"])
        if supersedes:
            pub["supersedes"] = supersedes
        result = apply_on(conn, pub)
        read(conn, """
            MATCH (c:Candidate {id:$key}), (p:PortfolioPublication {id:$pub})
            MERGE (p)-[:VERIFIED_FROM]->(c)
            """, key=key, pub=result["publication"])
    status = "accepted" if approve else "rejected"
    read(conn, """
        MATCH (c:Candidate {id:$key}) SET c.status=$status, c.reviewer=$reviewer, c.reason=$reason, c.sourceChecked=$checked, c.decidedAt=$at
        """, key=key, status=status, reviewer=reviewer, reason=reason, checked=approve and source_checked is True, at=datetime.now(UTC).isoformat())
    return {"status": status, "result": result}

def needs_source_check(conn, key):
    return bool(read(conn, """
        MATCH (:ExposureInvestigation)-[:SUBMITTED_EVIDENCE]->(:Candidate {id:$key})
        RETURN 1 AS found LIMIT 1
        """, key=key))


def pending(conn):
    result = []
    for item in read(conn, """
        MATCH (c:Candidate {status:'pending'})
        RETURN c.id AS id, c.payload AS payload, c.document AS document, c.locator AS locator, c.excerpt AS excerpt ORDER BY id
        """):
        pub = json.loads(item.pop("payload"))
        active = read(conn, """
            MATCH (p:PortfolioPublication {fund:$fund})
            WHERE p.replacedBy IS NULL
            RETURN p.id AS id, p.payload AS payload ORDER BY p.asOf DESC
            """, fund=pub["fund"])
        publications = [{"id": row["id"], **json.loads(row["payload"])} for row in active]
        prior = next((row for row in publications if row["as_of"] == pub["as_of"]), None)
        baseline = {}
        for row in publications:
            for fund, weight in row["positions"].items():
                baseline.setdefault(fund, weight)
            if row["coverage"] == "complete_tracked":
                break
        result.append({**item, **pub, "prior": prior, "baseline_positions": baseline,
                       "affected_audits": publication_impact(conn, pub),
                       "needs_source_check": needs_source_check(conn, item["id"])})
    return result


def stage_ustb_evidence(conn, audit, date, percent, source, locator="", excerpt=""):
    from urllib.parse import urlsplit

    if not all(isinstance(value, str) for value in (audit, date, percent, source, locator, excerpt)):
        raise ValueError("Enter a cutoff, weight and issuer source.")
    url = urlsplit(source)
    if url.scheme != "https" or url.netloc not in ("www.superstate.com", "superstate.com", "docs.superstate.com"):
        raise ValueError("Use an official HTTPS Superstate disclosure.")
    if any(char in date + percent for char in "\r\n,"):
        raise ValueError("Enter one position weight for the portfolio cutoff.")
    locator, excerpt = locator.strip(), excerpt.strip()
    if not 1 <= len(locator) <= 180 or not 1 <= len(excerpt) <= 800:
        raise ValueError("Provide a document location and a short supporting excerpt.")
    if calendar_date.fromisoformat(date) > datetime.now(UTC).date():
        raise ValueError("Portfolio cutoff cannot be in the future.")
    if not re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?", percent):
        raise ValueError("Use a percentage with up to two decimal digits.")
    weights = {Decimal(value) for value in re.findall(r"(?<![\d.\-])(\d+(?:\.\d+)?)\s*%", excerpt)}
    if not re.search(r"\bBUIDL\b", excerpt, re.I) or Decimal(percent) not in weights:
        raise ValueError("The excerpt must identify BUIDL and contain the reported weight.")
    if not exposure_investigation(conn, audit)["saved"]:
        exposure_investigation(conn, audit, save=True)
    candidate = stage(conn, f"fund,as_of,underlying,weight_percent\nustb,{date},buidl,{Decimal(percent):.2f}", source, locator=locator, excerpt=excerpt)
    read(conn, """
        MATCH (:SwitchAudit {id:$audit})-[:HAS_INVESTIGATION]->(i:ExposureInvestigation),
              (c:Candidate {id:$candidate})
        MERGE (i)-[:SUBMITTED_EVIDENCE]->(c)
        """, audit=audit, candidate=candidate["id"])
    return candidate


def stage_monitored_ustb(conn, audit, fingerprint, monitor):
    observed = monitored_ustb_evidence(monitor)
    if (not observed or monitor["attempt"]["status"] == "unavailable" or
            observed["table_sha256"] != fingerprint or observed["weight"] is None):
        raise ValueError("The current verified USTB table must explicitly report a BUIDL weight.")
    weight = observed["weight"]
    candidate = stage_ustb_evidence(conn, audit, observed["date"], f"{weight // 100}.{weight % 100:02d}",
                                    observed["source"], f"Holdings table · SHA-256 {fingerprint}", observed["summary"])
    read(conn, "MATCH (c:Candidate {id:$id}) SET c.monitorFingerprint=$fingerprint",
         id=candidate["id"], fingerprint=fingerprint)
    return candidate
