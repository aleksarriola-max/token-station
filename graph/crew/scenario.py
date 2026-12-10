"""Evaluate a hypothetical dependency shock without imputing a loss."""
import json
import os

from graph import xray
from graph.agent import MODEL

from .common import SUBJECT_KEYS, finish_run, start_run, write_claim
from .sweeper import evidence

SHOCKS = {"outage", "downgrade", "congestion"}
SEVERITIES = {"low", "medium", "high"}
LIQUIDITY = ("settlement_speed", "redemption_cutoff", "redemption_limit", "redemption_route",
             "redemption_route_standard", "redeem_24x7", "redemption_business_days_only",
             "circle_usdc_offramp")


def propose(question: str) -> dict:
    """Translate free text to a proposal; scenario() validates it against Relate."""
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    result = client.messages.create(
        model=MODEL, max_tokens=200,
        system=('Return only a JSON object with "node", "kind" (outage, downgrade, congestion), '
                'and "severity" (low, medium, high). Preserve the exact named node.'),
        messages=[{"role": "user", "content": question}],
    )
    return json.loads(result.content[0].text)


def scenario(g, spec: dict, *, model: str = "offline") -> dict:
    if (not isinstance(spec, dict) or set(spec) != {"node", "kind", "severity"}
            or not all(isinstance(value, str) and value for value in spec.values())
            or spec["kind"] not in SHOCKS or spec["severity"] not in SEVERITIES):
        raise ValueError("expected a node, supported shock kind, and low/medium/high severity")
    run = start_run(g, "Scenario", spec, model=model)
    try:
        matches = []
        prefix, separator, name = spec["node"].partition(":")
        if not separator:
            name = spec["node"]
        for label in (*xray.PROVIDER, "Obligor", "Eligibility"):
            if separator and label != prefix:
                continue
            key = SUBJECT_KEYS[label]
            if g.execute(f"MATCH (n:{label} {{{key}:$node}}) RETURN n LIMIT 1", {"node": name}).data:
                matches.append(label)
        if len(matches) != 1:
            raise ValueError(f"unknown or ambiguous graph node: {spec['node']}")
        label = matches[0]
        result = xray.blast(g, name, label=label)
        sources = set(evidence(g, result))
        for dependent in result["dependents"]:
            params = {"id": dependent["fund"]}
            rows = g.execute(
                "MATCH (f:Fund {id:$id}) OPTIONAL MATCH (f)-[:REDEEMS_VIA]->(w:RedemptionWindow) "
                "RETURN w AS window, f.holdings_wam_days AS wam, f.holdings_asOf AS date", params,
            ).data
            row = rows[0]
            window = row["window"].properties if row["window"] is not None else {}
            dependent["liquidity"] = {}
            for field in LIQUIDITY:
                url, date = window.get(f"{field}_source"), window.get(f"{field}_asOf")
                if url and date:
                    sources.add((url, date))
                    dependent["liquidity"][field] = {"value": window[field], "source": url,
                                                       "asOf": date, "status": window[f"{field}_status"]}
            if row["wam"] is not None:
                holdings = g.execute(
                    "MATCH (:Fund {id:$id})-[h:HOLDS]->(:Asset) "
                    "WHERE h.asOf=$date RETURN DISTINCT h.source AS url",
                    {**params, "date": row["date"]},
                ).data
                if len(holdings) == 1 and holdings[0]["url"]:
                    url = holdings[0]["url"]
                    sources.add((url, row["date"]))
                    dependent["liquidity"]["wam_days"] = {"value": row["wam"], "source": url,
                                                            "asOf": row["date"]}
        result["shock"] = spec
        lines = [f"Hypothetical {spec['kind']} ({spec['severity']}) affecting {spec['node']}.",
                 xray.render(result)]
        for dependent in result["dependents"]:
            liquidity = dependent["liquidity"]
            fields = ", ".join(f"{key}: {v['value']} ({v.get('status', 'reported')}, {v['asOf']})"
                               for key, v in liquidity.items())
            lines.append(f"{dependent['fund'].upper()} liquidity: {fields or 'unknown'}.")
        lines.append("Actual loss, repricing, downtime, and missing liquidity terms are unknown.")
        claim = write_claim(g, run, "scenario", spec["node"], "\n".join(lines), result, sorted(sources))
        key = SUBJECT_KEYS[label]
        g.execute(
            f"MATCH (c:Claim {{id:$id}}), (n:{label} {{{key}:$node}}) MERGE (c)-[:ABOUT]->(n)",
            {"id": claim, "node": name},
        )
        finish_run(g, run)
        return {"id": claim, **result}
    except Exception:
        finish_run(g, run, "failed")
        raise
