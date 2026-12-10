"""Compare flat retrieval, read-only Cypher, and the offline crew on one snapshot."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import relate

from graph.crew.benchmark_cases import BNY, CUTOFF, QUESTIONS, answer_key, raw_inputs
from graph.crew.briefer import brief
from graph.crew.common import digest
from graph.crew.run import run_all
from graph.crew.scenario import scenario

ARMS = ("flat", "cypher", "crew")
ROLES = {"custodian": ("CUSTODIED_BY", "Custodian"), "auditor": ("AUDITED_BY", "Auditor")}


def response(value, evidence, reason=None, **audit):
    return {"status": "unknown" if reason else "answered", "value": value, "reason": reason,
            "evidence": [list(row) for row in sorted(set(evidence))], **audit}


def role_evidence(rows):
    return [(r["role"], r["fund"], r["name"], r["status"], r["url"], r["date"]) for r in rows]


def provider(rows, **audit):
    states = {r["status"] for r in rows}
    names = {r["name"] for r in rows}
    evidence = role_evidence(rows)
    if not rows:
        return response(None, evidence, "missing_role", **audit)
    if "conflicting" in states or len(names) > 1:
        return response(None, evidence, "conflicting_role", **audit)
    if states != {"confirmed"}:
        return response(None, evidence, "unconfirmed_role", **audit)
    return response(next(iter(names)), evidence, **audit)


def exposure(q, rows, coverage, **audit):
    if rows:
        proof = [("holding", q["fund"], q["issuer"], "position", r["url"], r["date"]) for r in rows]
        return response(sum(r["amount"] for r in rows), proof, **audit)
    if coverage:
        proof = [("holding", q["fund"], "", "coverage", r["url"], r["date"]) for r in coverage]
        return response(None, proof, "missing_obligor_path", **audit)
    return response(None, [], "missing_holdings", **audit)


def custody(q, funds, edges, metrics, *, measured=None, **audit):
    aum = {r["fund"]: r["aum"] for r in metrics}
    linked = {r["fund"] for r in edges}
    observed = sum(aum.get(r["fund"], 0) for r in edges)
    tentative = sum(aum.get(r["fund"], 0) for r in edges if r["status"] != "confirmed")
    total = sum(aum.values())
    result = measured if measured is not None else {
        "aum_at_stake_usd": observed, "of_which_unconfirmed_usd": tentative,
        "total_aum_usd": total,
        "share_of_total_aum_pct": round(100 * observed / total, 1),
        "confirmed_lower_bound_pct": round(100 * (observed - tentative) / total, 1),
        "unknown_funds": sorted(set(funds) - linked),
    }
    views = {
        "amounts": {"observed_usd": result["aum_at_stake_usd"],
                    "tentative_usd": result["of_which_unconfirmed_usd"],
                    "denominator_usd": result["total_aum_usd"]},
        "shares": {"observed_pct": result["share_of_total_aum_pct"],
                   "confirmed_lower_bound_pct": result["confirmed_lower_bound_pct"]},
        "coverage": {"unknown_custody": sorted(result["unknown_funds"]),
                     "linked_aum_unknown": sorted(linked - aum.keys())},
    }
    evidence = role_evidence(edges) + [
        ("metric", r["fund"], "aum_usd", "observed", r["url"], r["date"]) for r in metrics
    ]
    return response(views[q["measure"]], evidence, **audit)


def flat(q, raw):
    """Exhaustive exact field retrieval. One-hop records may be joined by key in Python."""
    funds, facts, metrics, holdings, _ = raw
    if q["kind"] == "provider":
        rows = [r for r in facts if (r["fund"], r["role"]) == (q["fund"], q["role"])]
        return provider(rows, method="exact fund and role over sourced records")
    if q["kind"] == "exposure":
        coverage = ([{"url": holdings["source_url"], "date": holdings["as_of"]}]
                    if holdings["fund"] == q["fund"] else [])
        rows = [{**coverage[0], "amount": r["market_value"]} for r in holdings["rows"]
                if coverage and r["issuer"] == q["issuer"]]
        return exposure(q, rows, coverage, method="exact fund and issuer over raw positions")
    return custody(q, funds, [r for r in facts if r["role"] == "custodian" and r["name"] == BNY],
                   metrics, method="exact custodian records joined to AUM on fund ID")


def graph_roles(g, role, **params):
    rel, label = ROLES[role]
    return g.execute(
        f"MATCH (f:Fund)-[r:{rel}]->(p:{label}) "
        "MATCH (f)-[h:HAS_FACT {field:$role}]->(s:Source) "
        "WHERE r.source=s.url AND r.asOf=s.date AND h.asOf=s.date AND s.date <= $cutoff "
        "AND ($fund IS NULL OR f.id=$fund) AND ($name IS NULL OR p.name=$name) "
        "RETURN DISTINCT f.id AS fund, h.field AS role, p.name AS name, "
        "r.status AS status, s.url AS url, s.date AS date",
        {"role": role, "fund": None, "name": None, **params, "cutoff": CUTOFF.isoformat()},
    ).data


def graph_exposure(g, q):
    args = {"fund": q["fund"], "issuer": q["issuer"], "cutoff": CUTOFF.isoformat()}
    rows = g.execute(
        "MATCH (f:Fund {id:$fund})-[h:HOLDS]->(a:Asset)-[:ISSUED_BY]->(:Obligor {name:$issuer}) "
        "MATCH (f)-[fact:HAS_FACT {field:'holdings'}]->(s:Source) "
        "WHERE h.source=s.url AND h.asOf=s.date AND fact.asOf=s.date AND s.date <= $cutoff "
        "RETURN a.id AS asset, h.marketValueUsd AS amount, s.url AS url, s.date AS date",
        args,
    ).data
    coverage = g.execute(
        "MATCH (:Fund {id:$fund})-[h:HAS_FACT {field:'holdings'}]->(s:Source) "
        "WHERE h.asOf=s.date AND s.date <= $cutoff RETURN s.url AS url, s.date AS date", args,
    ).data
    return rows, coverage


def graph_metrics(g):
    return g.execute(
        "MATCH (f:Fund)-[:HAS_METRIC]->(m:Metric {name:'aum_usd'}) "
        "MATCH (s:Source) WHERE m.asOf=s.date AND m.source=s.url AND m.asOf=$cutoff "
        "RETURN f.id AS fund, m.value AS aum, s.date AS date, s.url AS url",
        {"cutoff": CUTOFF.isoformat()},
    ).data


def cypher(g, q):
    if q["kind"] == "provider":
        rows = graph_roles(g, q["role"], fund=q["fund"])
        return provider(rows, native_paths=rows)
    if q["kind"] == "exposure":
        rows, coverage = graph_exposure(g, q)
        return exposure(q, rows, coverage, native_paths=rows or coverage)
    edges = graph_roles(g, "custodian", name=BNY)
    metrics = graph_metrics(g)
    funds = [r["id"] for r in g.execute("MATCH (f:Fund) RETURN f.id AS id").data]
    return custody(q, funds, edges, metrics, native_paths=edges + metrics)


def prepare_crew(g, reports):
    run_all(g, reports, CUTOFF, offline=True)
    for issuer in dict.fromkeys(q["issuer"] for q in QUESTIONS if q["kind"] == "exposure"):
        spec = shock(issuer)
        try:
            scenario(g, spec)
        except ValueError as error:
            if not str(error).startswith("unknown or ambiguous graph node:"):
                raise
    # A later brief must pick up the additional case-specific Scenario claims.
    brief(g, reports, CUTOFF)


def shock(issuer):
    return {"node": f"Obligor:{issuer}", "kind": "downgrade", "severity": "medium"}


def provenance(g, record_id):
    rows = g.execute(
        "MATCH (b:Claim {kind:'brief'})-[:ABOUT]->(n {id:$id})-[:PRODUCED_BY]->(r:Run {outcome:'success'}) "
        "MATCH (b)-[:PRODUCED_BY]->(br:Run {agent:'Briefer', outcome:'success'}) "
        "WITH DISTINCT n.id AS record, r.id AS run, r.agent AS agent, b.id AS brief, br.finishedAt AS time "
        "RETURN record, run, agent, brief, time ORDER BY time DESC LIMIT 1", {"id": record_id},
    ).data
    return rows[0] if rows else None


def crew(g, q):
    if q["kind"] == "provider":
        rows = graph_roles(g, q["role"], fund=q["fund"])
        candidates = g.execute(
            "MATCH (f:Finding {subjectId:$fund, field:$role, status:'open'})"
            "-[:PRODUCED_BY]->(:Run {agent:'Auditor', outcome:'success'}) "
            "WHERE f.kind IN ['orphan','unconfirmed','conflicting'] RETURN DISTINCT f.id AS id, f.kind AS kind",
            {"fund": q["fund"], "role": q["role"]},
        ).data
        gap_reasons = {"conflicting": "conflicting_role", "unconfirmed": "unconfirmed_role",
                       "orphan": "missing_role"}
        for kind, reason in gap_reasons.items():
            matches = [row["id"] for row in candidates if row["kind"] == kind]
            if matches:
                [finding] = matches
                tasks = g.execute(
                    "MATCH (t:Task {status:'open'})-[:RESOLVES]->(:Finding {id:$id}) "
                    "RETURN t.id AS id", {"id": finding},
                ).data
                return response(None, role_evidence(rows), reason, native_paths=rows,
                                lineage=provenance(g, finding), open_tasks=[t["id"] for t in tasks])
        label = ROLES[q["role"]][1]
        records = g.execute(
            "MATCH (f:Finding {kind:'systemic',subjectLabel:$label})"
            "-[:PRODUCED_BY]->(:Run {agent:'Sweeper',outcome:'success'}) "
            "RETURN DISTINCT f.id AS id, f.payload AS payload",
            {"label": label},
        ).data
        matches = []
        for record in records:
            payload = json.loads(record["payload"])
            if any(d["fund"] == q["fund"] and d["status"] == "confirmed" for d in payload["dependents"]):
                matches.append((record["id"], payload["node"]))
        [(finding, name)] = matches
        return response(name, role_evidence(rows), native_paths=rows, lineage=provenance(g, finding))
    if q["kind"] == "exposure":
        result = g.execute(
            "MATCH (c:Claim {kind:'scenario'})-[:PRODUCED_BY]->"
            "(r:Run {agent:'Scenario',inputHash:$hash,outcome:'success'}) "
            "RETURN c.id AS id, c.payload AS payload", {"hash": digest(shock(q["issuer"]))},
        ).data
        rows, coverage = graph_exposure(g, q)
        if not result:
            failed = g.execute(
                "MATCH (r:Run {agent:'Scenario',inputHash:$hash,outcome:'failed'}) RETURN r.id AS id",
                {"hash": digest(shock(q["issuer"]))},
            ).data
            if not failed or rows:
                raise RuntimeError("Scenario produced neither a claim nor a recorded unknown-node refusal")
            return exposure(q, [], coverage, native_paths=coverage, refusal_run=failed[0]["id"])
        if len(result) != 1:
            raise RuntimeError("expected one case-specific Scenario claim")
        record = result[0]
        payload = json.loads(record["payload"])
        dependent = next((r for r in payload["dependents"] if r["fund"] == q["fund"]), None)
        if dependent:
            measured = [{"amount": dependent["exposure_usd"], "date": dependent["asOf"],
                         "url": dependent["source"]}]
        else:
            measured = []
            if q["fund"] in payload["unknown_funds"]:
                coverage = []
            elif not coverage:
                raise RuntimeError("Scenario and graph disagree about holdings coverage")
        return exposure(q, measured, coverage, native_paths=rows or coverage,
                        lineage=provenance(g, record["id"]))
    rows = g.execute(
        "MATCH (f:Finding {kind:'systemic',subjectLabel:'Custodian',subjectId:$name})"
        "-[:PRODUCED_BY]->(:Run {agent:'Sweeper',outcome:'success'}) "
        "RETURN DISTINCT f.id AS id, f.payload AS payload", {"name": BNY},
    ).data
    [record] = rows
    measured = json.loads(record["payload"])
    edges = [{"fund": r["fund"], "name": BNY, "role": "custodian", "status": r["status"],
              "url": r["source"], "date": r["asOf"]} for r in measured["dependents"]]
    metrics = graph_metrics(g)
    return custody(q, (), edges, metrics, measured=measured, native_paths=graph_roles(g, "custodian", name=BNY)
                   + metrics, lineage=provenance(g, record["id"]))


def score(cases, arm):
    pairs = [(case["expected"], case["results"][arm]) for case in cases]
    return {
        "cases": len(cases),
        "answered": sum(r["status"] == "answered" for _, r in pairs),
        "exact_answer_or_abstention": sum(all(w[k] == r.get(k) for k in ("status", "value", "reason"))
                                          for w, r in pairs),
        "correct_answers": sum(w["status"] == r["status"] == "answered" and w["value"] == r["value"]
                               for w, r in pairs),
        "exact_dated_evidence": sum(w["evidence"] == r.get("evidence") for w, r in pairs),
        "justified_unknown": sum(w["status"] == r["status"] == "unknown" and w["reason"] == r["reason"]
                                 for w, r in pairs),
        "false_certainty": sum(w["status"] == "unknown" and r["status"] == "answered" for w, r in pairs),
        "unnecessary_unknown": sum(w["status"] == "answered" and r["status"] == "unknown" for w, r in pairs),
        "errors": sum(r["status"] == "error" for _, r in pairs),
        "native_witness": sum(bool(r.get("native_paths")) for _, r in pairs),
        "reopened_brief_lineage": sum(bool(r.get("lineage")) for _, r in pairs),
        "reopened_refusal_run": sum(bool(r.get("refusal_run")) for _, r in pairs),
        "reopened_research_task": sum(len(r.get("open_tasks", [])) == 1 for _, r in pairs),
    }


def evaluate(directory):
    raw = raw_inputs(ROOT)
    key = answer_key(raw)
    database = ROOT / "data/tokenstation.rl"
    source_hash = sha256(database.read_bytes()).hexdigest()
    expected_snapshots = {path for path in raw[-1] if path.parent.name == "snapshots"}
    if set((ROOT / "data/snapshots").glob("*.json")) != expected_snapshots:
        raise ValueError("this benchmark requires the original metric and holdings snapshot pair")
    with TemporaryDirectory() as scratch:
        copy = Path(scratch) / "crew.rl"
        copyfile(database, copy)
        with closing(relate.Database(str(copy))) as write:
            prepare_crew(write, Path(scratch))
        with closing(relate.Database(str(database), read_only=True)) as read, closing(
            relate.Database(str(copy), read_only=True)
        ) as reopened:
            cases = []
            for q in QUESTIONS:
                methods = {"flat": lambda: flat(q, raw), "cypher": lambda: cypher(read, q),
                           "crew": lambda: crew(reopened, q)}
                results = {}
                for name, invoke in methods.items():
                    try:
                        results[name] = invoke()
                    except Exception as error:
                        results[name] = {"status": "error", "error": f"{type(error).__name__}: {error}"}
                cases.append({**q, "expected": key[q["id"]], "results": results})
        if sha256(database.read_bytes()).hexdigest() != source_hash:
            raise RuntimeError("benchmark changed the source store")
        directory.mkdir(parents=True, exist_ok=True)
        copyfile(copy, directory / copy.name)
    return {
        "cutoff": CUTOFF.isoformat(), "seed_sha256": source_hash,
        "input_sha256": {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in raw[-1]},
        "answerable": sum(v["status"] == "answered" for v in key.values()),
        "expected_unknown": sum(v["status"] == "unknown" for v in key.values()),
        "scores": {arm: score(cases, arm) for arm in ARMS},
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.reports)
    path = args.reports / "benchmark.json"
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for arm, row in result["scores"].items():
        print(f"{arm:6} {row['exact_answer_or_abstention']}/{row['cases']} decisions · "
              f"{row['justified_unknown']} justified unknown · {row['false_certainty']} false certainty · "
              f"{row['reopened_brief_lineage']} reopened brief links")
    print(f"Per-question results at {path}")
    decision_failure = any(
        row["exact_answer_or_abstention"] != row["cases"] or row["exact_dated_evidence"] != row["cases"]
        for arm, row in result["scores"].items() if arm != "flat"
    )
    lineage_failure = any(
        (bool(case["results"]["crew"].get("lineage"))
         == bool(case["results"]["crew"].get("refusal_run")))
        or len(case["results"]["crew"].get("open_tasks", [])) != (case["expected"]["reason"] == "missing_role")
        for case in result["cases"]
    )
    if lineage_failure:
        print("Missing or ambiguous persisted decision lineage.", file=sys.stderr)
    return int(decision_failure or lineage_failure)


if __name__ == "__main__":
    raise SystemExit(main())
