"""Free-form retrieval: the LLM writes Cypher for Relate from the live schema; a guard keeps it read-only and bounded.

The guard is plain code, not a prompt: one statement, read clauses only, a LIMIT, no procedures. Rows come back to the
Verifier/Critic like any other query. Works with a hand-written query too: python graph/agent.py --cypher "MATCH ... RETURN ..."
"""
from __future__ import annotations
import json, os, re

FORBIDDEN = re.compile(r"\b(CREATE|MERGE|SET|DELETE|DETACH|REMOVE|DROP|CALL|LOAD|FOREACH|INDEX|CONSTRAINT)\b", re.I)
MAX_ROWS = 50


class CypherRejected(ValueError):
    pass


def guard(cypher: str) -> str:
    c = cypher.strip().rstrip(";").strip()
    if not c or ";" in c:
        raise CypherRejected("exactly one statement is allowed")
    if not re.match(r"^(MATCH|OPTIONAL\s+MATCH|WITH|RETURN|UNWIND)\b", c, re.I):
        raise CypherRejected("query must start with a read clause")
    if FORBIDDEN.search(re.sub(r"'[^']*'|\"[^\"]*\"", "''", c)):
        raise CypherRejected("write or procedure clauses are not allowed")
    m = re.search(r"\bLIMIT\s+(\d+)\s*$", c, re.I)
    if m:
        if int(m.group(1)) > MAX_ROWS:
            c = c[: m.start()] + f"LIMIT {MAX_ROWS}"
    else:
        c += f" LIMIT {MAX_ROWS}"
    return c


def schema(g) -> dict:
    labels = [r["l"] for r in g.execute("MATCH (n) RETURN DISTINCT labels(n)[0] AS l").data]
    rels = [r["t"] for r in g.execute("MATCH ()-[r]->() RETURN DISTINCT type(r) AS t").data]
    props = {}
    for l in labels:
        row = g.execute(f"MATCH (n:{l}) RETURN n LIMIT 1").data
        if row:
            n = row[0]["n"]
            props[l] = sorted(getattr(n, "properties", {}).keys()) if hasattr(n, "properties") else []
    return {"labels": labels, "relationships": rels, "properties": props}


def run(g, cypher: str):
    safe = guard(cypher)
    res = g.execute(safe)
    return safe, res.data


def llm_cypher(g, question: str, model: str):
    import anthropic
    sch = schema(g)
    c = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    system = (
        "Write ONE read-only Cypher query for the Relate graph database. Reply with the query only, no prose, no code fences.\n"
        f"Schema: {json.dumps(sch)}\n"
        "Facts: Fund nodes have id (buidl, benji, ousg, usdy, usyc, ustb), aum_usd, aum_asOf. (Fund)-[:HOLDS {marketValueUsd, asOf, source}]->(Asset)-[:ISSUED_BY]->(Obligor). "
        "Provider edges (CUSTODIED_BY, AUDITED_BY, ADMINISTERED_BY) carry status, asOf, source. Always RETURN source and asOf columns where the edge has them."
    )
    err = None
    for _ in range(2):  # one repair attempt
        msg = c.messages.create(model=model, max_tokens=300, system=system, messages=[{"role": "user", "content": question + (f"\nPrevious query failed: {err}" if err else "")}])
        q = msg.content[0].text.strip().strip("`")
        try:
            return run(g, q)
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
    raise RuntimeError(err)
