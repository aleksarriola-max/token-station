"""Reprice the same USD cash leg at two settlement assumptions on a fixed fund snapshot."""
import argparse
from contextlib import closing
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfileobj
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import relate

from graph.crew.common import finish_run, start_run, write_claim
from graph.seed import replay_switcher

SNAPSHOT = ROOT / "data/snapshots/2026-12-09-metrics.json"
WITHDRAWALS = ROOT / "switcher/evidence/kraken-usd-withdrawals.json"
FUND, METRIC = "ustb", "apy_defillama"
AMOUNT = Fraction(50_000)
DAYS_PER_YEAR = 365
FEE_FIELDS = {"ACH": "ach_withdrawal", "FedWire": "wire_withdrawal"}
UNKNOWN = (
    "Account eligibility and withdrawal caps for this amount",
    "Receiving or intermediary bank fees",
    "Upstream sale, conversion, network fees or transfer holds",
    "Downstream fund access, subscriptions, fees and taxes",
)


def inputs() -> tuple[dict, dict]:
    terms = json.loads(WITHDRAWALS.read_text())
    with closing(replay_switcher()) as raw:
        [cached] = raw.execute(
            "SELECT data FROM curated_records WHERE record_type='venue_fee' AND key=?",
            (terms["venue"],),
        )
    fees = json.loads(cached["data"])
    if fees.get("bank_withdrawal_source_url") != terms["source_url"]:
        raise ValueError("the checked withdrawal source differs from the curated fee source")
    for method, field in FEE_FIELDS.items():
        published = terms["rails"][method].get("fee_usd")
        recorded = fees.get(field)
        if published is None or recorded is None:
            terms["rails"][method]["fee_usd"] = None
        elif Fraction(published) != Fraction(recorded):
            raise ValueError(f"{method} fee disagrees across the two checked source records")
    matches = [r for r in json.loads(SNAPSHOT.read_text(), parse_float=Decimal)["rows"]
               if r["product_id"] == FUND and r["metric"] == METRIC
               and r.get("source_url") and r.get("fetched_at") and r.get("value") is not None]
    if len(matches) != 1:
        return terms, {"product_id": FUND, "metric": METRIC, "value": None}
    [metric] = matches
    return terms, {**metric, "value": str(metric["value"])}


def estimate(rail: dict, elapsed_days: Fraction | None, daily_cost: Fraction | None) -> Fraction | None:
    fee = rail.get("fee_usd")
    minimum = rail.get("minimum_usd")
    if (fee is None or minimum is None or elapsed_days is None or daily_cost is None
            or AMOUNT < Fraction(minimum)):
        return None
    if elapsed_days < 0:
        raise ValueError("elapsed days must be nonnegative")
    return Fraction(fee) + elapsed_days * daily_cost


def opportunity_cost(apy_pct: str | None) -> Fraction | None:
    return AMOUNT * Fraction(apy_pct) / (100 * DAYS_PER_YEAR) if apy_pct is not None else None


def price(rails: dict, apy_pct: str | None, ach_days: Fraction | None,
          wire_days: Fraction | None) -> dict:
    rate = opportunity_cost(apy_pct)
    ach = estimate(rails["ACH"], ach_days, rate)
    wire = estimate(rails["FedWire"], wire_days, rate)
    winner = "unknown"
    if ach is not None and wire is not None:
        winner = "tie" if ach == wire else ("ACH" if ach < wire else "FedWire")
    return {
        "assumed_elapsed_days": {"ACH": str(ach_days) if ach_days is not None else None,
                                 "FedWire": str(wire_days) if wire_days is not None else None},
        "modeled_cost_usd_exact": {"ACH": str(ach) if ach is not None else None,
                                   "FedWire": str(wire) if wire is not None else None},
        "modeled_lower_cost": winner,
        "all_in_cost_usd": {"ACH": None, "FedWire": None},
        "all_in_lower_cost": "unknown",
    }


