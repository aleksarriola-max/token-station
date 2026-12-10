"""The loop's memory. Append-only event log on disk (the audit trail) replayed into Relate (the queryable memory).

  data/memory/events.jsonl   one JSON object per line: proposal | decision. Never edited, only appended.
  Relate graph               (Proposal)-[:FOR]->(Fund)  (Proposal)-[:CITES]->(Publisher)  (Decision)-[:ON]->(Proposal)
                             an accepted proposal is promoted to a real provider edge on the Fund with its quote and source.

`apply_event` is the single writer, used both live (loop.py writes to the open graph) and by graph/seed.py when it
rebuilds the graph from scratch, so the graph can always be regenerated from files in the repo.
"""
from __future__ import annotations
import json, os, re
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOG = os.path.join(ROOT, "data", "memory", "events.jsonl")
TIERS = os.path.join(ROOT, "data", "curated", "publisher-tiers.json")

ROLE = {  # field -> (node label, relationship)
    "custodian": ("Custodian", "CUSTODIED_BY"),
    "administrator": ("Administrator", "ADMINISTERED_BY"),
    "auditor": ("Auditor", "AUDITED_BY"),
    "transfer_agent": ("TransferAgent", "TRANSFER_AGENT_IS"),
}
REASONS = ("wrong_entity", "wrong_role", "outdated", "weak_source", "not_in_source", "other")


def domain(url: str) -> str:
    h = (urlparse(url).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def tier(url: str) -> int:
    d = domain(url)
    t = json.load(open(TIERS))
    for n, key in ((1, "tier1"), (2, "tier2")):
        if any(d == x or d.endswith("." + x) for x in t[key]):
            return n
    return 3


def read(path: str | None = None) -> list[dict]:
    p = path or LOG
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def append(ev: dict, path: str | None = None) -> None:
    p = path or LOG
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(ev, ensure_ascii=False, sort_keys=True) + "\n")


def canon(g, label: str, value: str) -> str:
    """Reuse an existing organisation node when the proposed name is the same company written differently."""
    def core(s):
        s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
        return " ".join(w for w in s.split() if w not in {"the", "llc", "llp", "inc", "corp", "corporation", "ltd", "co", "company", "n", "a"})
    want = core(value)
    for r in g.execute(f"MATCH (n:{label}) RETURN n.name AS n").data:
        if r["n"] and core(r["n"]) == want:
            return r["n"]
    return value.strip()


def apply_event(g, ev: dict) -> None:
    if ev["type"] == "proposal":
        dom = domain(ev["url"])
        g.execute("MERGE (p:Publisher {domain:$d}) SET p.tier=$t", {"d": dom, "t": tier(ev["url"])})
        g.execute("MERGE (p:Proposal {id:$id}) SET p.fund=$f, p.field=$fld, p.value=$v, p.url=$u, p.quote=$q, p.at=$at, p.model=$m, p.verified=$ok, p.reason=$r, p.state=$s",
                  {"id": ev["id"], "f": ev["fund"], "fld": ev["field"], "v": ev["value"], "u": ev["url"], "q": ev["quote"], "at": ev["at"], "m": ev.get("model", ""), "ok": ev["verify"]["ok"], "r": ev["verify"].get("reason", ""), "s": ev["state"]})
        g.execute("MATCH (p:Proposal {id:$id}), (f:Fund {id:$f}) MERGE (p)-[:FOR]->(f)", {"id": ev["id"], "f": ev["fund"]})
        g.execute("MATCH (p:Proposal {id:$id}), (d:Publisher {domain:$d}) MERGE (p)-[:CITES]->(d)", {"id": ev["id"], "d": dom})
    elif ev["type"] == "decision":
        did = f"d-{ev['proposal']}-{ev['at']}"
        g.execute("MERGE (d:Decision {id:$id}) SET d.verdict=$v, d.reason=$r, d.note=$n, d.at=$at, d.reviewer=$rv",
                  {"id": did, "v": ev["verdict"], "r": ev.get("reason", ""), "n": ev.get("note", ""), "at": ev["at"], "rv": ev.get("reviewer", "human")})
        g.execute("MATCH (d:Decision {id:$id}), (p:Proposal {id:$p}) MERGE (d)-[:ON]->(p)", {"id": did, "p": ev["proposal"]})
        g.execute("MATCH (p:Proposal {id:$p}) SET p.state=$s", {"p": ev["proposal"], "s": "accepted" if ev["verdict"] == "accept" else "rejected"})
        if ev["verdict"] == "accept":
            promote(g, ev["proposal"], ev["at"][:10])


