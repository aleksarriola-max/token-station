"""Fixed benchmark requests and an answer key calculated from raw inputs."""
from contextlib import closing
from datetime import date
from pathlib import Path
import json
import sqlite3

CUTOFF = date(2026, 12, 9)
BNY = "The Bank of New York Mellon"

# All arms get the prompt and the same typed selectors. No arm sees the answer key.
PROVIDERS = (
    ("buidl", "custodian", "Who has a confirmed custody relationship for BUIDL?"),
    ("ustb", "custodian", "Who has a confirmed custody relationship for USTB?"),
    ("usyc", "custodian", "Do we have a confirmed custodian for USYC?"),
    ("benji", "custodian", "Do BENJI's disclosed positions establish its custodian?"),
    ("ousg", "custodian", "Who is confirmed as OUSG's custodian?"),
    ("usdy", "custodian", "Who is confirmed as USDY's custodian?"),
    ("ustb", "auditor", "Can we resolve USTB's auditor to a confirmed firm?"),
    ("usyc", "auditor", "Is the auditor named for USYC independently confirmed?"),
    ("ousg", "auditor", "Which auditor is confirmed in the base graph for OUSG?"),
    ("benji", "auditor", "Which auditor is confirmed in the base graph for BENJI?"),
)
EXPOSURES = (
    ("benji", "Credit Agricole CIB SA"),
    ("benji", "Bank of America Corp."),
    ("benji", "Bank of Montreal"),
    ("benji", "U.S. Treasury"),
    ("benji", "Federal National Mortgage Assn."),
    ("benji", BNY),
    ("ustb", "Credit Agricole CIB SA"),
    ("buidl", "U.S. Treasury"),
    ("ousg", "Bank of America Corp."),
    ("usyc", "Bank of Montreal"),
)
QUESTIONS = (
    *({"id": f"provider-{i:02d}", "kind": "provider", "fund": fund, "role": role, "question": text}
      for i, (fund, role, text) in enumerate(PROVIDERS, 1)),
    *({"id": f"exposure-{i:02d}", "kind": "exposure", "fund": fund, "issuer": issuer,
       "question": f"How much sourced holdings exposure does {fund.upper()} have to {issuer}?"}
      for i, (fund, issuer) in enumerate(EXPOSURES, 1)),
    {"id": "custody-01", "kind": "custody", "measure": "amounts",
     "question": "How much dated AUM is linked to BNY Mellon custody, and how much is tentative?"},
    {"id": "custody-02", "kind": "custody", "measure": "shares",
     "question": "What are the observed BNY Mellon custody share and its confirmed-only lower bound?"},
    {"id": "custody-03", "kind": "custody", "measure": "coverage",
     "question": "Which funds lack a sourced BNY Mellon custody path or a dated AUM for the linked funds?"},
)


def raw_inputs(root: Path) -> tuple:
    """Read the same committed inputs in scope for all three arms."""
    inputs = [*sorted((root / "d1/migrations").glob("*.sql"))]
    seed = root / "d1/oneline/seed.sql"
    files = [root / "data/curated/service-providers.json",
             root / "data/snapshots/2026-12-09-metrics.json",
             root / "data/snapshots/benji-holdings-2026-11-30.json"]
    with closing(sqlite3.connect(":memory:")) as db:
        for i, path in enumerate(inputs):
            db.executescript(path.read_text())
            if i == 0:
                db.executescript(seed.read_text())
        funds = sorted(row[0] for row in db.execute("SELECT id FROM products"))
        facts = [
            {"fund": fund, "role": role, "name": json.loads(value), "status": status,
             "url": url, "date": retrieved[:10]}
            for fund, role, value, status, url, retrieved in db.execute(
                "SELECT product_id, field, value, status, source_url, retrieved_at FROM facts "
                "WHERE superseded_at IS NULL AND field IN ('custodian', 'auditor')"
            )
        ]
    for row in json.loads(files[0].read_text())["rows"]:
        facts.append({k: row[k] for k in ("fund", "role", "name", "status")}
                     | {"url": row["source_url"], "date": row["as_of"]})
    metrics = [
        {"fund": row["product_id"], "aum": row["value"], "url": row["source_url"], "date": row["fetched_at"][:10]}
        for row in json.loads(files[1].read_text())["rows"] if row["metric"] == "aum_usd"
    ]
    holdings = json.loads(files[2].read_text())
    dates = [row["date"] for row in facts + metrics] + [holdings["as_of"]]
    if any(not d or date.fromisoformat(d) > CUTOFF for d in dates):
        raise ValueError("benchmark sources must be dated and available by the fixed cutoff")
    return funds, facts, metrics, holdings, [*inputs, seed, *files]


def answer_key(raw: tuple) -> dict:
    """Calculate expectations by scanning the tables and unaggregated positions."""
    funds, facts, metrics, holdings, _ = raw
    expected = {}
    for q in QUESTIONS:
        value, reason = None, None
        if q["kind"] == "provider":
            rows = [r for r in facts if r["fund"] == q["fund"] and r["role"] == q["role"]]
            levels = {r["status"] for r in rows}
            names = {r["name"] for r in rows}
            if not rows:
                reason = "missing_role"
            elif "conflicting" in levels or len(names) > 1:
                reason = "conflicting_role"
            elif levels != {"confirmed"}:
                reason = "unconfirmed_role"
            else:
                value = next(iter(names))
            evidence = [(r["role"], r["fund"], r["name"], r["status"], r["url"], r["date"]) for r in rows]
        elif q["kind"] == "exposure":
            if q["fund"] != holdings["fund"]:
                reason, evidence = "missing_holdings", []
            else:
                amounts = [r["market_value"] for r in holdings["rows"] if r["issuer"] == q["issuer"]]
                evidence = [("holding", q["fund"], q["issuer"] if amounts else "",
                             "position" if amounts else "coverage", holdings["source_url"], holdings["as_of"])]
                if amounts:
                    value = sum(amounts)
                else:
                    reason = "missing_obligor_path"
        else:
            custody = {r["fund"]: r for r in facts if r["role"] == "custodian" and r["name"] == BNY}
            all_aum = {r["fund"]: r["aum"] for r in metrics}
            included = sum(all_aum[f] for f in custody.keys() & all_aum.keys())
            tentative = sum(all_aum[f] for f in custody.keys() & all_aum.keys()
                            if custody[f]["status"] != "confirmed")
            full = sum(all_aum.values())
            if q["measure"] == "amounts":
                value = {"observed_usd": included, "tentative_usd": tentative, "denominator_usd": full}
            elif q["measure"] == "shares":
                value = {"observed_pct": round(100 * included / full, 1),
                         "confirmed_lower_bound_pct": round(100 * (included - tentative) / full, 1)}
            else:
                value = {"unknown_custody": sorted(set(funds) - custody.keys()),
                         "linked_aum_unknown": sorted(custody.keys() - all_aum.keys())}
            evidence = [("custodian", r["fund"], BNY, r["status"], r["url"], r["date"]) for r in custody.values()]
            evidence += [("metric", r["fund"], "aum_usd", "observed", r["url"], r["date"]) for r in metrics]
        expected[q["id"]] = {"status": "unknown" if reason else "answered", "value": value,
                             "reason": reason, "evidence": [list(row) for row in sorted(set(evidence))]}
    return expected
