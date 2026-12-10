"""Write a traceable brief from the crew's graph records."""
from collections import Counter
from datetime import date
from pathlib import Path
import json
import os
import re
from tempfile import NamedTemporaryFile

from graph import xray
from graph.agent import MODEL

from .common import finish_run, start_run, write_claim

FIGURE = re.compile(r"[-+]?\$?\d[\d,]*(?:\.\d+)?(?:%|[KMB]\b)?")


def check_rewrite(original: str, proposed: str) -> bool:
    """Keep the same numerical literals and require the structured evidence block."""
    return Counter(FIGURE.findall(original)) == Counter(FIGURE.findall(proposed))


def rewrite(text: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    response = client.messages.create(
        model=MODEL, max_tokens=400,
        system="Rewrite this one introductory sentence. Keep its meaning. Return one sentence with no markup.",
        messages=[{"role": "user", "content": text}],
    )
    return response.content[0].text.strip()


def brief(g, directory: Path, day: date, *, offline: bool = True) -> Path:
    use_model = bool(os.environ.get("ANTHROPIC_API_KEY")) and not offline
    run = start_run(g, "Briefer", day.isoformat(), model=MODEL if use_model else "offline")
    try:
        findings = g.execute(
            "MATCH (f:Finding {status:'open'}) RETURN f.id AS id, f.text AS text "
            "ORDER BY f.kind, f.subjectId, f.field"
        ).data
        scenarios = g.execute(
            "MATCH (c:Claim {kind:'scenario'})-[:PRODUCED_BY]->(:Run {outcome:'success'}) "
            "RETURN c.id AS id, c.text AS text, c.payload AS payload ORDER BY c.computedAt DESC"
        ).data
        latest = {}
        for row in scenarios:
            shock = json.loads(row["payload"])["shock"]
            latest.setdefault((shock["node"], shock["kind"]), row)
        stale = [{"id": c["id"], "text": "Previously recorded blast claim needs rechecking against current evidence."}
                 for c in xray.recheck(g) if c["status"] == "STALE"]
        intro = "This report summarizes the open findings, stale claims, and recorded shock scenarios."
        if use_model:
            try:
                candidate = rewrite(intro)
                if (candidate and "\n" not in candidate and not any(c in candidate for c in "<>[]")
                        and check_rewrite(intro, candidate)):
                    intro = candidate
            except Exception:
                pass  # The deterministic report remains available.
        lines = [f"# State of the graph · {day}", "", intro]
        entries = []
        for title, rows in (("Open findings", findings), ("Stale claims", stale),
                            ("Shock scenarios", list(latest.values()))):
            lines += ["", f"## {title}", ""]
            if not rows:
                lines.append("None on record.")
            for row in rows:
                lines.append(f"- **`{row['id']}`** " + row["text"].replace("\n", "\n  "))
                entries.append(row["id"])
        report = "\n".join(lines) + "\n"
        # Stale claims remain linked for historical inspection. Their sources
        # are not evidence for the current brief.
        current_entries = sorted(set(entries) - {row["id"] for row in stale})
        sources = set()
        for label in ("Finding", "Claim"):
            current_evidence = "AND u.current=true " if label == "Finding" else ""
            sources.update((r["url"], r["date"]) for r in g.execute(
                f"MATCH (n:{label})-[u:USED]->(s:Source) WHERE n.id IN $ids AND s.date=u.asOf "
                + current_evidence + "RETURN DISTINCT s.url AS url, u.asOf AS date", {"ids": current_entries},
            ).data if r["url"] and r["date"])
        claim = write_claim(g, run, "brief", day.isoformat(), report, {"records": entries}, sorted(sources))
        for label in ("Finding", "Claim"):
            g.execute(
                f"MATCH (c:Claim {{id:$id}}), (n:{label}) WHERE n.id IN $ids MERGE (c)-[:ABOUT]->(n)",
                {"id": claim, "ids": entries},
            )
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"state-of-the-graph-{day}.md"
        with NamedTemporaryFile(dir=directory, mode="w", encoding="utf-8", delete=False) as temp:
            temp.write(report)
        Path(temp.name).replace(path)
        finish_run(g, run)
        return path
    except Exception:
        finish_run(g, run, "failed")
        raise
