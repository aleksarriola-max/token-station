"""X-ray: graph-native analyses that are not question answering.

  python graph/xray.py blast "The Bank of New York Mellon"   dependents of a node: funds, AUM at stake, what is unknown
  python graph/xray.py record "The Bank of New York Mellon"  blast + store it as a Claim node linked to what it used
  python graph/xray.py claims                                 list stored claims and what they are about
  python graph/xray.py recheck                                recompute each claim from the current graph; flag STALE ones

A Claim is a node in the same Relate store: (Claim)-[:ABOUT]->(node), (Claim)-[:USED {asOf}]->(Source).
It keeps a fingerprint of its verified numbers, so when facts or metrics change, recheck finds exactly which claims to retire.
"""
from __future__ import annotations
import datetime as dt, hashlib, json, sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import queries as Q

PROVIDER = {"Custodian": "CUSTODIED_BY", "Auditor": "AUDITED_BY", "Administrator": "ADMINISTERED_BY", "TransferAgent": "TRANSFER_AGENT_IS", "Chain": "ON_CHAIN", "Issuer": "ISSUED_BY"}


def find_node(g, name):
    for label in [*PROVIDER, "Obligor", "Eligibility"]:
        key = "who" if label == "Eligibility" else "name"
        if g.execute(f"MATCH (n:{label} {{{key}:$n}}) RETURN n LIMIT 1", {"n": name}).data:
            return label, key
    return None, None


def blast(g, name, role=None, *, label=None):
    """What depends on this node? Everything is recomputed here in code from raw rows. `role` (or `label`) picks one node label when a name has several."""
    label = label or role
    if label is None:
        label, _ = find_node(g, name)
    if not label:
        return {"error": f"no node named '{name}'"}
    allf = g.execute("MATCH (f:Fund) RETURN f.id AS id, f.aum_usd AS aum, f.aum_asOf AS asOf").data
    total = sum(f["aum"] for f in allf if f["aum"])
    if label == "Obligor":
        rows = g.execute(
            "MATCH (f:Fund)-[h:HOLDS]->(:Asset)-[:ISSUED_BY]->(o:Obligor {name:$n}) "
            "RETURN f.id AS fund, sum(h.marketValueUsd) AS usd, max(h.asOf) AS asOf, max(h.source) AS source, f.holdings_total_usd AS fundTotal", {"n": name}).data
        deps = [{"fund": r["fund"], "exposure_usd": r["usd"], "share_of_fund_holdings_pct": round(100 * r["usd"] / r["fundTotal"], 2), "asOf": r["asOf"], "source": r["source"], "status": "confirmed"} for r in rows]
        covered = {f["id"] for f in g.execute("MATCH (f:Fund) WHERE f.holdings_total_usd IS NOT NULL RETURN f.id AS id").data}
        unknown = [f["id"] for f in allf if f["id"] not in covered]
        return {"node": name, "kind": label, "dependents": deps, "unknown_funds": unknown, "unknown_reason": "no sourced positions for these funds", "total_exposure_usd": sum(d["exposure_usd"] for d in deps)}
    if label == "Eligibility":
        rows = g.execute("MATCH (f:Fund)-[r:REQUIRES]->(e:Eligibility {who:$n}) RETURN f.id AS fund, r.status AS status, r.asOf AS asOf, r.source AS source", {"n": name}).data
        return {"node": name, "kind": label, "dependents": rows, "unknown_funds": [f["id"] for f in allf if f["id"] not in {r["fund"] for r in rows}], "unknown_reason": "eligibility relationship is missing"}
    rel = PROVIDER[label]
    rows = g.execute(
        f"MATCH (f:Fund)-[r:{rel}]->(n:{label} {{name:$n}}) RETURN f.id AS fund, f.aum_usd AS aum, f.aum_asOf AS aumAsOf, r.status AS status, r.asOf AS asOf, r.source AS source", {"n": name}).data
    on_rec = {r["fund"] for r in rows}
    deps = [{"fund": r["fund"], "aum_usd": r["aum"], "status": r["status"], "asOf": r["asOf"], "source": r["source"]} for r in rows]
    at_stake = sum(d["aum_usd"] or 0 for d in deps)
    unconf = sum(d["aum_usd"] or 0 for d in deps if d["status"] != "confirmed")
    # funds with no edge of this kind on record: we do not know, which is different from "not affected"
    unknown = [f["id"] for f in allf if f["id"] not in on_rec]
    out = {"node": name, "kind": label, "dependents": deps, "aum_at_stake_usd": at_stake, "share_of_total_aum_pct": round(100 * at_stake / total, 1) if total else None,
           "of_which_unconfirmed_usd": unconf, "total_aum_usd": total, "unknown_funds": unknown, "unknown_aum_usd": sum(f["aum"] or 0 for f in allf if f["id"] in unknown),
           "unknown_reason": f"no {rel} edge on record, so these funds may or may not depend on {name}"}
    return out


