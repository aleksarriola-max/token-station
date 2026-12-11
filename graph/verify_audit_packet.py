"""Verify a Token Station export checksum and summarize its recorded decision."""
import argparse
from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from review import audit_id, digest, evidence_fingerprints, validate, validate_issuer_capture


def verify_schedule(record):
    evidence = record["evidence"]
    accession = evidence["accession"]
    if (record["fund"], evidence["fund"], evidence["series"]) != ("benji", "benji", "S000067043"):
        raise ValueError("Regulatory schedule differs from the supported fund and series.")
    if (not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession) or
            not re.fullmatch(r"[0-9a-f]{64}", evidence["sha256"]) or
            evidence.get("form") not in (None, "N-MFP3", "N-MFP3/A")):
        raise ValueError("Regulatory schedule filing identity is invalid.")
    source = f"https://www.sec.gov/Archives/edgar/data/1786958/{accession.replace('-', '')}/{accession}-index.htm"
    if evidence["url"] != source or date.fromisoformat(evidence["as_of"]).isoformat() != evidence["as_of"]:
        raise ValueError("Regulatory schedule source or cutoff is invalid.")
    if not all(isinstance(record[field], str) and record[field].strip()
               for field in ("reviewer", "rationale", "approved_at")):
        raise ValueError("Regulatory schedule approval is missing its decision record.")
    schedule = evidence["portfolio_schedule"]
    categories = schedule["categories"]
    counts = [category["rows"] for category in categories]
    names = [category["name"] for category in categories]
    if (schedule["value_field"] != "includingValueOfAnySponsorSupport" or schedule["incomplete_rows"] != 0 or
            type(schedule["rows"]) is not int or schedule["rows"] <= 0 or
            any(type(count) is not int or count <= 0 for count in counts) or sum(counts) != schedule["rows"] or
            any(not isinstance(name, str) or not name.strip() for name in names) or len(set(names)) != len(names)):
        raise ValueError("Regulatory schedule category counts do not reconcile.")
    try:
        values = [Decimal(category["reported_value_usd"]) for category in categories]
    except InvalidOperation as error:
        raise ValueError("Invalid reported regulatory schedule value.") from error
    if any(not value.is_finite() or value < 0 for value in values):
        raise ValueError("Invalid reported regulatory schedule value.")
    return accession