def calculate(terms: dict, metric: dict) -> dict:
    rails = terms["rails"]
    wire_days = Fraction()
    rate = opportunity_cost(metric["value"])
    zero_delay = price(rails, metric["value"], Fraction(), wire_days)
    one_day = price(rails, metric["value"], Fraction(1), wire_days)
    boundary = None
    at_tie = None
    if rate is not None and rate > 0 and zero_delay["modeled_lower_cost"] != "unknown":
        fee_gap = Fraction(rails["FedWire"]["fee_usd"]) - Fraction(rails["ACH"]["fee_usd"])
        candidate = wire_days + fee_gap / rate
        if candidate >= 0:
            boundary = candidate
            at_tie = price(rails, metric["value"], boundary, wire_days)
    return {
        "scope": "USD already available at Kraken to the same eligible US bank account",
        "amount_usd": str(AMOUNT),
        "rate_convention": "historical APY divided by 365, linear calendar-day benchmark",
        "daily_opportunity_cost_usd_exact": str(rate) if rate is not None else None,
        "fund_metric": metric,
        "cash_rail_terms": terms,
        "only_varied_input": "ACH assumed elapsed calendar days",
        "tie_at_ach_calendar_days_exact": str(boundary) if boundary is not None else None,
        "before": zero_delay, "at_tie": at_tie, "after": one_day,
        "missing_ach_time": price(rails, metric["value"], None, wire_days),
        "all_in_missing_inputs": list(UNKNOWN),
        "snapshot_sha256": sha256(SNAPSHOT.read_bytes()).hexdigest(),
    }


def save_claim(g, result: dict) -> str:
    m = result["fund_metric"]
    source = result["cash_rail_terms"]
    params = {"fund": FUND, "venue": source["venue"]}
    sources = [(source["source_url"], source["source_updated"])]
    if m["value"] is not None:
        fund_date = m["fetched_at"][:10]
        params |= {"metric": METRIC, "url": m["source_url"], "as_of": fund_date}
        observed = g.execute(
            "MATCH (:Fund {id:$fund})-[:HAS_METRIC]->(m:Metric {name:$metric, asOf:$as_of, source:$url}) "
            "MATCH (:Source {url:$url, date:$as_of}) RETURN m.value AS value", params,
        ).data
        if len(observed) != 1 or Fraction(str(observed[0]["value"])) != Fraction(m["value"]):
            raise ValueError("the raw historical APY does not match Relate")
        sources.append((m["source_url"], fund_date))
    venues = g.execute(
        "MATCH (v:Venue {id:$venue}) RETURN v.achWithdrawal AS ach, v.wireWithdrawal AS wire", params,
    ).data
    if len(venues) != 1:
        raise ValueError("the saved venue is missing")
    for method, field in (("ACH", "ach"), ("FedWire", "wire")):
        fee = source["rails"][method]["fee_usd"]
        if fee is not None and (venues[0][field] is None or Fraction(str(venues[0][field])) != Fraction(fee)):
            raise ValueError(f"the raw {method} withdrawal fee does not match Relate")

    g.execute("MERGE (:Source {url:$url, date:$date})",
              {"url": source["source_url"], "date": source["source_updated"]})
    run = start_run(g, "Router", result)
    claim = write_claim(
        g, run, "route", "Kraken USD withdrawal delay crossover",
        "Modeled cash-leg ranking on the fixed USTB snapshot. All-in switch cost is unknown.",
        result, sources,
    )
    g.execute(
        "MATCH (c:Claim {id:$claim}), (f:Fund {id:$fund}), (v:Venue {id:$venue}) "
        "MERGE (c)-[:ABOUT]->(f) MERGE (c)-[:ABOUT]->(v)", {**params, "claim": claim},
    )
    if m["value"] is not None:
        g.execute(
            "MATCH (c:Claim {id:$claim}), (:Fund {id:$fund})-[:HAS_METRIC]->"
            "(m:Metric {name:$metric, asOf:$as_of, source:$url}) MERGE (c)-[:ABOUT]->(m)",
            {**params, "claim": claim},
        )
    finish_run(g, run)
    return claim


def usd(value: str | None) -> str:
    if value is None:
        return "Unknown"
    fraction = Fraction(value)
    return f"${Decimal(fraction.numerator) / Decimal(fraction.denominator):,.2f}"


