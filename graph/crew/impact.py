"""Compare the graph's answers before and after review."""
from graph import xray

BASELINE = "The Bank of New York Mellon"


def state(g, fund: str, provider: str) -> dict:
    rows = g.execute(
        "MATCH (f:Fund {id:$fund}) "
        "OPTIONAL MATCH (f)-[a:AUDITED_BY]->(auditor:Auditor) "
        "OPTIONAL MATCH (f)-[c:CUSTODIED_BY]->(custodian:Custodian) "
        "RETURN auditor.name AS auditor, a.status AS auditorStatus, a.asOf AS auditorDate, "
        "a.source AS auditorSource, custodian.name AS custodian, c.status AS custodyStatus",
        {"fund": fund},
    ).data
    audit_path = g.execute(
        "MATCH (a:Auditor {name:$provider})<-[:AUDITED_BY]-(f:Fund) "
        "RETURN DISTINCT f.id AS id ORDER BY id", {"provider": provider},
    ).data
    edges = g.execute(
        "MATCH (:Fund {id:$fund})-[r:AUDITED_BY]->(:Auditor {name:$provider}) "
        "RETURN count(r) AS count", {"fund": fund, "provider": provider},
    ).data
    findings = g.execute(
        "MATCH (f:Finding {subjectId:$fund, kind:'orphan'}) "
        "RETURN f.field AS role, f.status AS status", {"fund": fund},
    ).data
    if not rows:
        raise ValueError(f"unknown fund {fund}")
    return {
        "auditor": sorted({r["auditor"] for r in rows if r["auditor"]}) or ["Unknown"],
        "auditor_dates": sorted({r["auditorDate"] for r in rows if r["auditorDate"]}),
        "auditor_sources": sorted({r["auditorSource"] for r in rows if r["auditorSource"]}),
        "auditor_effects": edges[0]["count"],
        "auditor_funds": [r["id"].upper() for r in audit_path],
        "custodian": sorted({r["custodian"] for r in rows if r["custodian"]}) or ["Unknown"],
        "auditor_finding": next((r["status"] for r in findings if r["role"] == "auditor"), "No finding"),
        "custody_finding": next((r["status"] for r in findings if r["role"] == "custodian"), "No finding"),
        "bny_custody_claim": next(
            r["status"] for r in xray.recheck(g) if r["id"] == f"blast:{BASELINE}"
        ),
    }
