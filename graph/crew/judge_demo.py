"""Build the timed, offline judge walkthrough and its Relate evidence bundle."""
import argparse
from hashlib import sha256
from fractions import Fraction
from html import escape
from importlib.metadata import version
import json
from pathlib import Path
from string import Template
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from graph.crew.benji_release import git
from graph.crew.route_crossover import usd

SCENES = (
    ("evidence", 32, "BENJI evidence",
     "Token Station audits six tokenized Treasury funds. Watch one gap. BENJI’s auditor starts unknown. "
     "Relate rejects the auditor document as custody evidence. Review approves it for the correct period. "
     "Approval retry leaves one edge. In a separate simulation, withdrawing that binding reopens the same finding. "
     "Custody stays unknown."),
    ("benchmark", 24, "Benchmark",
     "The three methods get the same answers. All thirteen warranted unknowns stay unknown. "
     "Relate adds the paths behind the answers. The crew keeps twenty-two brief links "
     "and records the remaining refusal, so the decisions can be inspected after reopening."),
    ("recovery", 23, "Agent recovery",
     "Now stop the Auditor after a finding commits. A fresh worker reads the task from Relate "
     "and resumes. The graph keeps the interrupted and successful runs, one current finding "
     "and one open research task. A second resume adds nothing."),
    ("switch", 30, "Switch crossover",
     "Now vary only the assumed ACH delay against the same USTB snapshot. The cash-leg ranking flips "
     "at just under eighteen hours. Same-day ACH costs zero in the model. At one day it costs "
     "five dollars and thirty-eight cents, versus four for the wire. Full switch cost stays unknown."),
)