def report(result: dict, claim: str) -> str:
    boundary = result["tie_at_ach_calendar_days_exact"]
    hours = float(Fraction(boundary) * 24) if boundary else None
    tie_text = f"**{boundary} calendar days** (about **{hours:.2f} hours**)" if hours is not None else "unknown"
    metric = result["fund_metric"]
    rate = f"{metric['value']}% ({metric['fetched_at'][:10]})" if metric["value"] is not None else "unknown"
    rows = []
    for key, label in (("before", "Same-day ACH"), ("at_tie", "Exact tie"),
                       ("after", "One elapsed day for ACH"), ("missing_ach_time", "Missing ACH duration")):
        if (scenario := result[key]) is None:
            continue
        costs = scenario["modeled_cost_usd_exact"]
        rows.append(f"| {label} | {usd(costs['ACH'])} | {usd(costs['FedWire'])} | "
                    f"{scenario['modeled_lower_cost']} |")
    return "\n".join([
        "# When does the lower-cost cash leg change?", "",
        f"On {usd(result['amount_usd'])} of already-withdrawable USD, ACH and FedWire tie at "
        f"{tie_text} of ACH delay when FedWire is held at same-day settlement.", "",
        "| Scenario | ACH modeled cost | FedWire modeled cost | Lower modeled cost |",
        "|---|---:|---:|---|", *rows, "",
        f"The USTB historical APY is {rate}. The same rate, principal, fee schedule and "
        "FedWire delay apply in every row. The model prices time "
        "linearly over calendar days. Kraken’s business-day windows are estimates. Zero and one "
        "elapsed calendar day are illustrative weekday outcomes.", "",
        "The all-in fund-switch cost and availability remain **unknown**. The model covers the "
        "published venue fee and the opportunity cost of elapsed time.", "",
        *[f"- {item}" for item in UNKNOWN], "",
        f"[Kraken USD withdrawal terms]({result['cash_rail_terms']['source_url']})"
        + (f" · [DefiLlama snapshot provider]({metric['source_url']})" if metric["value"] is not None else ""), "",
        f"Relate Claim `{claim}` · fixed fund snapshot SHA-256 `{result['snapshot_sha256']}`", "",
    ])


def demo(directory: Path) -> dict:
    terms, metric = inputs()
    result = calculate(terms, metric)
    seed = ROOT / "data/tokenstation.rl"
    original = sha256(seed.read_bytes()).hexdigest()
    directory.mkdir(parents=True, exist_ok=True)
    graph = directory / "switch-crossover.rl"
    with seed.open("rb") as src, graph.open("xb") as dst:
        copyfileobj(src, dst)
    with closing(relate.Database(str(graph))) as g:
        claim = save_claim(g, result)
    with closing(relate.Database(str(graph), read_only=True)) as g:
        [saved] = g.execute(
            "MATCH (c:Claim {id:$id, kind:'route'})-[:PRODUCED_BY]->(:Run {agent:'Router', outcome:'success'}) "
            "RETURN c.payload AS payload", {"id": claim},
        ).data
        if json.loads(saved["payload"]) != result:
            raise RuntimeError("reopened Relate route comparison differs from the verified calculation")
    if sha256(SNAPSHOT.read_bytes()).hexdigest() != result["snapshot_sha256"] or sha256(seed.read_bytes()).hexdigest() != original:
        raise RuntimeError("fund snapshot or seed store changed")
    (directory / "switch-crossover.md").write_text(report(result, claim), encoding="utf-8")
    (directory / "switch-crossover.json").write_text(
        json.dumps({"claim": claim, "seed_sha256": original, **result}, indent=2) + "\n", encoding="utf-8",
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, required=True)
    args = parser.parse_args()
    value = demo(args.reports)
    print(f"Same-day ACH: {value['before']['modeled_lower_cost']}. "
          f"One-day ACH: {value['after']['modeled_lower_cost']}. "
          f"Tie in ACH calendar days: {value['tie_at_ach_calendar_days_exact'] or 'unknown'}.")
    print(f"All-in switch cost unknown. Verify the outputs under {args.reports}.")


if __name__ == "__main__":
    main()
