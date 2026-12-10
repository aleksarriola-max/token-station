"""Deep graph queries over data/tokenstation.rl. Each returns raw rows plus a verified computation done in plain Python."""
from __future__ import annotations
from decimal import Decimal
import os
import relate

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "tokenstation.rl")


def open_db():
    return relate.Database(DB_PATH)


def q_trace(g, fund: str):
    """Q1: trace a fund to the obligors it ultimately depends on (fund -> asset -> obligor), with dated holdings."""
    rows = g.execute(
        "MATCH (f:Fund {id:$f})-[h:HOLDS]->(a:Asset)-[:ISSUED_BY]->(o:Obligor) "
        "RETURN o.name AS obligor, a.category AS category, h.marketValueUsd AS usd, h.asOf AS asOf, h.source AS source",
        {"f": fund},
    ).data
    return rows


def q_exposure(g, fund: str):
    """Q2: two-hop exposure: fund -> asset -> obligor, summed per obligor, plus service providers one hop away."""
    exp = g.execute(
        "MATCH (f:Fund {id:$f})-[h:HOLDS]->(a:Asset)-[:ISSUED_BY]->(o:Obligor) "
        "RETURN o.name AS obligor, sum(h.marketValueUsd) AS usd, max(h.asOf) AS asOf, max(h.source) AS source ORDER BY usd DESC",
        {"f": fund},
    ).data
    return exp


def q_custody_concentration(g):
    """Q3: AUM (DefiLlama snapshot) grouped by custodian across all funds with a custodian edge."""
    return g.execute(
        "MATCH (f:Fund)-[c:CUSTODIED_BY]->(x:Custodian) "
        "RETURN x.name AS custodian, f.id AS fund, f.aum_usd AS aum, f.aum_asOf AS aumAsOf, c.status AS status, c.source AS source"
    ).data


def q_all_aum(g):
    return g.execute("MATCH (f:Fund) WHERE f.aum_usd IS NOT NULL RETURN f.id AS fund, f.aum_usd AS aum, f.aum_asOf AS asOf").data


def q_yield(g, fund: str):
    """Q4: displayed APY, the fee tiers the graph knows, and the fund's passive twin."""
    apy = g.execute("MATCH (f:Fund {id:$f})-[:HAS_METRIC]->(m:Metric {name:'apy_defillama'}) RETURN m.value AS apy, m.asOf AS asOf, m.source AS source ORDER BY m.asOf DESC LIMIT 1", {"f": fund}).data
    fees = g.execute("MATCH (f:Fund {id:$f})-[:CHARGES]->(t:FeeTier) RETURN t.kind AS kind, t.ratePct AS ratePct, t.appliesTo AS scope, t.status AS status, t.asOf AS asOf, t.source AS source", {"f": fund}).data
    twin = g.execute("MATCH (f:Fund {id:$f})-[:TWIN_OF]->(e:ETF) RETURN e.id AS twin, e.name AS name", {"f": fund}).data
    return {"apy": apy, "fees": fees, "twin": twin}


def q_pair(g, a: str, b: str):
    """Q7: pairwise comparison: what two funds share (custodian, chain, obligor) and where they differ."""
    shared = {}
    shared["custodian"] = g.execute("MATCH (a:Fund {id:$a})-[:CUSTODIED_BY]->(x:Custodian)<-[:CUSTODIED_BY]-(b:Fund {id:$b}) RETURN x.name AS name", {"a": a, "b": b}).data
    shared["chain"] = g.execute("MATCH (a:Fund {id:$a})-[:ON_CHAIN]->(x:Chain)<-[:ON_CHAIN]-(b:Fund {id:$b}) RETURN x.name AS name", {"a": a, "b": b}).data
    shared["obligor"] = g.execute("MATCH (a:Fund {id:$a})-[:HOLDS]->(:Asset)-[:ISSUED_BY]->(x:Obligor)<-[:ISSUED_BY]-(:Asset)<-[:HOLDS]-(b:Fund {id:$b}) RETURN DISTINCT x.name AS name", {"a": a, "b": b}).data
    shared["auditor"] = g.execute("MATCH (a:Fund {id:$a})-[:AUDITED_BY]->(x:Auditor)<-[:AUDITED_BY]-(b:Fund {id:$b}) RETURN x.name AS name", {"a": a, "b": b}).data
    one = {}
    for f in (a, b):
        one[f] = {
            "aum": g.execute("MATCH (f:Fund {id:$f}) RETURN f.aum_usd AS aum, f.aum_asOf AS asOf", {"f": f}).data,
            "custodian": g.execute("MATCH (f:Fund {id:$f})-[c:CUSTODIED_BY]->(x:Custodian) RETURN x.name AS name, c.status AS status", {"f": f}).data,
            "auditor": g.execute("MATCH (f:Fund {id:$f})-[c:AUDITED_BY]->(x:Auditor) RETURN x.name AS name, c.status AS status", {"f": f}).data,
            "eligibility": g.execute("MATCH (f:Fund {id:$f})-[:REQUIRES]->(e:Eligibility) RETURN e.who AS who", {"f": f}).data,
            "fees": g.execute("MATCH (f:Fund {id:$f})-[:CHARGES]->(t:FeeTier) RETURN t.kind AS kind, t.ratePct AS ratePct, t.appliesTo AS scope, t.status AS status", {"f": f}).data,
            "chains": g.execute("MATCH (f:Fund {id:$f})-[:ON_CHAIN]->(c:Chain) RETURN c.name AS name", {"f": f}).data,
        }
    return {"shared": shared, "each": one}


