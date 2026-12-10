"""Replay one real evidence handoff on an isolated copy of the Relate graph."""
import argparse
from datetime import date
from pathlib import Path
import json
from shutil import copyfile, copyfileobj
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import relate

from graph import xray

from graph.crew.auditor import audit
from graph.crew.briefer import brief
from graph.crew.common import finish_run, start_run, timestamp
from graph.crew.evidence_view import evidence_view
from graph.crew.impact import BASELINE, state
from graph.crew.live_evidence import REPORTS, discover_report, verify_live_report
from graph.crew.researcher import promote, read_evidence, record_proposal, research, task_for


def demo(g, evidence: list[dict], reports: Path, day: date, *, fund: str = "benji",
         model: bool = False) -> dict:
    audit(g, day)
    task = task_for(g, fund, "auditor")
    candidate = next(row for row in evidence if row["fund"] == fund and row["role"] == "auditor")
    print(f"Auditor → Finding → Task {task['id']}")
    xray.record(g, BASELINE)
    baseline = state(g, fund, candidate["value"])
    before = brief(g, reports / "before", day)
    custody = task_for(g, fund, "custodian")
    wrong_role_run = start_run(g, "Reviewer", {"task": custody["id"], "fixture": "wrong role"})
    rejected = record_proposal(g, custody, wrong_role_run, candidate)
    try:
        promote(g, rejected, evidence, approved=True)
    except ValueError as error:
        print(f"Rejected wrong-role evidence: {error}")
        finish_run(g, wrong_role_run)
    else:
        finish_run(g, wrong_role_run, "failed")
        raise RuntimeError("wrong role passed verification")
    if research(g, fund, "custodian", evidence) is not None:
        raise RuntimeError("expected insufficient evidence for custody")
    after_rejection = state(g, fund, candidate["value"])
    if after_rejection != baseline:
        raise RuntimeError("a rejected proposal changed the verified risk results")
    print("Custodian remains unknown after research.")
    proposal = research(g, fund, "auditor", evidence, model=model)
    if proposal is None:
        raise ValueError("Researcher abstained; no proposal to promote")
    print(f"Researcher → Proposal {proposal}")
    promote(g, proposal, evidence, approved=True)
    audit(g, day)
    after = brief(g, reports / "after", day)
    rows = g.execute(
        "MATCH (p:Proposal {id:$id})-[:FOR_TASK]->(t:Task)-[:RESOLVES]->(f:Finding), "
        "(p)-[:FROM]->(s:Source), (p)-[:FOR]->(fund:Fund)-[r:AUDITED_BY]->(a:Auditor) "
        "WHERE r.source=s.url "
        "RETURN f.status AS finding, t.status AS task, p.status AS proposal, "
        "fund.id AS fund, a.name AS provider, r.asOf AS asOf, s.url AS source",
        {"id": proposal},
    ).data
    row = rows[0]
    after_approval = state(g, fund, candidate["value"])
    if (after_approval["auditor_finding"] != "resolved"
            or fund.upper() not in after_approval["auditor_funds"]
            or after_approval["custodian"] != baseline["custodian"]
            or after_approval["custody_finding"] != baseline["custody_finding"]
            or after_approval["bny_custody_claim"] != "FRESH"):
        raise RuntimeError("the verified impact exceeded or missed the proposed relationship")
    if promote(g, proposal, evidence, approved=True):
        raise RuntimeError("retry reported a new promotion")
    after_retry = state(g, fund, candidate["value"])
    if (after_retry != after_approval
            or after_retry["auditor_effects"] != baseline["auditor_effects"] + 1):
        raise RuntimeError("graph readback did not confirm exactly one approved auditor edge")
    comparison = {
        "fund": fund, "provider": candidate["value"], "before": baseline,
        "after_rejection": after_rejection, "after_approval": after_approval,
        "after_retry": after_retry,
    }
    g.execute("MATCH (p:Proposal {id:$id}) SET p.impact=$impact",
              {"id": proposal, "impact": json.dumps(comparison, sort_keys=True)})
    (reports / "impact.json").write_text(json.dumps(comparison, indent=2) + "\n", encoding="utf-8")
    print("Impact: rejected evidence changed no watched results; approval added the auditor dependency.")
    print("Custody still unknown. Saved BNY Mellon custody claim remains FRESH.")
    print("Approval retry: Relate confirmed one auditor edge and no duplicate effect.")
    print(f"{row['fund'].upper()} → AUDITED_BY → {row['provider']} ({row['asOf']})")
    print(f"Finding {row['finding']} · Task {row['task']} · Proposal {row['proposal']}")
    print(f"Source {row['source']}\nBefore {before}\nAfter  {after}")
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--save-graph", type=Path, help="Save the completed Relate graph to a new file.")
    parser.add_argument("--fund", choices=REPORTS, default="benji")
    parser.add_argument("--model", action="store_true", help="Use Anthropic to propose from the evidence.")
    live = parser.add_mutually_exclusive_group()
    live.add_argument("--live-source", action="store_true", help="Fetch and verify the issuer report.")
    live.add_argument("--discover", action="store_true", help="Find the issuer report with Anthropic web search.")
    parser.add_argument("--approve", action="store_true", required=True,
                        help="Approve the reviewed demo evidence on the isolated copy.")
    args = parser.parse_args()
    if args.save_graph and args.save_graph.exists():
        parser.error("--save-graph must point to a new file")
    evidence = read_evidence(ROOT / "data/research")
    proof = None
    if args.live_source or args.discover:
        url = discover_report(args.fund) if args.discover else REPORTS[args.fund]
        verified, proof = verify_live_report(url)
        evidence = [verified]
        print(f"Issuer report verified · {verified['location']} · SHA-256 {proof}")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "demo.rl"
        copyfile(ROOT / "data/tokenstation.rl", path)
        g = relate.Database(str(path))
        try:
            row = demo(g, evidence, args.reports, date.today(), fund=args.fund,
                       model=args.model or args.discover)
            if proof:
                g.execute(
                    "MATCH (s:Source {url:$url, date:$date}) "
                    "SET s.sha256=$hash, s.liveVerifiedAt=$now",
                    {"url": row["source"], "date": row["asOf"], "hash": proof, "now": timestamp()},
                )
            print(f"Evidence view {evidence_view(g, args.fund, args.reports)}")
        finally:
            g.close()
        if args.save_graph:
            args.save_graph.parent.mkdir(parents=True, exist_ok=True)
            with path.open("rb") as source, args.save_graph.open("xb") as destination:
                copyfileobj(source, destination)
            print(f"Saved Relate graph {args.save_graph}")


if __name__ == "__main__":
    main()
