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
    total = sum(r["aum"] for r in all_aum)
    known = {r["fund"] for r in rows}
    by: dict[str, dict] = {}
    for r in rows:
        d = by.setdefault(r["custodian"], {"custodian": r["custodian"], "aum": 0, "funds": [], "unconfirmed": []})
        d["aum"] += r["aum"] or 0
        d["funds"].append(r["fund"])
        if r["status"] != "confirmed":
            d["unconfirmed"].append(r["fund"])
    out = sorted(by.values(), key=lambda d: -d["aum"])
    for d in out:
        d["share_of_total_pct"] = round(100 * d["aum"] / total, 1)
    unknown = [r for r in all_aum if r["fund"] not in known]
    return {"total_aum": total, "custodians": out, "no_custodian_on_record": [u["fund"] for u in unknown], "unknown_aum": sum(u["aum"] for u in unknown)}


def net_apy(apy, fees):
    """Displayed APY is already net of fund-level fees on DefiLlama; we report fees next to it and do NOT subtract again."""
    return {"displayed_apy_pct": apy, "fees": fees, "note": "APY from DefiLlama is a displayed rate; the graph does not decompose it further because gross yield is not sourced."}


def current_provider(rows: list[dict]) -> tuple[str | None, str | None]:
    """Resolve the latest non-period-limited provider evidence conservatively."""
    if not rows:
        return None, "missing_role"
    current = [row for row in rows if not row.get("periodOnly")]
    if not current:
        return None, "historical_role"
    newest = max(row["date"] for row in current)
    latest = [row for row in current if row["date"] == newest]
    status = {row["status"] for row in latest}
    names = {row["name"] for row in latest}
    if "conflicting" in status or len(names) != 1:
        return None, "conflicting_role"
    if status != {"confirmed"}:
        return None, "unconfirmed_role"
    return next(iter(names)), None
