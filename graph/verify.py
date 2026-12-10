"""Verifier: recompute every number from raw graph rows in plain code. The LLM never does arithmetic."""
from __future__ import annotations


def shares(rows, key="usd"):
    tot = sum(r[key] for r in rows)
    return tot, [{**r, "share_pct": round(100 * r[key] / tot, 2)} for r in rows] if tot else []


def hhi(rows, key="usd"):
    """Herfindahl-Hirschman index on 0-10,000 scale. Above 2,500 is conventionally 'highly concentrated'."""
    tot = sum(r[key] for r in rows)
    return round(sum((100 * r[key] / tot) ** 2 for r in rows)) if tot else None


def custody_concentration(rows, all_aum):
    """Share of total AUM (all funds with an AUM figure) sitting with each custodian; funds with no custodian edge are listed as unknown."""
    amounts = {r["fund"]: r["aum"] for r in all_aum}
    total = sum(amounts.values())
    by = {}
    for r in rows:
        groups = by.setdefault(r["custodian"], {"confirmed": set(), "unconfirmed": set()})
        key = "confirmed" if r["status"] == "confirmed" else "unconfirmed"
        groups[key].add(r["fund"])

    out = []
    confirmed_funds = set()
    for custodian, groups in by.items():
        confirmed = groups["confirmed"]
        unconfirmed = groups["unconfirmed"] - confirmed
        confirmed_funds.update(confirmed)
        amount = sum(amounts.get(fund, 0) for fund in confirmed)
        possible = sum(amounts.get(fund, 0) for fund in unconfirmed)
        out.append({
            "custodian": custodian, "aum": amount, "possible_additional_aum": possible,
            "share_of_total_pct": round(100 * amount / total, 1) if total else None,
            "possible_additional_share_pct": round(100 * possible / total, 1) if total else None,
            "funds": sorted(confirmed), "unconfirmed": sorted(unconfirmed),
        })

    reported = {r["fund"] for r in rows}
    unknown = [fund for fund in amounts if fund not in reported]
    unresolved = [fund for fund in amounts if fund not in confirmed_funds]
    return {
        "total_aum": total, "custodians": sorted(out, key=lambda row: -row["aum"]),
        "no_custodian_on_record": unknown, "unknown_aum": sum(amounts[fund] for fund in unknown),
        "without_confirmed_custody": unresolved,
        "aum_without_confirmed_custody": sum(amounts[fund] for fund in unresolved),
    }


def net_apy(apy, fees):
    """Displayed APY is already net of fund-level fees on DefiLlama; we report fees next to it and do NOT subtract again."""
    return {"displayed_apy_pct": apy, "fees": fees, "note": "APY from DefiLlama is a displayed rate; the graph does not decompose it further because gross yield is not sourced."}
