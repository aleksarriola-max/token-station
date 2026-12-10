"""Detect evidence gaps and reconcile the Auditor's open findings."""
from collections import defaultdict
from datetime import date, timedelta

from .researcher import enqueue
from .common import finish_run, start_run, timestamp, upsert_finding

SEVERITY = {"conflicting": "high", "unconfirmed": "medium", "orphan": "medium",
            "stale": "medium", "single_source": "low"}


def audit(g, as_of: date, stale_days: int = 90) -> list[dict]:
    if stale_days < 0:
        raise ValueError("stale_days must be nonnegative")
    cutoff = (as_of - timedelta(days=stale_days)).isoformat()
    run = start_run(g, "Auditor", {"asOf": as_of.isoformat(), "staleDays": stale_days})
    try:
        detections = defaultdict(set)
        projection = " RETURN f.id AS fund, h.field AS field, s.url AS url, h.asOf AS date"
        match = "MATCH (f:Fund)-[h:HAS_FACT]->(s:Source) "
        for kind in ("conflicting", "unconfirmed", "stale", "single_source"):
            if kind == "single_source":
                rows = g.execute(
                    match + "WITH f.id AS fund, h.field AS field, count(DISTINCT s.url) AS sources, "
                    "min(s.url) AS url, max(h.asOf) AS date WHERE sources = 1 "
                    "RETURN fund, field, url, date"
                ).data
            else:
                predicate = "h.asOf < $cutoff" if kind == "stale" else "h.status = $status"
                rows = g.execute(match + "WHERE " + predicate + projection,
                                 {"cutoff": cutoff, "status": kind}).data
            for row in rows:
                detections[kind, row["fund"], row["field"]].add((row["url"], row["date"]))
        for role, edge in (("custodian", "CUSTODIED_BY"), ("auditor", "AUDITED_BY")):
            rows = g.execute(
                f"MATCH (f:Fund) OPTIONAL MATCH (f)-[:{edge}]->(p) "
                "WITH f, count(p) AS edges WHERE edges = 0 RETURN f.id AS fund"
            ).data
            for row in rows:
                detections["orphan", row["fund"], role]
        findings = []
        for (kind, fund, field), sources in sorted(detections.items()):
            text = f"{fund.upper()} / {field}: {kind.replace('_', ' ')}. Independent confirmation is unknown."
            if kind == "orphan":
                text = f"{fund.upper()} / {field}: unknown. No relationship is on record."
            finding = upsert_finding(g, run, kind, ("Fund", fund), text, SEVERITY[kind],
                                     sorted(sources), field=field)
            if kind == "orphan":
                enqueue(g, run, finding)
            findings.append({"id": finding, "kind": kind, "fund": fund, "field": field,
                             "severity": SEVERITY[kind]})
        active = {f["id"] for f in findings}
        rows = g.execute(
            "MATCH (f:Finding)-[:PRODUCED_BY]->(:Run {agent:'Auditor'}) "
            "WHERE f.status <> 'resolved' RETURN DISTINCT f.id AS id"
        ).data
        for row in rows:
            if row["id"] not in active:
                g.execute("MATCH (f:Finding {id:$id}) SET f.status='resolved', f.resolvedAt=$now",
                          {"id": row["id"], "now": timestamp()})
        finish_run(g, run)
        return sorted(findings, key=lambda f: (("high", "medium", "low").index(f["severity"]),
                                               f["kind"], f["fund"], f["field"]))
    except Exception:
        finish_run(g, run, "failed")
        raise