def verify(packet):
    payload = packet["payload"]
    if payload["schema"] != 1 or digest(payload) != packet["sha256"]:
        raise ValueError("Audit checksum or schema does not match.")
    audit = payload["audit"]
    if audit["id"] != audit_id(audit["origin"], audit["target"], audit["persona"]):
        raise ValueError("Audit identity differs from the saved inputs.")
    revisions = payload["revisions"]
    if not revisions or audit["revisions"] != revisions[0]["sequence"]:
        raise ValueError("Audit header differs from revision history.")
    triggers = {(revision["sequence"], revision["publication"]) for revision in revisions if revision["trigger"]}
    approval_keys = set()
    for approval in payload.get("publication_approvals", []):
        link = (approval["sequence"], approval["publication"])
        candidate = approval["candidate"]
        if (link not in triggers or (link, candidate) in approval_keys or
                not re.fullmatch(r"[0-9a-f]{64}", candidate) or
                any(not approval[key].strip() for key in ("reviewer", "reason", "decided_at"))):
            raise ValueError("Invalid publication approval or revision link.")
        approval_keys.add((link, candidate))
    sequences = list(range(audit["revisions"], 0, -1))
    if [revision["sequence"] for revision in revisions] != sequences:
        raise ValueError("Revision sequences must be complete and descending.")
    schedules = set()
    for revision in revisions:
        rules = revision.get("rules_sha256")
        if rules is not None and (not isinstance(rules, str) or not re.fullmatch(r"[0-9a-f]{64}", rules)):
            raise ValueError("Invalid audit rules fingerprint.")
        validate_issuer_capture(revision.get("issuer_capture"), revision["trigger"])
        result = revision["result"]
        evidence = revision.get("evidence_sha256")
        if evidence is not None and evidence != evidence_fingerprints(result):
            raise ValueError("Audit evidence fingerprints do not match the recorded facts.")
        if (revision["id"] != f"{audit['id']}:{revision['sequence']}" or
                (result["origin"], result["target"], revision["persona"]) !=
                (audit["origin"], audit["target"], audit["persona"])):
            raise ValueError("Revision identity differs from the audit.")
        schedules.update(verify_schedule(record) for record in result.get("reviewed_schedules", []))
    alerts = audit.get("alerts", [])
    if len({alert["publication"] for alert in alerts}) != len(alerts):
        raise ValueError("Duplicate alert for a publication.")
    for alert in alerts:
        prior, maximum, weight = (alert[field] for field in ("prior", "maximum", "weight"))
        if any(type(value) is not int for value in (prior, maximum, weight)) or not 0 <= prior <= maximum < weight <= 10000:
            raise ValueError("Alert does not describe a valid exposure crossing.")
        triggers = [revision["trigger"] for revision in revisions if revision["publication"] == alert["publication"]]
        if not any(trigger and trigger["fund"] == audit["target"] and trigger["source"] == alert["source"]
                   and trigger["as_of"] == alert["date"] and trigger["positions"].get(audit["origin"]) == weight
                   for trigger in triggers):
            raise ValueError("Alert does not match a recorded publication and its weight.")
    findings = {finding["id"]: finding for finding in payload.get("provider_findings", [])}
    if len(findings) != len(payload.get("provider_findings", [])):
        raise ValueError("Duplicate provider finding.")
    for revision in revisions:
        for auditor in revision["result"].get("reviewed_auditors", []):
            finding = findings.get(auditor["finding"])
            if not finding or finding["status"] not in ("approved", "withdrawn"):
                raise ValueError("Auditor disclosure lacks a recorded approval.")
            if not all(finding.get(field) for field in ("approved_by", "approved_at", "approval_reason")):
                raise ValueError("Auditor approval is missing its decision record.")
            evidence = finding["evidence"]["current"]["evidence"]
            if (auditor["fund"], auditor["name"], auditor["date"], auditor["source"]) != (
                    evidence["fund"], evidence["value"], evidence["as_of"], evidence["url"]):
                raise ValueError("Auditor disclosure differs from the approved source.")
            if finding["status"] == "withdrawn":
                if not all(finding.get(field) for field in ("withdrawn_by", "withdrawn_at", "withdrawal_reason")):
                    raise ValueError("Auditor withdrawal is missing its decision record.")
                if revision["sequence"] == revisions[0]["sequence"]:
                    raise ValueError("The latest revision still uses withdrawn auditor evidence.")
    investigation = payload["investigation"] or {}
    evidence_revisions = investigation.get("revisions", [])
    for sequence, revision in enumerate(evidence_revisions, 1):
        if revision["sequence"] != sequence or digest(revision["result"]) != revision["sha256"]:
            raise ValueError("Investigation revision sequence or fingerprint does not match.")
    for item in [investigation, *(revision["result"] for revision in evidence_revisions)]:
        for finding in item.get("findings", []):
            capture = finding.get("issuer_capture")
            if capture is not None:
                validate_issuer_capture(capture, {**finding, "as_of": finding["date"]})
    if evidence_revisions and evidence_revisions[-1]["result"] != {key: investigation[key] for key in ("status", "findings")}:
        raise ValueError("The investigation does not match its latest saved revision.")
    return {
        "pair": [audit["origin"], audit["target"]],
        "revision": revisions[0]["sequence"],
        "alerts": len(audit.get("alerts", [])),
        "provider_findings": len(payload.get("provider_findings", [])),
        "regulatory_filings": len(schedules),
        "evidence_reviews": len(investigation.get("submissions", [])),
    }