def source(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def cards(items: list[tuple[str, str, str]]) -> str:
    content = "".join(
        f'<div class="card"><h2>{escape(label)}</h2><strong>{escape(value)}</strong>'
        f'<p>{escape(note)}</p></div>' for label, value, note in items
    )
    return f'<div class="cards">{content}</div>'


def table(headers: tuple, rows: list[tuple]) -> str:
    heading = "".join(f'<th scope="col">{escape(str(value))}</th>' for value in headers)
    body = "".join(
        f'<tr><th scope="row">{escape(str(name))}</th>'
        + "".join(f"<td>{escape(str(value))}</td>" for value in values) + "</tr>"
        for name, *values in rows
    )
    return f'<div class="table"><table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table></div>'


def proof(links: list[tuple[str, str]]) -> str:
    return '<div class="proof">' + "".join(
        f'<a href="{escape(path, quote=True)}">{escape(label)}</a>' for label, path in links
    ) + "</div>"


def render(root: Path, revision: str) -> None:
    impact = source(root / "benji/impact.json")
    evidence = source(root / "benji/manifest.json")["reviewed_evidence"]
    bench = source(root / "benchmark/benchmark.json")
    recovery = source(root / "recovery/recovery.json")["after_resume"]
    switch = source(root / "switch/switch-crossover.json")
    findings = recovery["findings"]
    [finding] = findings
    crossover = switch["tie_at_ach_calendar_days_exact"]
    tie = f"{crossover} calendar days (~{float(Fraction(crossover) * 24):.2f} hours)"

    stages = (
        ("What changes when evidence changes?",
         "Follow BENJI’s missing-auditor Finding through a wrong-role rejection, dated approval and simulated withdrawal.",
         cards([
             ("Before review", impact["before"]["auditor"][0], "Auditor Finding open"),
             ("Wrong role rejected", impact["after_rejection"]["auditor"][0], "Proposed evidence covers audit, not custody"),
             ("Auditor approved", impact["after_approval"]["auditor"][0], f"Fiscal period ended {evidence['as_of']}"),
             ("Simulated withdrawal", impact["after_withdrawal"]["auditor"][0], "The same Finding reopens"),
         ]) + f'<p class="note"><strong>{impact["after_retry"]["auditor_effects"]} auditor edge after approval retry.</strong> '
         f'Custody stays {escape(impact["after_retry"]["custodian"][0].lower())}. '
         f'The saved BNY Mellon custody claim stays {escape(impact["after_retry"]["bny_custody_claim"].lower())}.</p>'
         + proof([("Approved relationship path", "benji/evidence.html"),
                  ("Withdrawal readback", "benji/withdrawn/evidence.html"),
                  ("Approved Relate store", "benji/approved.rl")])),
        ("What does Relate add?",
         f"Same {len(bench['cases'])} questions and dated evidence. The three methods tie on accuracy.",
         table(("Method", "Exact decisions", "Justified unknown", "False certainty"), [
             (name, f'{row["exact_answer_or_abstention"]}/{row["cases"]}', row["justified_unknown"], row["false_certainty"])
             for arm, name in (("flat", "Flat retrieval"), ("cypher", "Read-only Cypher"), ("crew", "Offline crew"))
             for row in (bench["scores"][arm],)
         ]) + f'<p class="note"><strong>{bench["scores"]["cypher"]["native_witness"]} native evidence witnesses.</strong> '
         f'The crew preserves {bench["scores"]["crew"]["reopened_brief_lineage"]} brief links '
         f'and {bench["scores"]["crew"]["reopened_refusal_run"]} refusal Run after reopening the store.</p>'
         + proof([("Per-question results", "benchmark/benchmark.json"), ("Benchmark Relate store", "benchmark/crew.rl")])),
        ("What survives a worker stop?",
         "The Auditor exits after committing BENJI’s Finding. A new process reads the pending audit Task from Relate.",
         table(("Attempt", "Outcome", "Checkpoint"), [
             (row["attempt"], row["outcome"].capitalize(), row["checkpoint"].replace("_", " ").capitalize())
             for row in recovery["attempts"]
         ]) + f'<p class="note"><strong>{len(findings)} current Finding · '
         f'{len(recovery["research_tasks"])} open research task.</strong> Repeating resume adds no record.</p>'
         + f'<details><summary>Inspect the shared Finding ID</summary><code>{escape(finding["id"])}</code></details>'
         + proof([("Recovery receipt", "recovery/recovery.json"), ("Recovery Relate store", "recovery/recovery.rl")])),
        ("When does the cheaper cash leg change?",
         f'Only ACH’s assumed delay changes. The model holds {usd(switch["amount_usd"])} and USTB’s '
         f'{switch["fund_metric"]["value"]}% historical APY fixed. FedWire stays at zero elapsed days.',
         table(("Assumed ACH delay", "ACH modeled", "FedWire modeled", "Lower cost"), [
             (label, usd(case["modeled_cost_usd_exact"]["ACH"]), usd(case["modeled_cost_usd_exact"]["FedWire"]),
              case["modeled_lower_cost"])
             for key, label in (("before", "Same-day"), ("at_tie", tie),
                                ("after", "One calendar day"), ("missing_ach_time", "Unknown"))
             for case in (switch[key],)
         ]) + '<p class="note"><strong>Full fund-switch cost is unknown.</strong> '
         'This compares the published cash withdrawal fee and modeled time cost.</p>'
         + proof([("Calculation and source inputs", "switch/switch-crossover.json"),
                  ("Crossover Relate store", "switch/switch-crossover.rl")])),
    )
    sections = "\n".join(
        f'<section class="scene" id="{slug}" data-seconds="{seconds}" aria-labelledby="{slug}-title">'
        f'<h1 id="{slug}-title" tabindex="-1">{escape(title)}</h1><p class="lead">{escape(intro)}</p>'
        f'{body}</section>'
        for (slug, seconds, _, _), (title, intro, body) in zip(SCENES, stages, strict=True)
    )
    template = Template(Path(__file__).with_suffix(".html").read_text(encoding="utf-8"))
    (root / "index.html").write_text(template.substitute(scenes=sections, revision=revision[:12]), encoding="utf-8")
    script = ["# Token Station judge walkthrough", "", "Open index.html and select Start timed demo.", ""]
    elapsed = 0
    for _, seconds, name, line in SCENES:
        start = f"{elapsed // 60}:{elapsed % 60:02d}"
        elapsed += seconds
        end = f"{elapsed // 60}:{elapsed % 60:02d}"
        script.extend([f"## {start}–{end} · {name}", "", line, ""])
    (root / "walkthrough.md").write_text("\n".join(script), encoding="utf-8")


def run(script: str, *args: str) -> None:
    subprocess.run([sys.executable, str(ROOT / "graph/crew" / script), *args],
                   cwd=ROOT, check=True, timeout=90)


def build(output: Path) -> None:
    duration = sum(seconds for _, seconds, _, _ in SCENES)
    if not 0 < duration < 120:
        raise ValueError("the timed walkthrough must fit within two minutes")
    if output.exists():
        raise FileExistsError(output)
    if git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("build the judge demo from a committed checkout")
    revision = git("rev-parse", "HEAD")
    seed = ROOT / "data/tokenstation.rl"
    expected_hash = sha256(seed.read_bytes()).hexdigest()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        scratch = Path(temporary)
        root = scratch / "demo"
        run("benji_release.py", str(scratch / "benji.zip"))
        with ZipFile(scratch / "benji.zip") as benji:
            benji.extractall(root / "benji")
        for script, folder in (("benchmark.py", "benchmark"), ("recovery.py", "recovery"),
                               ("route_crossover.py", "switch")):
            command = ("demo",) if folder == "recovery" else ()
            run(script, *command, "--reports", str(root / folder))
        (root / "recovery/recovery.rl.worker.lock").unlink(missing_ok=True)
        paths = ("benji/manifest.json", "benchmark/benchmark.json", "recovery/recovery.json",
                 "switch/switch-crossover.json")
        if (any(source(root / path)["seed_sha256"] != expected_hash for path in paths)
                or sha256(seed.read_bytes()).hexdigest() != expected_hash
                or source(root / paths[0])["revision"] != revision
                or git("rev-parse", "HEAD") != revision
                or git("status", "--porcelain", "--untracked-files=no")):
            raise RuntimeError("the four proofs must use one revision and one initial store")
        render(root, revision)
        files = sorted(path for path in root.rglob("*") if path.is_file())
        manifest = root / "manifest.json"
        manifest.write_text(json.dumps({
            "revision": revision, "relate_db": version("relate-db"), "seed_sha256": expected_hash,
            "timed_walkthrough_seconds": duration,
            "sha256": {path.relative_to(root).as_posix(): sha256(path.read_bytes()).hexdigest() for path in files},
        }, indent=2) + "\n", encoding="utf-8")
        archive = scratch / "judge-demo.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
            for path in [*files, manifest]:
                bundle.write(path, path.relative_to(root))
        output.hardlink_to(archive)
    print(f"Verified offline judge bundle at {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Path to a new ZIP file")
    args = parser.parse_args()
    build(args.output.resolve())


if __name__ == "__main__":
    main()
