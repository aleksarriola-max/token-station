"""Render an inspectable HTML record of the crew's evidence decisions."""
from html import escape
import json
from pathlib import Path
from urllib.parse import urlsplit



def approval_relationships(g, fund: str, role: str, proposal: str) -> str:
    """Display only graph relationships that verify the reviewed role."""
    role_types = {"auditor": "AUDITED_BY", "custodian": "CUSTODIED_BY"}
    role_type = role_types.get(role)
    if role_type is None:
        return ""
    rows = g.execute(
        "MATCH (p:Proposal {id:$proposal, status:'promoted'})-[:FOR_TASK]->(t:Task {status:'done'}) "
        "MATCH (t)-[:RESOLVES]->(f:Finding {kind:'orphan', field:$role, status:'resolved'}) "
        "MATCH (f)-[:ABOUT]->(fund:Fund {id:$fund}) "
        "MATCH (p)-[:PRODUCED_BY]->(run:Run {outcome:'success'}) "
        "MATCH (p)-[:FROM]->(s:Source) "
        "MATCH (fund)-[fact:HAS_FACT {field:$role, status:'confirmed'}]->(s) "
        f"MATCH (fund)-[bound:{role_type} {{status:'confirmed'}}]->(provider) "
        "WHERE bound.source=s.url AND bound.asOf=s.date AND fact.asOf=s.date "
        "RETURN DISTINCT t.id AS task, f.id AS finding, run.id AS run, run.agent AS agent, "
        "provider.name AS provider, s.url AS url, s.date AS effective, s.published AS published, "
        "bound.scope AS scope, p.payload AS payload ORDER BY run",
        {"fund": fund, "role": role, "proposal": proposal},
    ).data
    binding = {tuple(r[key] for key in ("task", "finding", "provider", "url", "effective", "scope"))
               for r in rows}
    unavailable = '<p class="approval-unresolved">Exact approval path unavailable.</p>'
    if len(binding) != 1:
        return unavailable
    row = rows[0]
    expected = json.loads(row["payload"])
    if (row["provider"], row["url"], row["effective"], row["scope"]) != (
        expected["value"], expected["url"], expected["as_of"], expected["scope"]
    ):
        return unavailable
    fund_node = (fund, fund.upper())
    proposal_node = (proposal, "Proposal")
    task_node = (row["task"], "Research task")
    finding_node = (row["finding"], "Finding")
    source_node = (f'{row["effective"]}::{row["url"]}', f'Source dated {row["effective"]}')
    provider_node = (row["provider"], row["provider"])
    edges = (
        *((proposal_node, "PRODUCED_BY", (r["run"], f'{r["agent"]} run')) for r in rows),
        (proposal_node, "FOR_TASK", task_node),
        (task_node, "RESOLVES", finding_node),
        (finding_node, "ABOUT", fund_node),
        (proposal_node, "FROM", source_node),
        (fund_node, "HAS_FACT", source_node),
        (fund_node, role_type, provider_node),
    )
    items = "".join(
        f'<li data-from="{escape(start[0], quote=True)}" data-edge="{edge}" '
        f'data-to="{escape(end[0], quote=True)}">'
        f'{escape(start[1])} <code>{edge}</code> {escape(end[1])}</li>'
        for start, edge, end in edges
    )
    published = f'<p>Published {escape(row["published"])}</p>' if row["published"] else ""
    return (
        f'<details class="approval-path"><summary>Graph relationships behind approval</summary>'
        f'<ol>{items}</ol>{published}</details>'
    )


