"""Stage issuer portfolio tables for review before publishing their observations."""
import csv
from decimal import Decimal, InvalidOperation
from io import StringIO
import json

from review import apply_on, canonical, digest, read, validate

FIELDS = ["fund", "as_of", "underlying", "weight_percent"]


def stage(conn, text, source, coverage="partial"):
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
    key = digest([text, source, coverage])
    existing = read(conn, "MATCH (c:Candidate {id:$key}) RETURN c.status AS status", key=key)
    if existing:
        return {"id": key, "status": existing[0]["status"]}
    read(conn, """
        CREATE (:Candidate {id:$key, document:$text, source:$source, payload:$payload, status:'pending'})
        """, key=key, text=text, source=source, payload=canonical(pub))
    for line, instrument, raw in rows:
        read(conn, """
            MATCH (c:Candidate {id:$key})
            CREATE (c)-[:EXTRACTED]->(:SourceRow {line:$line, instrument:$instrument, payload:$raw})
            """, key=key, line=line, instrument=instrument, raw=raw)
    return {"id": key, "status": "pending"}


def decide(conn, key, approve, reviewer, reason, supersedes=None):
    if not reviewer.strip() or not reason.strip():
        raise ValueError("Record reviewer and decision rationale.")
    rows = read(conn, "MATCH (c:Candidate {id:$key}) RETURN c.payload AS payload, c.status AS status", key=key)
    if not rows or rows[0]["status"] != "pending":
        raise ValueError("Candidate must be pending.")
    result = None
    if approve:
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
        MATCH (c:Candidate {id:$key}) SET c.status=$status, c.reviewer=$reviewer, c.reason=$reason
        """, key=key, status=status, reviewer=reviewer, reason=reason)
    return {"status": status, "result": result}

def pending(conn):
    result = []
    for item in read(conn, """
        MATCH (c:Candidate {status:'pending'})
        RETURN c.id AS id, c.payload AS payload, c.document AS document ORDER BY id
        """):
        pub = json.loads(item.pop("payload"))
        active = read(conn, """
            MATCH (p:PortfolioPublication {fund:$fund, asOf:$date})
            WHERE p.replacedBy IS NULL RETURN p.id AS id, p.payload AS payload
            """, fund=pub["fund"], date=pub["as_of"])
        prior = None
        if active:
            prior = {"id": active[0]["id"], **json.loads(active[0]["payload"])}
        result.append({**item, **pub, "prior": prior})
    return result


def stage_ustb_evidence(conn, audit, date, percent, source):
    from urllib.parse import urlsplit
    from review import exposure_investigation

    if not all(isinstance(value, str) for value in (audit, date, percent, source)):
        raise ValueError("Enter a cutoff, weight and issuer source.")
    url = urlsplit(source)
    if url.scheme != "https" or url.netloc not in ("www.superstate.com", "superstate.com", "docs.superstate.com"):
        raise ValueError("Use an official HTTPS Superstate disclosure.")
    if any(char in date + percent for char in "\r\n,"):
        raise ValueError("Enter one position weight for the portfolio cutoff.")
    exposure_investigation(conn, audit, save=True)
    candidate = stage(conn, f"fund,as_of,underlying,weight_percent\nustb,{date},buidl,{percent}", source)
    read(conn, """
        MATCH (:SwitchAudit {id:$audit})-[:HAS_INVESTIGATION]->(i:ExposureInvestigation),
              (c:Candidate {id:$candidate})
        MERGE (i)-[:SUBMITTED_EVIDENCE]->(c)
        """, audit=audit, candidate=candidate["id"])
    return candidate
