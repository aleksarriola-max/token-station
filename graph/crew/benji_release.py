"""Build one verified offline BENJI demo ZIP from a committed Git revision."""
import argparse
from datetime import date, datetime
from hashlib import sha256
from html import escape
from importlib.metadata import version
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import relate

from graph.crew.auditor import audit
from graph.crew.briefer import brief
from graph.crew.common import finish_run, start_run, timestamp
from graph.crew.evidence_view import evidence_view
from graph.crew.impact import state
from graph.crew.research_demo import demo
from graph.crew.researcher import task_for


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def withdraw_for_demo(g, candidate: dict, impact: dict, day: date) -> None:
    """Simulate loss of BENJI's reviewed binding on the release's disposable copy."""
    run = start_run(g, "Demo evidence withdrawal", candidate)
    # The historical proposal and Source remain in the graph.
    removed = g.execute(
        "MATCH (p:Proposal {status:'promoted'})-[:FROM]->(s:Source {url:$url, date:$as_of}) "
        "MATCH (p)-[:FOR]->(f:Fund {id:$fund}) "
        "MATCH (p)-[:FOR_TASK]->(t:Task) "
        "MATCH (f)-[fact:HAS_FACT {field:'auditor', asOf:$as_of, status:'confirmed'}]->(s) "
        "MATCH (f)-[edge:AUDITED_BY {source:$url, asOf:$as_of, scope:$scope, status:'confirmed'}]"
        "->(:Auditor {name:$value}) "
        "MATCH (r:Run {id:$run}) "
        "DELETE edge, fact MERGE (p)-[:REEXAMINED_BY]->(r) "
        "SET p.status='withdrawn', p.withdrawnAt=$now, t.reviewCycle=coalesce(t.reviewCycle,0)+1 "
        "RETURN p.id AS id",
        {**candidate, "run": run, "now": timestamp()},
    ).data
    if len(removed) != 1:
        raise RuntimeError("withdrawal must remove exactly the approved dated binding")

    audit(g, day)
    impact["after_withdrawal"] = state(g, "benji", candidate["value"])
    if impact["after_withdrawal"] != impact["before"]:
        raise RuntimeError("withdrawal did not restore the watched baseline")
    task_for(g, "benji", "auditor")
    g.execute("MATCH (p:Proposal {id:$id}) SET p.impact=$impact",
              {"id": removed[0]["id"], "impact": json.dumps(impact, sort_keys=True)})
    finish_run(g, run)


def verify_saved_view(database: Path, page: Path, expected: dict, provider: str, scratch: Path) -> None:
    copyfile(database, scratch / "check.rl")
    graph = relate.Database(str(scratch / "check.rl"))
    try:
        if state(graph, "benji", provider) != expected:
            raise RuntimeError(f"{database.name} reopened with different graph results")
        if evidence_view(graph, "benji", scratch).read_bytes() != page.read_bytes():
            raise RuntimeError(f"{database.name} reopened with a different evidence view")
    finally:
        graph.close()


def release(out: Path) -> None:
    if git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("commit tracked changes before building a revision-bound release")
    revision = git("rev-parse", "HEAD")
    day = datetime.fromisoformat(git("show", "-s", "--format=%cI", revision)).date()
    source_store = ROOT / "data/tokenstation.rl"
    source_hash = sha256(source_store.read_bytes()).hexdigest()
    candidate = json.loads((ROOT / "data/research/benji-auditor.json").read_text())

    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as temporary:
        base = Path(temporary)
        root = base / "benji"
        root.mkdir()
        approved_store = root / "approved.rl"
        copyfile(source_store, approved_store)
        graph = relate.Database(str(approved_store))
        try:
            demo(graph, [candidate], root, day)
            approved_view = evidence_view(graph, "benji", root)
        finally:
            graph.close()
        impact_file = root / "impact.json"
        impact = json.loads(impact_file.read_text())
        approved_hash = sha256(approved_store.read_bytes()).hexdigest()

        withdrawn = root / "withdrawn"
        withdrawn.mkdir()
        withdrawn_store = withdrawn / "audit.rl"
        copyfile(approved_store, withdrawn_store)
        graph = relate.Database(str(withdrawn_store))
        try:
            withdraw_for_demo(graph, candidate, impact, day)
            withdrawn_view = evidence_view(graph, "benji", withdrawn)
            brief(graph, withdrawn, day)
        finally:
            graph.close()
        impact_file.write_text(json.dumps(impact, indent=2) + "\n", encoding="utf-8")

        verify_saved_view(approved_store, approved_view, impact["after_approval"], candidate["value"], base)
        verify_saved_view(withdrawn_store, withdrawn_view, impact["after_withdrawal"], candidate["value"], base)
        if ('data-edge="AUDITED_BY"' not in approved_view.read_text()
                or "Exact approval path unavailable." not in withdrawn_view.read_text()):
            raise RuntimeError("the views do not distinguish the approved and withdrawn evidence paths")
        if (sha256(approved_store.read_bytes()).hexdigest() != approved_hash
                or sha256(source_store.read_bytes()).hexdigest() != source_hash
                or git("rev-parse", "HEAD") != revision):
            raise RuntimeError("an input changed during release generation")

        (root / "index.html").write_text(
            '<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>BENJI evidence demo</title><style>body{font:1rem/1.6 system-ui;'
            'max-width:48rem;margin:3rem auto;padding:0 1rem}code{overflow-wrap:anywhere}</style>'
            '<main><h1>What did the BENJI evidence change?</h1>'
            '<ol><li><a href="evidence.html">Review the evidence and approval path</a>. '
            'See why the custody proposal was rejected, which finding approval resolved, '
            'and why retrying leaves one auditor edge.</li>'
            '<li><a href="withdrawn/evidence.html">Inspect the simulated withdrawal</a>. '
            'The same auditor finding reopens and its research task returns to open. '
            'BENJI custody stays unknown and the saved BNY Mellon custody claim stays fresh.</li></ol>'
            f'<p><a href="{escape(candidate["url"], quote=True)}">SEC filing</a> · '
            f'Evidence effective {escape(candidate["as_of"])} · Published {escape(candidate["published"])}</p>'
            '<p><a href="approved.rl">Approved Relate store</a> · '
            '<a href="withdrawn/audit.rl">Withdrawal Relate store</a> · '
            '<a href="impact.json">Comparison data</a> · <a href="manifest.json">Release manifest</a></p>'
            f'<p>Source revision <code>{revision}</code></p></main></html>',
            encoding="utf-8",
        )
        manifest = {
            "revision": revision, "replay_date": day.isoformat(), "relate_db": version("relate-db"),
            "seed_sha256": source_hash, "reviewed_evidence": candidate,
            "sha256": {path.relative_to(root).as_posix(): sha256(path.read_bytes()).hexdigest()
                       for path in sorted(root.rglob("*")) if path.is_file()},
        }
        (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        archive = base / "release.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
            for path in sorted(root.rglob("*")):
                if path.is_file():
                    bundle.write(path, path.relative_to(root))
        # Publish the completed file in one step, without replacing an existing release.
        out.hardlink_to(archive)
    print(f"Verified release at {out} from {revision}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Path to a new ZIP file")
    args = parser.parse_args()
    release(args.output.resolve())


if __name__ == "__main__":
    main()