CLAIM_INPUT_KEYS = {"dependents", "aum_at_stake_usd", "total_exposure_usd", "unknown_funds", "total_aum_usd"}


def claim_inputs(b):
    inputs = {key: b[key] for key in CLAIM_INPUT_KEYS if key in b}
    if "dependents" in inputs:
        inputs["dependents"] = sorted(inputs["dependents"], key=lambda row: (row["fund"], json.dumps(row, sort_keys=True)))
    if "unknown_funds" in inputs:
        inputs["unknown_funds"] = sorted(inputs["unknown_funds"])
    return inputs


def fingerprint(b, *, legacy=False):
    inputs = {key: value for key, value in b.items() if key in CLAIM_INPUT_KEYS} if legacy else claim_inputs(b)
    return hashlib.sha256(json.dumps(inputs, sort_keys=True, default=str).encode()).hexdigest()[:16]


def changed_inputs(previous, current):
    changes = []
    for key in sorted(previous.keys() | current.keys()):
        if key == "dependents":
            old = {row["fund"]: row for row in previous.get(key, [])}
            new = {row["fund"]: row for row in current.get(key, [])}
            for fund in sorted(old.keys() | new.keys()):
                if old.get(fund) != new.get(fund):
                    changes.append({"input": f"dependent:{fund}", "before": old.get(fund), "after": new.get(fund)})
        elif previous.get(key) != current.get(key):
            changes.append({"input": key, "before": previous.get(key), "after": current.get(key)})
    return changes


def render(b):
    if "error" in b:
        return b["error"]
    L = [f"Blast radius of {b['node']} ({b['kind']})"]
    for d in b["dependents"]:
        v = d.get("aum_usd") or d.get("exposure_usd")
        L.append(f"  {d['fund']:6} {('$%.2fB' % (v/1e9) if v and v >= 1e9 else '$%.0fM' % (v/1e6)) if v else 'n/a':>9}  {(d.get('status') or 'unknown'):12} as of {d['asOf']}")
    if "aum_at_stake_usd" in b:
        L.append(f"  at stake: ${b['aum_at_stake_usd']/1e9:.2f}B = {b['share_of_total_aum_pct']}% of ${b['total_aum_usd']/1e9:.2f}B (of which unconfirmed: ${b['of_which_unconfirmed_usd']/1e9:.2f}B)")
    if "total_exposure_usd" in b:
        L.append(f"  total exposure across funds with sourced positions: ${b['total_exposure_usd']/1e6:.0f}M")
    if b["unknown_funds"]:
        L.append(f"  UNKNOWN: {', '.join(b['unknown_funds'])} ({b['unknown_reason']})")
    return "\n".join(L)


