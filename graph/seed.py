"""Build data/tokenstation.rl, the Relate graph that unites Token Station and the True-Cost Switcher.

Reads only curated, sourced data:
  - Token Station: d1/migrations + d1/oneline/seed.sql, replayed into an in-memory SQLite exactly as the live D1 was built.
  - Token Station live metrics snapshot: data/snapshots/2026-12-09-metrics.json (AUM from DefiLlama).
  - True-Cost Switcher: switcher/migrations (instruments, venue fees, tax rule), replayed the same way.
Nothing is invented. A fact with no source is not loaded. Rebuild: python graph/seed.py
"""
import glob, json, os, sqlite3, sys
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from stat import S_IMODE
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

import relate

if __package__:
    from .seed_history import restore_history
else:
    from seed_history import restore_history

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "tokenstation.rl")


def replay_token_station() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    files = sorted(glob.glob(os.path.join(ROOT, "d1", "migrations", "*.sql")))
    db.executescript(open(files[0]).read())
    db.executescript(open(os.path.join(ROOT, "d1", "oneline", "seed.sql")).read())
    for f in files[1:]:
        db.executescript(open(f).read())
    return db


def replay_switcher() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    for f in sorted(glob.glob(os.path.join(ROOT, "switcher", "migrations", "*.sql"))):
        db.executescript(open(f).read())
    return db


def publisher(url: str) -> str:
    return urlparse(url).netloc.replace("www.", "")


