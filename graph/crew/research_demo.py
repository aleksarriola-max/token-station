"""Replay one real evidence handoff on an isolated copy of the Relate graph."""
import argparse
from datetime import date
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import relate

from graph.crew.auditor import audit
from graph.crew.briefer import brief
from graph.crew.researcher import promote, read_evidence, research, task_for, verify_candidate


def demo(g, evidence: list[dict], reports: Path, day: date, *, model: bool = False) -> dict:
    audit(g, day)
    task = task_for(g, "benji", "auditor")
    print(f"Auditor → Finding → Task {task['id']}")
    before = brief(g, reports / "before", day)
    try:
        verify_candidate(evidence[0], "benji", "custodian", evidence)
    except ValueError as error:
        print(f"Rejected wrong-role evidence: {error}")
    else:
        raise RuntimeError("wrong role passed verification")
    proposal = research(g, "benji", "auditor", evidence, model=model)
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
    print(f"{row['fund'].upper()} → AUDITED_BY → {row['provider']} ({row['asOf']})")
    print(f"Finding {row['finding']} · Task {row['task']} · Proposal {row['proposal']}")
    print(f"Source {row['source']}\nBefore {before}\nAfter  {after}")
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--approve", action="store_true", required=True,
                        help="Approve the reviewed demo evidence on the isolated copy.")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        path = Path(directory) / "demo.rl"
        copyfile(ROOT / "data/tokenstation.rl", path)
        g = relate.Database(str(path))
        try:
            demo(g, read_evidence(ROOT / "data/research"), args.reports, date.today(), model=args.model)
        finally:
            g.close()


if __name__ == "__main__":
    main()