def record(g, name):
    b = blast(g, name)
    if "error" in b:
        return b
    cid = f"blast:{name}"
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    g.execute("MATCH (c:Claim {id:$id}) DETACH DELETE c", {"id": cid})
    used = [{"url": d["source"], "asOf": d["asOf"]} for d in b["dependents"] if d.get("source")]
    g.execute("CREATE (c:Claim {id:$id, kind:'blast', subject:$n, computedAt:$t, fingerprint:$fp, text:$txt, funds:$funds, used:$used, payload:$payload})",
              {"id": cid, "n": name, "t": now, "fp": fingerprint(b), "txt": render(b), "funds": json.dumps([d["fund"] for d in b["dependents"]]), "used": json.dumps(used), "payload": json.dumps(claim_inputs(b), sort_keys=True)})
    label, key = find_node(g, name)
    g.execute(f"MATCH (c:Claim {{id:$id}}), (n:{label} {{{key}:$n}}) MERGE (c)-[:ABOUT]->(n)", {"id": cid, "n": name})
    for d in b["dependents"]:
        g.execute("MATCH (c:Claim {id:$id}), (f:Fund {id:$f}) MERGE (c)-[:ABOUT]->(f)", {"id": cid, "f": d["fund"]})
        if d.get("source"):
            g.execute("MATCH (c:Claim {id:$id}), (s:Source {url:$u, date:$d}) MERGE (c)-[:USED {asOf:$d}]->(s)", {"id": cid, "u": d["source"], "d": d["asOf"]})
    return b


def restore(g, saved):
    """Re-create Claim nodes after a graph rebuild with their OLD fingerprints, so recheck can see what changed."""
    for c in saved:
        g.execute("CREATE (c:Claim {id:$id, kind:$k, subject:$s, computedAt:$t, fingerprint:$fp, text:$txt, funds:$funds, used:$used, payload:$payload})",
                  {"id": c["id"], "k": c["kind"], "s": c["subject"], "t": c["at"], "fp": c["fp"], "txt": c["text"], "funds": c["funds"], "used": c["used"], "payload": c["payload"]})
        label, key = find_node(g, c["subject"])
        if label:
            g.execute(f"MATCH (c:Claim {{id:$id}}), (n:{label} {{{key}:$n}}) MERGE (c)-[:ABOUT]->(n)", {"id": c["id"], "n": c["subject"]})
        for f in json.loads(c["funds"] or "[]"):
            g.execute("MATCH (c:Claim {id:$id}), (f:Fund {id:$f}) MERGE (c)-[:ABOUT]->(f)", {"id": c["id"], "f": f})
        for u in json.loads(c["used"] or "[]"):
            g.execute("MATCH (c:Claim {id:$id}), (s:Source {url:$u, date:$d}) MERGE (c)-[:USED {asOf:$d}]->(s)", {"id": c["id"], "u": u["url"], "d": u["asOf"]})


def saved_claims(g):
    return g.execute("MATCH (c:Claim) RETURN c.id AS id, c.kind AS kind, c.subject AS subject, c.computedAt AS at, c.fingerprint AS fp, c.text AS text, c.funds AS funds, c.used AS used, c.payload AS payload").data


def recheck(g):
    out = []
    for c in g.execute("MATCH (c:Claim {kind:'blast'}) RETURN c.id AS id, c.kind AS kind, c.subject AS subject, c.fingerprint AS fp, c.computedAt AS at, c.payload AS payload").data:
        b = blast(g, c["subject"])
        now_fp = fingerprint(b, legacy=not c["payload"]) if "error" not in b else None
        status = "FRESH" if now_fp == c["fp"] else "STALE"
        changes = changed_inputs(json.loads(c["payload"]), claim_inputs(b)) if c["payload"] else []
        out.append({**c, "status": status, "now": now_fp, "changes": changes})
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    g = Q.open_db()
    if cmd == "blast":
        print(render(blast(g, sys.argv[2])))
    elif cmd == "record":
        print(render(record(g, sys.argv[2])))
        print(f"stored as Claim 'blast:{sys.argv[2]}' in data/tokenstation.rl")
    elif cmd == "claims":
        for r in g.execute("MATCH (c:Claim)-[:ABOUT]->(n) RETURN c.id AS claim, c.computedAt AS at, collect(coalesce(n.name, n.id, n.who)) AS about").data:
            print(r)
    elif cmd == "recheck":
        for r in recheck(g):
            print(f"{r['status']:5} {r['id']} (computed {r['at']})")
            for change in r["changes"]:
                print(f"  {change['input']}: {json.dumps(change['before'])} → {json.dumps(change['after'])}")
    else:
        print(__doc__)
