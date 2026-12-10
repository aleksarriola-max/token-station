"""Scan all known dependency nodes and measure observed concentration."""
from graph import verify, xray

from .common import finish_run, start_run, upsert_finding


def evidence(g, result: dict) -> list[tuple[str, str]]:
    sources = {(d["source"], d["asOf"]) for d in result["dependents"]
               if d.get("source") and d.get("asOf")}
    if "total_aum_usd" in result:
        sources.update((r["url"], r["date"]) for r in g.execute(
            "MATCH (f:Fund) WHERE f.aum_usd IS NOT NULL "
            "RETURN f.aum_source AS url, f.aum_asOf AS date"
        ).data if r["url"] and r["date"])
    return sorted(sources)


def sweep(g) -> dict:
    run = start_run(g, "Sweeper")
    try:
        rows = []
        hhi = {}
        for label in (*xray.PROVIDER, "Obligor", "Eligibility"):
            key = "who" if label == "Eligibility" else "name"
            names = g.execute(f"MATCH (n:{label}) RETURN n.{key} AS name ORDER BY name").data
            dimension = [xray.blast(g, n["name"], label=label) for n in names]
            if label in {"Custodian", "Obligor", "Chain"}:
                metric = "total_exposure_usd" if label == "Obligor" else "aum_at_stake_usd"
                hhi[label] = verify.hhi(dimension, key=metric)
            for result in dimension:
                tentative = result.get("of_which_unconfirmed_usd", 0)
                observed = result.get("aum_at_stake_usd")
                if observed is not None:
                    result["unconfirmed_share_pct"] = round(100 * tentative / observed, 1) if observed else None
                    total = result["total_aum_usd"]
                    result["confirmed_lower_bound_pct"] = round(100 * (observed - tentative) / total, 1) if total else None
                result["dimension_hhi"] = hhi.get(label)
                text = xray.render(result)
                if observed is not None:
                    text += (f"\nConfirmed-only lower bound: {result['confirmed_lower_bound_pct']}% of dated AUM. "
                             "The observed figure includes tentative relationships. Unknown amounts remain unknown.")
                else:
                    text += "\nMissing relationships and amounts are unknown."
                upsert_finding(g, run, "systemic", (label, result["node"]), text,
                               "medium" if tentative else "low", evidence(g, result), payload=result)
                rows.append(result)
        finish_run(g, run)
        return {
            "hhi": hhi,
            "ranked_by_aum": sorted(rows, key=lambda r: (-r.get("aum_at_stake_usd", 0), r["node"])),
            "ranked_by_unconfirmed_share": sorted(rows, key=lambda r: (-(r.get("unconfirmed_share_pct") or 0), r["node"])),
        }
    except Exception:
        finish_run(g, run, "failed")
        raise
