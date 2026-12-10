"""Generate the public judge walkthrough from reproducible Relate replays."""
import argparse
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import json
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import relate

from graph.crew.research_demo import demo
from graph.crew.researcher import read_evidence

WATCHED = {
    "auditor": "Auditor on record",
    "auditor_dates": "Evidence date",
    "auditor_effects": "Matching auditor edges",
    "auditor_funds": "Funds linked to this auditor",
    "auditor_finding": "Missing-auditor finding",
    "custodian": "Custodian on record",
    "custody_finding": "Missing-custodian finding",
    "bny_custody_claim": "Saved BNY Mellon custody claim",
}


def cell(value: str | int | list[str]) -> str:
    text = (", ".join(value) or "None on record") if isinstance(value, list) else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def generate() -> str:
    lines = [
        "# What did the new evidence change?",
        "",
        "A fund's auditor is missing from the risk graph. A source names a provider, "
        "but can it also answer who holds the assets? Follow two real investigations and "
        "compare the answers Relate returned after each review decision.",
        "",
        "1. **Reject the custody proposal.** The evidence concerns the audit role. "
        "The watched graph answers stay the same.",
        "2. **Approve the auditor proposal.** Relate records the dated dependency. "
        "The next audit resolves the missing-auditor finding.",
        "3. **Recheck the other conclusions.** Custody stays unknown and the saved "
        "BNY Mellon custody claim stays fresh. Retrying approval leaves one matching auditor edge.",
        "",
        "These are recorded outputs from isolated copies of the committed Relate database. "
        "The tables show what the graph knew under each review decision.",
    ]
    evidence = read_evidence(ROOT / "data/research")
    for candidate in evidence:
        fund = candidate["fund"]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "audit.rl"
            copyfile(ROOT / "data/tokenstation.rl", path)
            graph = relate.Database(str(path))
            try:
                with redirect_stdout(StringIO()):
                    demo(graph, evidence, root, date.fromisoformat(candidate["published"]), fund=fund)
            finally:
                graph.close()
            impact = json.loads((root / "impact.json").read_text())
        lines.extend([
            "",
            f"## {fund.upper()}",
            "",
            f"**Source location** · {candidate['location']}. [Open the primary source]({candidate['url']})",
            "",
            "| Watched graph result | Before review | After rejection | After approval | After approval retry |",
            "|---|---|---|---|---|",
        ])
        for key, label in WATCHED.items():
            values = [cell(impact[stage][key]) for stage in ("before", "after_rejection", "after_approval", "after_retry")]
            lines.append("| " + " | ".join([label, *values]) + " |")
    lines.extend([
        "",
        "## Reproduce either investigation",
        "",
        "```sh",
        "git clone --branch relate-cypher --single-branch https://github.com/aleksarriola-max/token-station.git",
        "cd token-station",
        "python3 -m venv .venv",
        ". .venv/bin/activate",
        "python -m pip install -r graph/requirements.txt",
        "python graph/crew/research_demo.py --fund ousg --approve --reports reports/ousg --save-graph reports/ousg/audit.rl",
        "```",
        "",
        "The command writes a portable Relate database, an HTML review trail, and the "
        "comparison data. Swap `ousg` for `benji` to replay the other evidence file.",
        "",
        "Inspect the saved graph with `python graph/crew/evidence_view.py reports/ousg/audit.rl "
        "--fund ousg --reports reports/reopened`. The HTML view links each proposal to the "
        "research task, fund, source, finding, and Run.",
        "",
        "[Recording guide](docs/evidence-demo.md) · [Implementation and data scope](README.md) · "
        "[CI runs](https://github.com/aleksarriola-max/token-station/actions/workflows/evidence-impact.yml)",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "JUDGE.md"
    result = generate()
    if args.check:
        if not path.exists() or path.read_text(encoding="utf-8") != result:
            parser.exit(1, "JUDGE.md differs from the verified replay. Run python graph/crew/judge_packet.py.\n")
        print("JUDGE.md matches both verified replays")
    else:
        path.write_text(result, encoding="utf-8")


if __name__ == "__main__":
    main()
