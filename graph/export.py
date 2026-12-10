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


def triplets(props, skip=()):
    """Group a node's flat properties into {field: {value, status, asOf, source}} using the seed's _status/_asOf/_source suffixes."""
    out = {}
    for k, v in props.items():
        if k in skip or k.endswith(("_status", "_asOf", "_source")):
            continue
        if f"{k}_source" in props:
            out[k] = {"value": v, "status": props.get(f"{k}_status", "confirmed"), "asOf": props.get(f"{k}_asOf"), "source": props.get(f"{k}_source")}
    return out


def fund_anatomy(g, fid):
    """Everything the Anatomy page shows for one fund. Pure graph data; gaps stay None and render as fog."""
    node = g.execute("MATCH (f:Fund {id:$f}) RETURN f", {"f": fid}).data[0]["f"].properties
    def edges(rel, label):
        return g.execute(f"MATCH (f:Fund {{id:$f}})-[r:{rel}]->(n:{label}) RETURN n.name AS name, r.status AS status, r.asOf AS asOf, r.source AS source", {"f": fid}).data
    win = g.execute("MATCH (f:Fund {id:$f})-[:REDEEMS_VIA]->(w:RedemptionWindow) RETURN w", {"f": fid}).data
    holdings = g.execute("MATCH (f:Fund {id:$f})-[h:HOLDS]->(a:Asset)-[:ISSUED_BY]->(o:Obligor) RETURN o.name AS obligor, a.category AS category, sum(h.marketValueUsd) AS usd, max(h.asOf) AS asOf, max(h.source) AS source", {"f": fid}).data
    tot = sum(h["usd"] for h in holdings)
    by = {}
    for h in holdings:
        d = by.setdefault(h["obligor"], {"obligor": h["obligor"], "usd": 0, "classes": [], "asOf": h["asOf"], "source": h["source"]})
        d["usd"] += h["usd"]; d["classes"].append(h["category"])
    hold = sorted(by.values(), key=lambda d: -d["usd"])
    for d in hold:
        d["share_pct"] = round(100 * d["usd"] / tot, 2)
    apy = g.execute("MATCH (f:Fund {id:$f})-[:HAS_METRIC]->(m:Metric {name:'apy_defillama'}) RETURN m.value AS v, m.asOf AS asOf, m.source AS source", {"f": fid}).data
    fees = g.execute("MATCH (f:Fund {id:$f})-[:CHARGES]->(t:FeeTier) RETURN t.kind AS kind, t.ratePct AS ratePct, t.appliesTo AS scope, t.status AS status, t.asOf AS asOf, t.source AS source", {"f": fid}).data
    return {
        "name": node.get("name"), "issuer": node.get("issuer_text"), "legal": node.get("legal_structure"), "aum": node.get("aum_usd"), "aumAsOf": node.get("aum_asOf"), "aumSource": node.get("aum_source"),
        "underlying": node.get("underlying_text"), "apy": apy[0] if apy else None,
        "chains": edges("ON_CHAIN", "Chain"), "agent": edges("TRANSFER_AGENT_IS", "TransferAgent"), "custodian": edges("CUSTODIED_BY", "Custodian"),
        "administrator": edges("ADMINISTERED_BY", "Administrator"), "auditor": edges("AUDITED_BY", "Auditor"),
        "eligibility": g.execute("MATCH (f:Fund {id:$f})-[r:REQUIRES]->(e:Eligibility) RETURN e.who AS who, r.status AS status, r.asOf AS asOf, r.source AS source", {"f": fid}).data,
        "fees": fees, "redemption": triplets(win[0]["w"].properties, skip=("fundId",)) if win else {},
        "facts": triplets(node, skip=()), "holdings": hold, "holdingsTotal": tot or None, "holdingsAsOf": node.get("holdings_asOf"), "wam": node.get("holdings_wam_days"),
    }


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
    anatomy = {f["id"]: fund_anatomy(g, f["id"]) for f in funds}
    out = {"anatomy": anatomy, "generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "note": "Exported from data/tokenstation.rl. Blast numbers computed by graph/xray.py. A missing edge means unknown, not unaffected.", "nodes": nodes, "edges": edges, "blast": blast}
    path = os.path.join(ROOT, "public", "graph.json")
    json.dump(out, open(path, "w"), indent=1, default=str)
    print(f"wrote public/graph.json: {len(nodes)} nodes, {len(edges)} edges, {len(blast)} blast radii")


if __name__ == "__main__":
    main()