def replay_crossings(packet):
    """Recompute recorded crossings from the preceding revision and publication."""
    verify(packet)
    payload = packet["payload"]
    audit = payload["audit"]
    revisions = payload["revisions"]
    crossings = []
    for alert in audit.get("alerts", []):
        transition = next((index for index, revision in enumerate(revisions)
                           if revision["publication"] == alert["publication"] and revision["trigger"]), None)
        if transition is None or transition + 1 >= len(revisions):
            raise ValueError("Exposure replay requires the preceding audit revision.")
        approved = revisions[transition]["trigger"]
        baseline = [position for position in revisions[transition + 1]["result"]["portfolio_positions"]
                    if (position["fund"], position["underlying"]) == (audit["target"], audit["origin"])]
        if len(baseline) != 1 or type(baseline[0]["weight_bps"]) is not int:
            raise ValueError("Exposure replay requires a uniquely documented baseline position.")
        previous = baseline[0]
        prior, maximum, current = previous["weight_bps"], alert["maximum"], approved["positions"][audit["origin"]]
        if prior != alert["prior"] or not 0 <= prior <= maximum < current <= 10000:
            raise ValueError("Recorded crossing differs from the preceding revision and approved weight.")
        crossings.append({"publication": alert["publication"], "previous_bps": prior, "maximum_bps": maximum,
                          "current_bps": current, "previous_source": previous["source"],
                          "previous_date": previous["date"], "source": approved["source"],
                          "as_of": approved["as_of"]})
    return crossings


def replay_exposure_events(packet):
    """Check alert completeness within the recorded exposure history."""
    verify(packet)
    payload = packet["payload"]
    audit = payload["audit"]
    events = payload.get("exposure_events", [])
    alerts = {alert["publication"]: alert for alert in audit.get("alerts", [])}
    revisions = {revision["publication"]: revision for revision in payload["revisions"]
                 if revision["trigger"] and revision["trigger"]["fund"] == audit["target"]}
    maximum = previous = None
    coverage_anchor = None
    crossing_count = 0
    covered = False
    publications = set()
    covered_publications = set()
    for sequence, event in enumerate(events, 1):
        limit, weight = event["maximum"], event["weight"]
        if (event["sequence"] != sequence or event["kind"] not in ("limit", "publication") or
                type(limit) is not int or not 0 <= limit <= 10000 or
                (weight is not None and (type(weight) is not int or not 0 <= weight <= 10000))):
            raise ValueError("Invalid exposure event sequence or value.")
        disclosure, publication = event["disclosure"], event["publication"]
        if publication and (not disclosure or validate(disclosure) != disclosure or
                            disclosure["fund"] != audit["target"] or disclosure["positions"].get(audit["origin"]) != weight or
                            (publication in revisions and revisions[publication]["trigger"] != disclosure)):
            raise ValueError("Exposure event differs from its publication.")
        if event["kind"] == "limit":
            anchor = event.get("audit_revision")
            if anchor is not None and (type(anchor) is not int or not 1 <= anchor <= audit["revisions"] or
                                       (coverage_anchor is not None and anchor < coverage_anchor)):
                raise ValueError("Exposure limit refers to an invalid audit revision.")
            if coverage_anchor is None:
                coverage_anchor = anchor
            maximum, previous, covered = limit, weight, True
            continue
        if not publication or publication in publications:
            raise ValueError("Exposure publication is missing or duplicated in the event history.")
        publications.add(publication)
        if not covered:
            continue
        covered_publications.add(publication)
        if (limit, event["prior"]) != (maximum, previous):
            raise ValueError("Exposure event differs from the active limit or preceding observation.")
        alert = alerts.get(publication)
        crossed = previous is not None and weight is not None and previous <= maximum < weight
        if crossed != bool(alert) or (alert and (alert["prior"], alert["maximum"], alert["weight"]) != (previous, maximum, weight)):
            raise ValueError("Recorded alerts differ from the exposure event replay.")
        crossing_count += crossed
        previous = weight
    if covered and (maximum, previous) != (audit["limitBps"], audit["weight"]):
        raise ValueError("Audit header differs from the final exposure event.")
    if coverage_anchor is not None and any(revision["sequence"] > coverage_anchor and publication not in covered_publications
                                           for publication, revision in revisions.items()):
        raise ValueError("Exposure history omits a publication recorded in a covered revision.")
    return {"coverage": "since_first_recorded_limit" if covered else "unavailable",
            "events": len(events), "crossings": crossing_count}