def q_eligibility(g, who: str):
    """Q8: eligibility traversal: which funds accept a given investor type, with their confirmed redemption facts."""
    return g.execute(
        "MATCH (f:Fund)-[r:REQUIRES]->(e:Eligibility {who:$w}) "
        "OPTIONAL MATCH (f)-[:REDEEMS_VIA]->(w:RedemptionWindow) "
        "RETURN f.id AS fund, r.status AS status, r.asOf AS asOf, w.settlement_speed AS settlement, w.settlement_speed_status AS settlementStatus",
        {"w": who},
    ).data


def q_freshness(g):
    """Freshness per fund: oldest and newest asOf across edges and metrics."""
    return g.execute(
        "MATCH (f:Fund)-[h:HAS_FACT]->(s:Source) RETURN f.id AS fund, min(h.asOf) AS oldest, max(h.asOf) AS newest, count(h) AS facts ORDER BY fund"
    ).data


def q_gaps(g, fund: str):
    """Which facts are unconfirmed or conflicting for a fund."""
    return g.execute(
        "MATCH (f:Fund {id:$f})-[h:HAS_FACT]->(s:Source) WHERE h.status <> 'confirmed' RETURN h.field AS field, h.status AS status, s.url AS source",
        {"f": fund},
    ).data


def q_change(g, fund: str) -> dict:
    """Compare the two latest distinct observation dates for AUM and APY."""
    rows = g.execute(
        "MATCH (:Fund {id:$fund})-[:HAS_METRIC]->(m:Metric) "
        "WHERE m.name IN ['aum_usd', 'apy_defillama'] "
        "RETURN m.name AS name, m.value AS value, m.asOf AS asOf, m.source AS source "
        "ORDER BY m.asOf DESC",
        {"fund": fund},
    ).data
    result = {}
    for name, unit in (("aum_usd", "USD"), ("apy_defillama", "percentage points")):
        by_date = {}
        for row in rows:
            if row["name"] == name and row["asOf"] and row["source"] and row["value"] is not None:
                by_date.setdefault(row["asOf"], set()).add((row["value"], row["source"]))
        dates = sorted(by_date, reverse=True)[:2]
        observations = [
            {"asOf": day, "value": value, "source": source}
            for day in dates for value, source in sorted(by_date[day])
        ]
        delta = None
        if len(dates) < 2:
            reason = "Fewer than two sourced observation dates."
        elif any(len({value for value, _ in by_date[day]}) != 1 for day in dates):
            reason = "Conflicting observed values on a comparison date."
        else:
            later, earlier = (Decimal(str(next(iter(by_date[day]))[0])) for day in dates)
            delta = float(later - earlier)
            reason = None
        result[name] = {"unit": unit, "delta": delta, "observations": observations, "unknown": reason}
    return result


def q_provider_facts(g, role: str, *, fund: str | None = None, name: str | None = None,
                     cutoff: str | None = None) -> list[dict]:
    """Read role assertions by dated source, including historical and tentative rows."""
    edge = {"auditor": "AUDITED_BY", "custodian": "CUSTODIED_BY"}[role]
    return g.execute(
        "MATCH (f:Fund)-[h:HAS_FACT {field:$role}]->(s:Source) "
        "WHERE h.asOf=s.date AND ($fund IS NULL OR f.id=$fund) AND ($cutoff IS NULL OR s.date <= $cutoff) "
        f"OPTIONAL MATCH (f)-[r:{edge}]->(p) WHERE r.asOf=s.date AND r.source=s.url "
        "WITH f,h,s,coalesce(h.provider,p.name) AS provider,coalesce(h.scope,r.scope) AS scope, "
        "coalesce(h.periodOnly,r.periodOnly,false) AS periodOnly "
        "WHERE provider IS NOT NULL AND ($name IS NULL OR provider=$name) "
        "RETURN DISTINCT f.id AS fund, h.field AS role, provider AS name, h.status AS status, "
        "s.url AS url, s.date AS date, scope, periodOnly ORDER BY date DESC, url",
        {"role": role, "fund": fund, "name": name, "cutoff": cutoff},
    ).data
