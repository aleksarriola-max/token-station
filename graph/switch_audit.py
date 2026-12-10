"""Read-only evidence for a proposed switch, independent of private inputs."""
import argparse
import json

import relate

from queries import DB_PATH
from dependencies import compare_custody

FUNDS = ("benji", "buidl", "ousg", "usdy", "usyc", "ustb")
PERSONAS = ("us_retail", "us_accredited", "us_qualified_purchaser", "non_us_individual", "non_us_institution")


def audit(origin, target, persona):
    with relate.connect(DB_PATH, read_only=True) as conn:
        return audit_on(conn, origin, target, persona)


def audit_on(conn, origin, target, persona):
    if origin not in FUNDS or target not in FUNDS or origin == target or persona not in PERSONAS:
        raise ValueError("Choose two different funds and a supported investor profile.")

    def query(cypher, **params):
        return [row.to_dict() for row in conn.execute(cypher, params).fetchall()]

    custody = query(
        "MATCH (f:Fund)-[r:CUSTODIED_BY]->(c:Custodian) WHERE f.id IN [$origin, $target] "
        "RETURN f.id AS fund, c.name AS value, r.status AS status, r.source AS source, r.asOf AS date",
        origin=origin, target=target,
    )
    eligibility = query(
        "MATCH (f:Fund {id:$target})-[r:REQUIRES]->(e:Eligibility) "
        "RETURN f.id AS fund, e.who AS value, r.status AS status, r.source AS source, r.asOf AS date",
        target=target,
    )
    redemption = query(
        "MATCH (f:Fund {id:$origin})-[:REDEEMS_VIA]->(r:RedemptionWindow) "
        "RETURN f.id AS fund, r.redemption_route AS route, r.redemption_route_status AS routeStatus, "
        "r.redemption_route_source AS routeSource, r.redemption_route_asOf AS routeDate, "
        "r.redemption_business_days_only AS businessDays, r.redemption_business_days_only_status AS daysStatus, "
        "r.redemption_business_days_only_source AS daysSource, r.redemption_business_days_only_asOf AS daysDate",
        origin=origin,
    )
    terms = query(
        "MATCH (f:Fund)-[:CHARGES]->(t:FeeTier) WHERE f.id IN [$origin, $target] "
        "RETURN f.id AS fund, t.kind AS kind, t.ratePct AS value, t.status AS status, "
        "t.appliesTo AS scope, t.source AS source, t.asOf AS date",
        origin=origin, target=target,
    )
    providers = query("MATCH (p:Custodian) RETURN DISTINCT p.name AS name")
    lookthrough = compare_custody(conn, origin, target, (row["name"] for row in providers))
    minimums = query(
        "MATCH (f:Fund)-[r:HAS_FACT {field:'min_in_usd'}]->(s:Source) WHERE f.id = $target "
        "RETURN f.id AS fund, f.fact_min_in_usd AS value, r.status AS status, s.url AS source, r.asOf AS date",
        target=target,
    )


    rules = query(
        "MATCH (t:TaxRule {id:'us_2026_federal'}) "
        "RETURN t.id AS key, t.data AS data, t.source AS source_url, t.asOf AS last_reviewed"
    )
    tax_rules = [{"record_type": "tax_rule", **row, "data": json.loads(row["data"]),
                  "confidence": "confirmed"} for row in rules]

    def confirmed(row):
        return row["status"] == "confirmed" and row["source"] and row["date"]

    a = {r["value"] for r in custody if r["fund"] == origin and confirmed(r)}
    b = {r["value"] for r in custody if r["fund"] == target and confirmed(r)}
    shared = sorted(a & b)
    complete = len(a) == len(b) == 1 and all(map(confirmed, custody))
    matching = [r for r in eligibility if r["value"] == persona]
    return {
        "origin": origin, "target": target,
        "custody": {"status": "shared" if shared else "distinct on record" if complete else "unresolved",
                    "shared": shared, "evidence": custody},
        "access": {"status": "matched" if any(map(confirmed, matching)) else "unresolved",
                   "evidence": eligibility},
        "redemption": redemption, "terms": terms, "minimums": minimums, "lookthrough": lookthrough, "tax_rules": tax_rules,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", choices=FUNDS)
    parser.add_argument("target", choices=FUNDS)
    parser.add_argument("persona", choices=PERSONAS)
    args = parser.parse_args()
    print(json.dumps(audit(args.origin, args.target, args.persona), indent=2))
