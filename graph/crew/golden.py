"""Offline crew golden cases, with expectations derived from source files."""
from datetime import date
import json
from pathlib import Path
from shutil import copyfile
import sqlite3
from tempfile import TemporaryDirectory

import relate

from .auditor import audit
from .briefer import brief
from .ingestor import ingest
from .run import DEFAULT_SHOCKS
from .scenario import scenario
from .sweeper import sweep


def golden_cases(root: Path) -> list[tuple[str, object, object]]:
    data = root / "data"
    snapshots = data / "snapshots"
    metric_files = sorted(snapshots.glob("*-metrics.json"))
    metrics = [row for path in metric_files for row in json.loads(path.read_text())["rows"]]
    aum = {r["product_id"]: r["value"] for r in metrics if r["metric"] == "aum_usd"}
    holdings = json.loads((snapshots / "benji-holdings-2026-11-30.json").read_text())
    curated = json.loads((data / "curated/service-providers.json").read_text())["rows"]
    today = date.fromisoformat(metric_files[-1].name[:10])
    with sqlite3.connect(":memory:") as raw:
        for i, path in enumerate(sorted((root / "d1/migrations").glob("*.sql"))):
            raw.executescript(path.read_text())
            if i == 0:
                raw.executescript((root / "d1/oneline/seed.sql").read_text())
        for fund, field, name, status in raw.execute(
            "SELECT product_id, field, value, status FROM facts "
            "WHERE superseded_at IS NULL AND field IN ('custodian','auditor')"
        ):
            try:
                name = json.loads(name)
            except ValueError:
                pass
            curated.append({"fund": fund, "role": field, "name": name, "status": status})
        funds = {row[0] for row in raw.execute("SELECT id FROM products")}
    bny_name = "The Bank of New York Mellon"
    custody = {r["fund"]: r["status"] for r in curated
               if r["role"] == "custodian" and r["name"] == bny_name}
    observed = sum(aum.get(fund, 0) for fund in custody)
    confirmed = sum(aum.get(fund, 0) for fund, status in custody.items() if status == "confirmed")
    total = sum(aum.values())
    expected_orphans = sorted(funds - {r["fund"] for r in curated if r["role"] == "custodian"})
    obligor = DEFAULT_SHOCKS[1]["node"]
    expected_exposure = sum(r["market_value"] for r in holdings["rows"] if r["issuer"] == obligor)

    with TemporaryDirectory() as directory:
        path = Path(directory) / "golden.rl"
        copyfile(data / "tokenstation.rl", path)
        g = relate.Database(str(path))
        try:
            counts = ingest(g, snapshots)
            findings = audit(g, today)
            fingerprints = {f["id"] for f in findings}
            repeat = audit(g, today)
            report_data = sweep(g)
            bny = next(r for r in report_data["ranked_by_aum"]
                       if r["node"] == bny_name and r["kind"] == "Custodian")
            result = scenario(g, DEFAULT_SHOCKS[1])
            report = brief(g, path.parent, today).read_text()
            by_kind = {(f["kind"], f["fund"], f["field"]) for f in findings}
            evidence_cases = [
                (f"Which {field} reports are {kind}?", True, (kind, fund, field) in by_kind)
                for kind, fund, field in sorted({(r["status"], r["fund"], r["role"])
                                                for r in curated if r["status"] in {"conflicting", "unconfirmed"}})
            ]
            try:
                scenario(g, {"node": "No such node in snapshot", "kind": "outage", "severity": "high"})
            except ValueError:
                rejected = True
            else:
                rejected = False
            return [
                ("How many raw metric rows are represented?", len(metrics), counts["metrics"]),
                ("How many raw BENJI positions are represented?", len(holdings["rows"]), counts["holdings"]),
                ("Which funds have unknown custody?", expected_orphans,
                 sorted(f for kind, f, field in by_kind if (kind, field) == ("orphan", "custodian"))),
                ("Does a second audit preserve Finding identity?", True, fingerprints == {f["id"] for f in repeat}),
                ("What BNY share is on record including tentative links?", round(100 * observed / total, 1),
                 bny["share_of_total_aum_pct"]),
                ("What is the BNY confirmed-only lower bound?", round(100 * confirmed / total, 1),
                 bny["confirmed_lower_bound_pct"]),
                ("How much observed BNY AUM rests on tentative links?", observed - confirmed,
                 bny["of_which_unconfirmed_usd"]),
                ("How much BENJI exposure is linked to the shocked obligor?", expected_exposure,
                 result["total_exposure_usd"]),
                ("What BENJI WAM was sourced for the scenario?", holdings["wam_days"],
                 result["dependents"][0]["liquidity"]["wam_days"]["value"]),
                ("Does the brief include the scenario record and its raw-file exposure?", True,
                 result["id"] in report and f"${expected_exposure / 1e6:.0f}M" in report),
                ("Does the scenario reject a node absent from the graph?", True, rejected),
                *evidence_cases,
            ]
        finally:
            g.close()