def promote(g, pid: str, date: str) -> None:
    """Accepted proposal -> a real, sourced provider edge. The quote travels with it."""
    p = g.execute("MATCH (p:Proposal {id:$id}) RETURN p.fund AS fund, p.field AS field, p.value AS value, p.url AS url, p.quote AS quote", {"id": pid}).data[0]
    label, rel = ROLE[p["field"]]
    name = canon(g, label, p["value"])
    g.execute("MERGE (s:Source {url:$u, date:$d}) SET s.publisher=$p", {"u": p["url"], "d": date, "p": domain(p["url"])})
    g.execute(f"MERGE (x:{label} {{name:$n}})", {"n": name})
    g.execute(f"MATCH (f:Fund {{id:$f}}), (x:{label} {{name:$n}}) MERGE (f)-[e:{rel}]->(x) SET e.status='confirmed', e.asOf=$d, e.source=$u, e.quote=$q, e.via='analyst-loop'",
              {"f": p["fund"], "n": name, "d": date, "u": p["url"], "q": p["quote"]})
    g.execute("MATCH (f:Fund {id:$f}), (s:Source {url:$u, date:$d}) MERGE (f)-[h:HAS_FACT {field:$fld}]->(s) SET h.status='confirmed', h.asOf=$d", {"f": p["fund"], "u": p["url"], "d": date, "fld": p["field"]})
    g.execute("MATCH (p:Proposal {id:$id}), (x {name:$n}) MERGE (p)-[:PROMOTED_TO]->(x)", {"id": pid, "n": name})


def replay(g, path: str | None = None) -> int:
    evs = read(path)
    for ev in evs:
        apply_event(g, ev)
    return len(evs)


# ---- what the loop has learned, computed from the events ------------------------------------

def decisions(evs: list[dict]) -> dict[str, dict]:
    """latest decision per proposal id"""
    return {e["proposal"]: e for e in evs if e["type"] == "decision"}


def publisher_stats(evs: list[dict]) -> dict[str, dict]:
    props = {e["id"]: e for e in evs if e["type"] == "proposal"}
    out: dict[str, dict] = {}
    for pid, d in decisions(evs).items():
        if pid not in props:
            continue
        s = out.setdefault(domain(props[pid]["url"]), {"accepted": 0, "rejected": 0})
        s["accepted" if d["verdict"] == "accept" else "rejected"] += 1
    return out


def trust(url: str, stats: dict[str, dict]) -> float:
    """0..1. Starts from the tier policy, then moves with human decisions (a Laplace-smoothed accept rate)."""
    prior = {1: 0.85, 2: 0.65, 3: 0.35}[tier(url)]
    s = stats.get(domain(url), {"accepted": 0, "rejected": 0})
    n = s["accepted"] + s["rejected"]
    return round((prior * 2 + s["accepted"]) / (2 + n), 3)


def is_held(url: str, stats: dict[str, dict]) -> str | None:
    """Learned rule: a publisher that humans rejected twice and never accepted stops reaching the review queue."""
    s = stats.get(domain(url))
    if s and s["rejected"] >= 2 and s["accepted"] == 0:
        return f"publisher {domain(url)} was rejected {s['rejected']} times and never accepted"
    return None


def lessons(g, field: str, limit: int = 5) -> dict:
    """What the agent should remember before it researches this kind of fact. Read from Relate with Cypher, not from the log."""
    rej = g.execute(
        "MATCH (d:Decision {verdict:'reject'})-[:ON]->(p:Proposal {field:$f}) RETURN p.fund AS fund, p.value AS value, p.url AS url, d.reason AS reason, d.note AS note, d.at AS at ORDER BY d.at DESC LIMIT $n",
        {"f": field, "n": limit}).data
    acc = g.execute(
        "MATCH (d:Decision {verdict:'accept'})-[:ON]->(p:Proposal) RETURN p.fund AS fund, p.field AS field, p.value AS value, p.url AS url, p.quote AS quote ORDER BY d.at DESC LIMIT 3").data
    pubs = g.execute("MATCH (d:Decision)-[:ON]->(:Proposal)-[:CITES]->(u:Publisher) RETURN u.domain AS domain, d.verdict AS verdict, count(*) AS n").data
    return {"rejected": rej, "accepted": acc, "publishers": pubs}
