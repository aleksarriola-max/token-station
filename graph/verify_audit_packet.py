"""Verify a Token Station export checksum and summarize its recorded decision."""
import argparse
import json
from pathlib import Path

from review import digest


def verify(packet):
    payload = packet["payload"]
    if payload["schema"] != 1 or digest(payload) != packet["sha256"]:
        raise ValueError("Audit checksum or schema does not match.")
    audit = payload["audit"]
    revisions = payload["revisions"]
    if not revisions or audit["revisions"] != revisions[0]["sequence"]:
        raise ValueError("Audit header differs from revision history.")
    sequences = list(range(audit["revisions"], 0, -1))
    if [revision["sequence"] for revision in revisions] != sequences:
        raise ValueError("Revision sequences must be complete and descending.")
    for revision in revisions:
        result = revision["result"]
        if (revision["id"] != f"{audit['id']}:{revision['sequence']}" or
                (result["origin"], result["target"], revision["persona"]) !=
                (audit["origin"], audit["target"], audit["persona"])):
            raise ValueError("Revision identity differs from the audit.")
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
    return {
        "pair": [audit["origin"], audit["target"]],
        "revision": revisions[0]["sequence"],
        "alerts": len(audit.get("alerts", [])),
        "provider_findings": len(payload.get("provider_findings", [])),
        "evidence_reviews": len((payload["investigation"] or {}).get("submissions", [])),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(json.loads(args.packet.read_text(encoding="utf-8"))), indent=2))
    except (ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Invalid audit packet: {error}\n")