def verify_issuer_response(packet, response):
    """Match an independently retained response against captures in the audit."""
    verify(packet)
    payload = packet["payload"]
    investigation = payload["investigation"] or {}
    findings = list(investigation.get("findings", []))
    for revision in investigation.get("revisions", []):
        findings.extend(revision["result"]["findings"])
    entries = [entry for entry in [*payload["revisions"], *findings] if entry.get("issuer_capture")]
    if not entries:
        raise ValueError("This audit records no issuer captures.")
    with response.open("rb") as stream:
        body = stream.read(8_000_001)
    if len(body) > 8_000_000:
        raise ValueError("Issuer response exceeds the supported size.")
    fingerprint = sha256(body).hexdigest()
    matches = [entry for entry in entries if entry["issuer_capture"]["body_sha256"] == fingerprint
               and entry["issuer_capture"]["body_bytes"] == len(body)]
    if not matches:
        raise ValueError("Response bytes do not match any recorded issuer capture.")

    # Direct CLI execution puts graph/ on the import path.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        from scripts.ousg_monitor import extract as extract_ousg
        from scripts.ustb_holdings import extract as extract_ustb
    finally:
        sys.path.pop(0)
    html = body.decode("utf-8")
    observations = {}
    captures = set()
    for entry in matches:
        capture = entry["issuer_capture"]
        trigger = entry.get("trigger")
        fund = trigger["fund"] if trigger else entry["fund"]
        if fund not in observations:
            observations[fund] = (extract_ousg if fund == "ousg" else extract_ustb)(html)
        extracted = observations[fund]
        if trigger:
            recorded = validate(trigger)
            if fund != "ousg" or recorded != extracted:
                raise ValueError("Extracted portfolio differs from the recorded publication.")
        elif (extracted["as_of"], extracted["source"], extracted["buidl_weight_bps"], extracted["table_sha256"]) != (
            entry["date"], entry["source"], entry["weight"], entry.get("table_sha256")
        ):
            raise ValueError("Extracted holdings differ from the recorded investigation.")
        captures.add((capture["source"], capture["locator"], capture["captured_at"]))
    return {"body_sha256": fingerprint, "body_bytes": len(body), "captures": [
        {"source": source, "locator": locator, "captured_at": timestamp}
        for source, locator, timestamp in sorted(captures)
    ], "observations": observations}


def explain(packet):
    summary = verify(packet)
    payload = packet["payload"]
    audit, latest = payload["audit"], payload["revisions"][0]
    investigation = payload["investigation"]
    return {
        **summary,
        "persona": audit["persona"],
        "exposure": {
            "status": "unknown" if audit.get("weight") is None else "recorded",
            "weight_bps": audit.get("weight"),
            "limit_bps": audit.get("limitBps"),
            "history": replay_exposure_events(packet),
            "crossings": replay_crossings(packet),
        },
        "latest_revision": {
            "trigger": latest["trigger"],
            "rules_sha256": latest.get("rules_sha256"),
            "issuer_capture": latest.get("issuer_capture"),
            "access": latest["result"].get("access"),
            "custody": latest["result"].get("custody"),
        },
        "publication_approvals": payload.get("publication_approvals", []),
        "investigation": (
            {"status": investigation["status"], "findings": investigation["findings"]}
            if investigation else {"status": "not_recorded", "findings": []}
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--explain", action="store_true", help="Show decision evidence and missing coverage")
    mode.add_argument("--replay-crossings", action="store_true", help="Recompute recorded exposure crossings")
    mode.add_argument("--replay-exposure-history", action="store_true", help="Replay the recorded limit and exposure events")
    mode.add_argument("--issuer-response", type=Path, help="Compare a saved issuer response with the recorded captures")
    args = parser.parse_args()
    try:
        packet = json.loads(args.packet.read_text(encoding="utf-8"))
        if args.issuer_response is not None:
            result = verify_issuer_response(packet, args.issuer_response)
        elif args.explain:
            result = explain(packet)
        elif args.replay_exposure_history:
            result = replay_exposure_events(packet)
        elif args.replay_crossings:
            result = {"crossings": replay_crossings(packet)}
        else:
            result = verify(packet)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Invalid audit packet: {error}\n")
