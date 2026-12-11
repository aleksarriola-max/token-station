"""Save and recheck explicit offline questions in a separate Relate ledger."""
import argparse
from datetime import UTC, datetime
from pathlib import Path
import json

import relate

import agent
from review import canonical, digest


def compare(graph, plan):
    evidence = agent.verify(plan, agent.retrieve(graph, plan))
    abstain, notes = agent.critic(plan, evidence)
    text = ("I can't answer that from the graph. " + " ".join(notes) if abstain
            else agent.write_offline(plan, evidence, notes))
    # Relate may return equivalent rows in another physical order after a rebuild.
    return {"evidence": stable(evidence), "abstained": abstain, "notes": sorted(notes), "text": text}


def fingerprint(answer):
    return digest({key: answer[key] for key in ("evidence", "abstained", "notes")})


def stable(value):
    if isinstance(value, list):
        return sorted((stable(item) for item in value), key=canonical)
    if isinstance(value, dict):
        return {key: stable(item) for key, item in value.items()}
    return value


def citations(value):
    if isinstance(value, dict):
        source, date = value.get("source"), value.get("asOf")
        if isinstance(source, str) and isinstance(date, str):
            yield source, date
        for item in value.values():
            yield from citations(item)
    elif isinstance(value, list):
        for item in value:
            yield from citations(item)


def remember(graph, ledger, question):
    question = question.strip()
    if not 0 < len(question) <= 500:
        raise ValueError("Enter an offline question of up to 500 characters.")
    plan = agent.route(question, use_llm=False)
    if plan["tool"] == "out_of_scope":
        raise ValueError("This question is outside the offline graph tools.")
    result = compare(graph, plan)
    signature = fingerprint(result)
    key = digest([question, plan, signature])
    created = datetime.now(UTC).isoformat()
    query = agent.Q.MARKET_CHANGE_QUERY if plan["tool"] == "market_change" else None
    ledger.execute("""
        MERGE (q:Question {text:$question})
        MERGE (a:Answer {id:$id})
        ON CREATE SET a.plan=$plan, a.fingerprint=$fingerprint, a.snapshot=$snapshot, a.savedAt=$at
        SET a.text=coalesce(a.text,$text), a.cypher=coalesce(a.cypher,$cypher)
        MERGE (q)-[:ANSWERED_BY]->(a)
        """, {"question": question, "id": key, "plan": canonical(plan), "fingerprint": signature,
               "snapshot": canonical(result), "at": created, "text": result["text"], "cypher": query})
    for url, date in sorted(set(citations(result["evidence"]))):
        ledger.execute("""
            MATCH (a:Answer {id:$id}) MERGE (s:Source {url:$url, date:$date}) MERGE (a)-[:USED]->(s)
            """, {"id": key, "url": url, "date": date})
    return {"id": key, "plan": plan, "cypher": query, **result}


def recheck(graph, ledger):
    rows = ledger.execute("""
        MATCH (q:Question)-[:ANSWERED_BY]->(a:Answer)
        RETURN q.text AS question, a.id AS id, a.plan AS plan, a.fingerprint AS fingerprint,
               a.snapshot AS snapshot, a.text AS text, a.cypher AS cypher ORDER BY a.savedAt DESC, a.id
        """).data
    results = []
    for row in rows:
        plan = json.loads(row["plan"])
        if not agent.valid_plan(plan) or plan["tool"] == "out_of_scope":
            raise ValueError("Saved offline plan is invalid.")
        previous = json.loads(row["snapshot"])
        if row["text"] is not None:
            previous["text"] = row["text"]
        current = compare(graph, plan)
        fresh = fingerprint(current) == row["fingerprint"]
        results.append({"id": row["id"], "question": row["question"], "status": "fresh" if fresh else "stale",
                        "plan": plan, "saved_cypher": row["cypher"], "previous": previous, "current": current})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path, help="Path to a private Relate ledger")
    parser.add_argument("question", nargs="?", help="Question to save; omit to recheck all saved answers")
    args = parser.parse_args()
    if args.question is None and not args.ledger.is_file():
        parser.exit(1, "The answer ledger has not been created.\n")
    source = agent.Q.open_db()
    ledger = relate.Database(str(args.ledger))
    try:
        result = remember(source, ledger, args.question) if args.question is not None else recheck(source, ledger)
        print(json.dumps(result, ensure_ascii=True, indent=2))
    finally:
        ledger.close()
        source.close()
