"""Guarded writes to the crew's shared Relate store."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

SUBJECT_KEYS = {
    "Fund": "id", "Custodian": "name", "Auditor": "name", "Administrator": "name",
    "TransferAgent": "name", "Chain": "name", "Issuer": "name", "Obligor": "name",
    "Eligibility": "who",
}
FINDING_KINDS = {"conflicting", "unconfirmed", "single_source", "stale", "orphan", "systemic"}


@contextmanager
def transaction(g):
    """Group writes, joining a caller's transaction when one is already active."""
    if g.transaction_active():
        yield
        return
    g.begin_transaction()
    try:
        yield
        g.commit_transaction()
    except BaseException:
        if g.transaction_active():
            g.rollback_transaction()
        raise


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def start_run(g, agent: str, inputs: object = None, model: str = "offline") -> str:
    run = str(uuid4())
    g.execute(
        "CREATE (:Run {id:$id, agent:$agent, startedAt:$started, inputHash:$hash, "
        "model:$model, outcome:'running'})",
        {"id": run, "agent": agent, "started": timestamp(), "hash": digest(inputs), "model": model},
    )
    return run


def finish_run(g, run: str, outcome: str = "success") -> None:
    if outcome not in {"success", "failed", "interrupted"}:
        raise ValueError("invalid Run outcome")
    g.execute(
        "MATCH (r:Run {id:$id}) SET r.outcome=$outcome, r.finishedAt=$finished",
        {"id": run, "outcome": outcome, "finished": timestamp()},
    )


def upsert_finding(
    g, run: str, kind: str, subject: tuple[str, str], text: str, severity: str,
    sources: list[tuple[str, str]], *, field: str = "", payload: object = None,
) -> str:
    label, subject_id = subject
    if kind not in FINDING_KINDS or label not in SUBJECT_KEYS:
        raise ValueError("invalid Finding kind or subject label")
    if severity not in {"high", "medium", "low"} or not text.strip():
        raise ValueError("invalid Finding severity or text")
    key = SUBJECT_KEYS[label]
    finding = digest([kind, label, subject_id, field])
    params = {"id": finding, "run": run, "kind": kind, "subject": subject_id,
              "label": label, "field": field, "text": text, "severity": severity,
              "now": timestamp(), "payload": json.dumps(payload, sort_keys=True, allow_nan=False)}
    for url, as_of in sources:
        if not url.startswith(("https://", "http://")) or not as_of:
            raise ValueError("Finding sources require a URL and date")
        if not g.execute("MATCH (s:Source {url:$url, date:$date}) RETURN s LIMIT 1", {"url": url, "date": as_of}).data:
            raise ValueError(f"unknown Finding source: {url}")
    with transaction(g):
        result = g.execute(
            f"MATCH (n:{label} {{{key}:$subject}}), (r:Run {{id:$run, outcome:'running'}}) "
            "MERGE (f:Finding {id:$id}) "
            "ON CREATE SET f.firstSeen=$now, f.status='open' "
            "SET f.kind=$kind, f.subjectId=$subject, f.subjectLabel=$label, f.field=$field, "
            "f.text=$text, f.severity=$severity, f.lastSeen=$now, f.payload=$payload, "
            "f.status=CASE WHEN f.status='resolved' THEN 'open' ELSE f.status END "
            "MERGE (f)-[:ABOUT]->(n) MERGE (f)-[:PRODUCED_BY]->(r) RETURN f.id AS id",
            params,
        ).data
        if not result:
            raise ValueError("Finding requires a known subject and an active Run")
        g.execute(
            "MATCH (:Finding {id:$id})-[u:USED]->(:Source) SET u.current=false",
            {"id": finding},
        )
        for url, as_of in set(sources):
            g.execute(
                "MATCH (f:Finding {id:$id}), (s:Source {url:$url, date:$date}) "
                "MERGE (f)-[u:USED {asOf:$date}]->(s) SET u.current=true, u.lastRun=$run",
                {"id": finding, "url": url, "date": as_of, "run": run},
            )
    return finding


def write_claim(g, run: str, kind: str, subject: str, text: str, payload: dict,
                sources: list[tuple[str, str]]) -> str:
    if kind not in {"scenario", "brief", "route"}:
        raise ValueError("invalid crew Claim kind")
    claim = f"{kind}:{run}:{digest(subject)[:16]}"
    used = [{"url": url, "asOf": as_of} for url, as_of in sources]
    g.execute(
        "MATCH (r:Run {id:$run, outcome:'running'}) "
        "CREATE (c:Claim {id:$id, kind:$kind, subject:$subject, computedAt:$now, "
        "fingerprint:$hash, text:$text, payload:$payload, funds:$funds, used:$used}) "
        "CREATE (c)-[:PRODUCED_BY]->(r)",
        {"id": claim, "run": run, "kind": kind, "subject": subject, "now": timestamp(),
         "hash": digest(payload), "text": text, "payload": json.dumps(payload, sort_keys=True),
         "funds": json.dumps([row["fund"] for row in payload.get("dependents", [])]),
         "used": json.dumps(used)},
    )
    for source in used:
        g.execute(
            "MATCH (c:Claim {id:$id}), (s:Source {url:$url, date:$asOf}) "
            "MERGE (c)-[:USED {asOf:$asOf}]->(s)", {"id": claim, **source},
        )
    return claim