def evidence_view(g, fund: str, directory: Path) -> Path:
    rows = g.execute(
        "MATCH (t:Task)-[:RESOLVES]->(f:Finding {subjectId:$fund}) "
        "OPTIONAL MATCH (p:Proposal)-[:FOR_TASK]->(t) "
        "OPTIONAL MATCH (p)-[:PRODUCED_BY]->(r:Run) "
        "OPTIONAL MATCH (p)-[:FROM]->(s:Source) "
        "RETURN f.id AS finding, f.field AS role, f.status AS finding_status, t.id AS task, "
        "t.status AS task_status, p.id AS proposal, p.status AS decision, p.payload AS payload, "
        "p.reviewReason AS reason, p.impact AS impact, r.id AS run, r.agent AS agent, s.url AS source, s.sha256 AS hash "
        "ORDER BY f.field, p.status, p.id, r.id",
        {"fund": fund},
    ).data
    if not rows:
        raise ValueError(f"no evidence tasks on record for {fund}")
    path = directory / "evidence.html"
    directory.mkdir(parents=True, exist_ok=True)
    impacts = {r["impact"] for r in rows if r["impact"]}
    overview = []
    labels = {"auditor": "Auditor on record", "auditor_funds": "Funds linked to this auditor",
              "auditor_dates": "Evidence date", "auditor_effects": "Matching auditor edges",
              "auditor_finding": "Missing-auditor finding", "custodian": "Custodian on record",
              "custody_finding": "Missing-custodian finding", "bny_custody_claim": "Saved BNY Mellon custody claim"}
    for payload in sorted(impacts):
        impact = json.loads(payload)
        columns = [impact[key] for key in ("before", "after_rejection", "after_approval")]
        retry = impact.get("after_retry")
        if retry:
            columns.append(retry)
        withdrawal = impact.get("after_withdrawal")
        if withdrawal:
            columns.append(withdrawal)
        table_rows = []
        for key, label in labels.items():
            values = [", ".join(col[key]) or "None on record" if isinstance(col.get(key), list)
                      else str(col.get(key, "Not recorded")) for col in columns]
            table_rows.append(f'<tr><th scope="row">{escape(label)}</th>'
                              + "".join(f"<td>{escape(value)}</td>" for value in values) + "</tr>")
        overview.append(
            '<section><h2>What changed after review?</h2>'
            '<div class="scroll"><table><thead><tr><th scope="col">Graph result</th>'
            '<th scope="col">Before</th><th scope="col">After rejection</th>'
            '<th scope="col">After approval</th>'
            + ('<th scope="col">After approval retry</th>' if retry else '')
            + ('<th scope="col">After simulated withdrawal</th>' if withdrawal else '')
            + '</tr></thead>'
            f'<tbody>{"".join(table_rows)}</tbody></table></div></section>'
        )
    cards = []
    seen = set()
    for row in rows:
        key = (row["task"], row["proposal"])
        if key in seen:
            continue
        seen.add(key)
        candidate = json.loads(row["payload"]) if row["payload"] else {}
        url = row["source"] or candidate.get("url", "")
        source_link = ""
        if urlsplit(url).scheme == "https" and urlsplit(url).hostname:
            source_link = f'<a href="{escape(url, quote=True)}">Open source document</a>'
        details = {
            "Finding": f"{row['finding']} · {row['finding_status']}",
            "Task": f"{row['task']} · {row['task_status']}",
            "Proposal": row["proposal"] or "Unknown · no proposal on record",
            "Source location": candidate.get("location"),
            "Evidence date": candidate.get("as_of"),
            "Run": f"{row['agent']} · {row['run']}" if row["run"] else None,
            "Document SHA-256": row["hash"],
        }
        trail = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in details.items() if v)
        title = escape(f"{row['role'].title()} · {(row['decision'] or 'unknown').title()}")
        reason = escape(row["reason"] or "No verified resolution is recorded.")
        candidate_line = escape(f"{candidate['value']} · proposed as {candidate['role']}") if candidate else ""
        path_details = ""
        if row["decision"] == "promoted":
            path_details = approval_relationships(g, fund, row["role"], row["proposal"])
        elif row["decision"] == "withdrawn":
            path_details = '<p class="approval-unresolved">Exact approval path unavailable.</p>'
        cards.append(f"<section><h2>{title}</h2><p>{reason}</p><p>{candidate_line}</p>"
                     f"<dl>{trail}</dl>{source_link}{path_details}</section>")
    path.write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{escape(fund.upper())} evidence audit</title>'
        '<style>body{background:#f0f4f3;color:#142822;font:16px/1.5 system-ui;margin:0}'
        'main{max-width:850px;margin:auto;padding:40px 20px}section{background:white;border:1px solid #c9d7d2;'
        'border-radius:12px;padding:20px;margin:16px 0}h2{margin:0;font-size:1.2rem}'
        'dl{display:grid;grid-template-columns:minmax(100px,155px) minmax(0,1fr);gap:8px}'
        'dt{font-weight:650}dd{margin:0;overflow-wrap:anywhere}a{color:#09614b}'
        '.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;margin-top:1em}'
        'th,td{text-align:left;vertical-align:top;padding:.55rem;border-bottom:1px solid #c9d7d2}'
        '.approval-path{margin-top:1em;border-top:1px solid #c9d7d2;padding-top:.85em}'
        '.approval-path summary{cursor:pointer;font-weight:650}.approval-path li{margin:.25em 0}</style>'
        f'<main><h1>{escape(fund.upper())} evidence audit</h1>{"".join(overview)}{"".join(cards)}</main></html>',
        encoding="utf-8",
    )
    return path



def main() -> None:
    import argparse
    from shutil import copyfile
    from tempfile import TemporaryDirectory

    import relate

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--fund", required=True)
    parser.add_argument("--reports", type=Path, required=True)
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("database file does not exist")
    with TemporaryDirectory() as temp:
        path = Path(temp) / "view.rl"
        copyfile(args.database, path)
        graph = relate.Database(str(path))
        try:
            print(evidence_view(graph, args.fund.lower(), args.reports))
        finally:
            graph.close()


if __name__ == "__main__":
    main()