def build(g) -> int:
    run = g.execute
    ts = replay_token_station()
    sw = replay_switcher()
    metrics = []  # every dated snapshot in data/snapshots/*-metrics.json, oldest first
    for mp in sorted(glob.glob(os.path.join(ROOT, "data", "snapshots", "*-metrics.json"))):
        metrics += json.load(open(mp))["rows"]
    sources: set[tuple[str, str]] = set()

    def source(url: str, date: str) -> None:
        if (url, date) in sources:
            return
        sources.add((url, date))
        run("MERGE (s:Source {url:$u, date:$d}) SET s.publisher=$p", {"u": url, "d": date, "p": publisher(url)})

    def link_fact(label: str, node_id: str, field: str, status: str, url: str, date: str,
                  **details) -> None:
        source(url, date)
        run(
            f"MATCH (n:{label} {{id:$id}}), (s:Source {{url:$u, date:$d}}) "
            "MERGE (n)-[h:HAS_FACT {field:$f}]->(s) SET h.status=$st, h.asOf=$d, "
            "h.provider=$provider, h.scope=$scope, h.periodOnly=$periodOnly",
            {"id": node_id, "u": url, "d": date, "f": field, "st": status,
             "provider": None, "scope": None, "periodOnly": None, **details},
        )

    roles = {"custodian": ("Custodian", "CUSTODIED_BY"), "auditor": ("Auditor", "AUDITED_BY"),
             "transfer_agent": ("TransferAgent", "TRANSFER_AGENT_IS"),
             "administrator": ("Administrator", "ADMINISTERED_BY")}

    def provider(fund, field, name, status, url, day, scope=None, period_only=False):
        label, edge = roles[field]
        link_fact("Fund", fund, field, status, url, day, provider=name, scope=scope, periodOnly=period_only)
        run(f"MERGE (x:{label} {{name:$name}})", {"name": name})
        run(
            f"MATCH (f:Fund {{id:$fund}}), (x:{label} {{name:$name}}) MERGE (f)-[r:{edge}]->(x) "
            "ON CREATE SET r.asOf=$day WITH r WHERE r.asOf <= $day "
            "SET r.status=$status, r.asOf=$day, r.source=$url, r.scope=$scope, r.periodOnly=$periodOnly",
            {"fund": fund, "name": name, "status": status, "day": day, "url": url,
             "scope": scope, "periodOnly": period_only},
        )

    # ---- Token Station: twins and products -------------------------------------------------
    for t in ts.execute("SELECT * FROM twins"):
        run("MERGE (e:Instrument:ETF {id:$id}) SET e.name=$name, e.ticker=$ticker", {"id": t["id"], "name": t["name"], "ticker": t["ticker"]})
    for t in ts.execute("SELECT * FROM twin_metrics"):
        source(t["source_url"], t["as_of"])
        run(
            "MATCH (e:ETF {id:$id}) SET e.metric_" + t["metric"] + "=$v, e.metric_" + t["metric"] + "_asOf=$d",
            {"id": t["twin_id"], "v": t["value"], "d": t["as_of"]},
        )
        link_fact("ETF", t["twin_id"], t["metric"], "confirmed", t["source_url"], t["as_of"])
    for p in ts.execute("SELECT * FROM products"):
        run(
            "MERGE (f:Instrument:Fund {id:$id}) SET f.name=$name, f.symbols=$sym, f.issuer_text=$iss, f.inScopeSince=$since, f.kind='tokenized fund'",
            {"id": p["id"], "name": p["name"], "sym": json.loads(p["symbols"]), "iss": p["issuer"], "since": p["in_scope_since"]},
        )
        run("MERGE (i:Issuer {name:$n})", {"n": p["issuer"]})
        run("MATCH (f:Fund {id:$id}), (i:Issuer {name:$n}) MERGE (f)-[:ISSUED_BY]->(i)", {"id": p["id"], "n": p["issuer"]})
        if p["twin_id"]:
            run("MATCH (f:Fund {id:$id}), (e:ETF {id:$t}) MERGE (f)-[:TWIN_OF]->(e)", {"id": p["id"], "t": p["twin_id"]})

    # ---- Token Station: current facts ------------------------------------------------------
    for f in ts.execute("SELECT * FROM facts WHERE superseded_at IS NULL ORDER BY id"):
        pid, field, status, url, date = f["product_id"], f["field"], f["status"], f["source_url"], f["retrieved_at"]
        try:
            val = json.loads(f["value"])
        except Exception:
            val = f["value"]
        if field in roles:
            provider(pid, field, val, status, url, date, f["scope"])
            continue
        link_fact("Fund", pid, field, status, url, date)
        base = {"id": pid, "st": status, "d": date, "u": url, "scope": f["scope"]}
        if field == "chains":
            for c in val:
                run("MERGE (c:Chain {name:$n})", {"n": c})
                run("MATCH (f:Fund {id:$id}), (c:Chain {name:$n}) MERGE (f)-[r:ON_CHAIN]->(c) SET r.status=$st, r.asOf=$d, r.source=$u", {**base, "n": c})
        elif field == "eligibility":
            for who in val:
                run("MERGE (e:Eligibility {who:$w})", {"w": who})
                run("MATCH (f:Fund {id:$id}), (e:Eligibility {who:$w}) MERGE (f)-[r:REQUIRES]->(e) SET r.status=$st, r.asOf=$d, r.source=$u", {**base, "w": who})
        elif field in ("fee_pct", "performance_fee_pct_of_yield", "redemption_fee_pct", "subscription_fee_pct"):
            num = val["value"] if isinstance(val, dict) else val
            run(
                "MATCH (f:Fund {id:$id}) CREATE (f)-[:CHARGES]->(t:FeeTier {kind:$k, ratePct:$v, appliesTo:$scope, unit:$unit, status:$st, asOf:$d, source:$u})",
                {**base, "k": field, "v": float(num), "unit": f["unit"]},
            )
        elif field in ("settlement_speed", "redemption_cutoff", "redemption_limit", "redemption_route", "redemption_route_standard", "redeem_24x7", "redemption_business_days_only", "circle_usdc_offramp"):
            run("MATCH (f:Fund {id:$id}) MERGE (f)-[:REDEEMS_VIA]->(w:RedemptionWindow {fundId:$id})", base)
            run(f"MATCH (w:RedemptionWindow {{fundId:$id}}) SET w.{field}=$v, w.{field}_status=$st, w.{field}_asOf=$d, w.{field}_source=$u", {**base, "v": val if isinstance(val, (str, bool, int, float)) else json.dumps(val)})
        elif field == "underlying":
            run("MATCH (f:Fund {id:$id}) SET f.underlying_text=$v, f.underlying_status=$st, f.underlying_asOf=$d, f.underlying_source=$u", {**base, "v": val})
        elif field == "legal_structure":
            run("MATCH (f:Fund {id:$id}) SET f.legal_structure=$v", {**base, "v": val})
        else:
            # Other curated facts stay on the fund as dated, sourced properties.
            key = f"fact_{field}" + (f"_{sha256(f['scope'].encode()).hexdigest()[:12]}" if f["scope"] else "")
            run(f"MATCH (f:Fund {{id:$id}}) SET f.{key}=$v, f.{key}_status=$st, f.{key}_asOf=$d, f.{key}_source=$u", {**base, "v": val if isinstance(val, (str, bool, int, float)) else json.dumps(val)})

    # ---- Token Station: metrics snapshot ---------------------------------------------------
    for m in metrics:
        d = m["fetched_at"][:10]
        source(m["source_url"], d)
        run(
            "MATCH (f:Fund {id:$id}) CREATE (f)-[:HAS_METRIC]->(x:Metric {name:$n, value:$v, asOf:$d, source:$u, provider:$p})",
            {"id": m["product_id"], "n": m["metric"], "v": m["value"], "d": d, "u": m["source_url"], "p": m["source"]},
        )
        if m["metric"] == "aum_usd":  # later snapshots overwrite, so the node shows the latest
            run("MATCH (f:Fund {id:$id}) SET f.aum_usd=$v, f.aum_asOf=$d, f.aum_source=$u", {"id": m["product_id"], "v": m["value"], "d": d, "u": m["source_url"]})

    # ---- Switcher: instruments, venues, tax rule -------------------------------------------
    MAP = {"BUIDL": "buidl", "SGOV": "sgov"}  # the same real-world products as in Token Station
    TYPE_LABEL = {"crypto": "Crypto", "etf": "ETF", "mutual_fund": "MutualFund", "tokenized_fund": "Fund"}
    for r in sw.execute("SELECT * FROM curated_records WHERE record_type='instrument'"):
        d = json.loads(r["data"])
        nid = MAP.get(r["key"], r["key"].lower())
        label = TYPE_LABEL[d["instrument_type"]]
        run(
            f"MERGE (n:Instrument:{label} {{id:$id}}) SET n.ticker=$k, n.switcher_key=$k, n.exposureGroup=$g, n.instrumentType=$t, n.eligibility_switcher=$e, "
            "n.ratio_net=$ratio, n.median_spread_30d=$sp, n.switcher_asOf=$asof, n.switcher_confidence=$conf, n.switcher_source=$u",
            {"id": nid, "k": r["key"], "g": d["exposure_group"], "t": d["instrument_type"], "e": d.get("eligibility"), "ratio": float(d["ratio_net"]), "sp": float(d["median_spread_30d"]) if "median_spread_30d" in d else None, "asof": r["last_reviewed"], "conf": r["confidence"], "u": r["source_url"]},
        )
        if d.get("issuer"):
            run("MERGE (i:Issuer {name:$n})", {"n": d["issuer"]})
            run("MATCH (n:Instrument {id:$id}), (i:Issuer {name:$n}) MERGE (n)-[:ISSUED_BY]->(i)", {"id": nid, "n": d["issuer"]})
        source(r["source_url"], r["last_reviewed"])
        link_fact("Instrument", nid, "switcher_curated_row", r["confidence"], r["source_url"], r["last_reviewed"])
    for r in sw.execute("SELECT * FROM curated_records WHERE record_type='venue_fee'"):
        d = json.loads(r["data"])
        run(
            "MERGE (v:Venue {id:$id}) SET v.takerFee=$t, v.makerFee=$m, v.tier=$tier, v.achWithdrawal=$ach, v.wireWithdrawal=$wire, v.asOf=$d, v.status=$st, v.source=$u",
            {"id": r["key"], "t": d.get("taker"), "m": d.get("maker"), "tier": d.get("tier"), "ach": d.get("ach_withdrawal"), "wire": d.get("wire_withdrawal"), "d": r["last_reviewed"], "st": r["confidence"], "u": r["source_url"]},
        )
    tax = sw.execute("SELECT * FROM curated_records WHERE record_type='tax_rule'").fetchone()
    source(tax["source_url"], tax["last_reviewed"])
    run("MERGE (t:TaxRule {id:$id}) SET t.data=$data, t.asOf=$d, t.source=$u", {"id": tax["key"], "data": tax["data"], "d": tax["last_reviewed"], "u": tax["source_url"]})

    # ---- Extra sourced service providers ---------------------------------------------------
    for r in json.load(open(os.path.join(ROOT, "data", "curated", "service-providers.json")))["rows"]:
        provider(r["fund"], r["role"], r["name"], r["status"], r["source_url"],
                 r["as_of"], r.get("scope"), r.get("period_only", False))

    # ---- Portfolio holdings (only funds that publish them) ---------------------------------
    CLASS = {"RA": "Agency repo", "TR": "Treasury repo", "AC": "Agency coupon note", "AD": "Agency discount note", "TB": "Treasury bill", "TN": "Treasury note"}
    for hp in glob.glob(os.path.join(ROOT, "data", "snapshots", "*-holdings-*.json")):
        h = json.load(open(hp))
        source(h["source_url"], h["as_of"])
        agg: dict[tuple[str, str], list[int]] = {}
        for row in h["rows"]:
            agg.setdefault((row["issuer"], row["category"]), []).append(row["market_value"])
        for (obl, cat), vals in agg.items():
            aid = f"{h['fund']}:{obl}:{cat}"
            run("MERGE (o:Obligor {name:$o})", {"o": obl})
            run("MERGE (c:AssetClass {name:$c})", {"c": CLASS[cat]})
            run("MERGE (a:Asset {id:$id}) SET a.obligor=$o, a.category=$c, a.positions=$n", {"id": aid, "o": obl, "c": CLASS[cat], "n": len(vals)})
            run("MATCH (a:Asset {id:$id}), (o:Obligor {name:$o}) MERGE (a)-[:ISSUED_BY]->(o)", {"id": aid, "o": obl})
            run("MATCH (a:Asset {id:$id}), (c:AssetClass {name:$c}) MERGE (a)-[:OF_CLASS]->(c)", {"id": aid, "c": CLASS[cat]})
            run("MATCH (f:Fund {id:$f}), (a:Asset {id:$id}) MERGE (f)-[r:HOLDS]->(a) SET r.marketValueUsd=$v, r.asOf=$d, r.source=$u, r.status='confirmed'", {"f": h["fund"], "id": aid, "v": sum(vals), "d": h["as_of"], "u": h["source_url"]})
        run("MATCH (f:Fund {id:$f}) SET f.holdings_asOf=$d, f.holdings_wam_days=$w, f.holdings_total_usd=$t", {"f": h["fund"], "d": h["as_of"], "w": h["wam_days"], "t": sum(r["market_value"] for r in h["rows"])})
        link_fact("Fund", h["fund"], "holdings", "confirmed", h["source_url"], h["as_of"])

    ts.close()
    sw.close()
    return len(sources)


def main() -> None:
    output = Path(OUT)
    before = sha256(output.read_bytes()).digest() if output.exists() else None
    mode = S_IMODE(output.stat().st_mode) if before is not None else None
    with TemporaryDirectory(dir=output.parent) as scratch:
        staged = Path(scratch) / output.name
        with closing(relate.Database(str(staged))) as graph:
            sources = build(graph)
            if before is not None:
                with closing(relate.Database(str(output), read_only=True)) as old:
                    restore_history(old, graph)
            nodes, edges = graph.node_count(), graph.relationship_count()
        # The staged store is closed and durable before it replaces the source.
        with closing(relate.Database(str(staged), read_only=True)) as verified:
            if verified.node_count() != nodes or verified.relationship_count() != edges:
                raise RuntimeError("staged graph did not reopen with its verified counts")
        current = sha256(output.read_bytes()).digest() if output.exists() else None
        if current != before:
            raise RuntimeError("graph changed during reseeding; retry after other writers finish")
        if mode is not None:
            staged.chmod(mode)
        os.replace(staged, output)
    print(f"wrote {os.path.relpath(output, ROOT)}: {nodes} nodes, {edges} relationships, {sources} seeded sources")


if __name__ == "__main__":
    sys.exit(main())
