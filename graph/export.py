"""Export the dependency graph for the web UI: public/graph.json.
Nodes and edges come from Relate; every blast-radius number is computed by graph/xray.py (plain code), not in the browser.
Run: python graph/export.py
"""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import queries as Q, xray

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = ["Custodian", "Auditor", "Administrator", "TransferAgent", "Chain", "Obligor"]
REL = {"Custodian": "CUSTODIED_BY", "Auditor": "AUDITED_BY", "Administrator": "ADMINISTERED_BY", "TransferAgent": "TRANSFER_AGENT_IS", "Chain": "ON_CHAIN"}


def main():
    g = Q.open_db()
    nodes, edges = [], []
    funds = g.execute("MATCH (f:Fund) RETURN f.id AS id, f.name AS name, f.aum_usd AS aum, f.aum_asOf AS asOf").data
    for f in funds:
        nodes.append({"id": f["id"], "label": f["id"].upper(), "kind": "Fund", "name": f["name"], "aum": f["aum"], "asOf": f["asOf"]})
    blast, seen = {}, {}
    for kind in KINDS:
        for n in g.execute(f"MATCH (n:{kind}) RETURN n.name AS name").data:
            name = n["name"]  # one node per organisation, even if it holds several roles (BNY Mellon is custodian and administrator)
            if name not in seen:
                seen[name] = {"id": name, "label": name, "kind": kind, "roles": []}
                nodes.append(seen[name])
            seen[name]["roles"].append(kind)
            b = xray.blast(g, name)  # blast() resolves the first matching role; per-role below
            blast.setdefault(name, [])
        if kind in REL:
            for e in g.execute(f"MATCH (f:Fund)-[r:{REL[kind]}]->(n:{kind}) RETURN f.id AS f, n.name AS n, r.status AS status, r.asOf AS asOf, r.source AS source").data:
                edges.append({"from": e["f"], "to": e["n"], "type": REL[kind], "status": e["status"], "asOf": e["asOf"], "source": e["source"]})
    for e in g.execute("MATCH (f:Fund)-[h:HOLDS]->(:Asset)-[:ISSUED_BY]->(o:Obligor) RETURN f.id AS f, o.name AS n, sum(h.marketValueUsd) AS usd, max(h.asOf) AS asOf, max(h.source) AS source").data:
        edges.append({"from": e["f"], "to": e["n"], "type": "HOLDS", "status": "confirmed", "usd": e["usd"], "asOf": e["asOf"], "source": e["source"]})
    for name in blast:  # one blast radius per role, each computed by xray
        for role in seen[name]["roles"]:
            blast[name].append(xray.blast(g, name, role))
    out = {"generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "note": "Exported from data/tokenstation.rl. Blast numbers computed by graph/xray.py. A missing edge means unknown, not unaffected.", "nodes": nodes, "edges": edges, "blast": blast}
    path = os.path.join(ROOT, "public", "graph.json")
    json.dump(out, open(path, "w"), indent=1, default=str)
    print(f"wrote public/graph.json: {len(nodes)} nodes, {len(edges)} edges, {len(blast)} blast radii")


if __name__ == "__main__":
    main()
