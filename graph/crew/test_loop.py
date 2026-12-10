"""Offline proof of the loop mechanics: fake LLM, fixture pages, temp copy of the graph. python graph/crew/test_loop.py"""
import json, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import relate
from crew import auditor, loop, memory as M, researcher, verifier

ROOT = os.path.dirname(os.path.dirname(HERE))
tmp = tempfile.mkdtemp()
db_path = os.path.join(tmp, "t.rl"); log = os.path.join(tmp, "events.jsonl")
shutil.copy(os.path.join(ROOT, "data", "tokenstation.rl"), db_path)
g = relate.Database(db_path)

PAGES = {
    "https://blog.example.com/usdy": "Intro text. Ondo USDY is held in custody by Acme Trust Company, according to the offering note. More text.",
    "https://blog.example.com/ousg": "OUSG: Ondo Short-Term US Government Bond Fund shares are kept with Beta Custody Bank as custodian of the fund. End.",
    "https://good.example.org/usyc": "Hashnote International Short Duration Yield Fund (USYC) names The Bank of New York Mellon as custodian of its assets.",
    "https://elsewhere.example.com/other": "Unrelated Fund XYZ uses Gamma Bank as custodian of its assets. Nothing about our funds.",
}
fetch = lambda u: PAGES[u]


def scripted(answers):
    seen = []
    def ask(system, user):
        seen.append(user)
        return answers.pop(0)
    ask.seen = seen
    return ask


def js(*props): return "Here you go:\n```json\n" + json.dumps({"proposals": list(props)}) + "\n```"

# ---- round 1: three gaps. One hallucinated quote, one wrong-fund quote, one good-but-weak-source quote
ask = scripted([
    js({"value": "Acme Trust Company", "url": "https://blog.example.com/usdy", "quote": "Ondo USDY is held in custody by Acme Trust Company, according to the offering note."}),   # usdy custodian: fine
    js({"value": "Made Up Bank", "url": "https://blog.example.com/ousg", "quote": "OUSG assets are custodied at Made Up Bank, the largest custodian in the world."}),            # hallucinated
    js({"value": "Gamma Bank", "url": "https://elsewhere.example.com/other", "quote": "Unrelated Fund XYZ uses Gamma Bank as custodian of its assets."}),                        # wrong fund
])
gaps = [x for x in auditor.gaps(g, []) if x["field"] == "custodian"]
assert {x["fund"] for x in gaps} >= {"usdy", "ousg", "benji"}, gaps
# run_round takes the first open gap of a fund; mark the other three roles as already tried 3 times so custodian is next
for fund in ("usdy", "ousg", "benji"):
    for fld in ("administrator", "auditor", "transfer_agent"):
        for k in range(auditor.MAX_ATTEMPTS):
            M.append({"type": "proposal", "id": f"filler-{fund}-{fld}-{k}", "at": "x", "run": "filler", "fund": fund, "field": fld, "value": str(k), "url": "https://x.test", "quote": "-", "verify": {"ok": False, "reason": "filler"}, "state": "failed"}, log)
r1 = []
for fund in ("usdy", "ousg", "benji"):
    r1 += loop.run_round(g, limit=1, fund=fund, ask=ask, fetcher=fetch, log=log)
st = {e["fund"]: e["state"] for e in r1}
assert st == {"usdy": "pending", "ousg": "failed", "benji": "failed"}, st
assert "does not appear" in next(e for e in r1 if e["fund"] == "ousg")["verify"]["reason"]
assert "fund is not named" in next(e for e in r1 if e["fund"] == "benji")["verify"]["reason"]
print("round 1: hallucinated and wrong-fund proposals died at the Verifier, never reached a human")

# ---- the human rejects the weak-source proposal; Relate remembers it, with the reason
usdy = next(e for e in r1 if e["fund"] == "usdy")
loop.decide(g, usdy["id"], "reject", "weak_source", "a blog, not the issuer", log=log)
l = M.lessons(g, "custodian")
assert l["rejected"][0]["reason"] == "weak_source" and l["rejected"][0]["fund"] == "usdy"
assert g.execute("MATCH (d:Decision)-[:ON]->(p:Proposal {id:$i}) RETURN d.reason AS r", {"i": usdy["id"]}).data[0]["r"] == "weak_source"
assert not g.execute("MATCH (f:Fund {id:'usdy'})-[:CUSTODIED_BY]->() RETURN f").data, "a rejected proposal must not become a fact"
print("rejection stored in Relate; no fact was created")

# ---- the memory is in the next prompt
ask2 = scripted([js()])
researcher.research(gaps[0], l, ask=ask2)
assert "weak_source" in ask2.seen[0] and "blog.example.com" in ask2.seen[0], ask2.seen[0]
print("next prompt contains the reviewer's rejection reason and the bad publisher")

# ---- a second rejection from the same publisher teaches the code rule: that publisher stops reaching humans
M.append({"type": "proposal", "id": "p-extra", "at": "x", "run": "r-0", "fund": "ousg", "field": "custodian", "value": "Beta Custody Bank", "url": "https://blog.example.com/ousg", "quote": "q" * 30, "verify": {"ok": True}, "state": "pending", "trust": 0.3}, log)
M.apply_event(g, M.read(log)[-1])
loop.decide(g, "p-extra", "reject", "weak_source", log=log)
stats = M.publisher_stats(M.read(log))
assert stats["blog.example.com"] == {"accepted": 0, "rejected": 2}
assert M.trust("https://blog.example.com/x", stats) < M.trust("https://blog.example.com/x", {})
ask3 = scripted([js({"value": "Beta Custody Bank", "url": "https://blog.example.com/ousg", "quote": "OUSG: Ondo Short-Term US Government Bond Fund shares are kept with Beta Custody Bank as custodian of the fund."})])
# open the ousg custodian gap again (p-extra was a rejected attempt; attempts < 3 for custodian)
r2 = loop.run_round(g, limit=1, fund="ousg", ask=ask3, fetcher=fetch, log=log)
assert r2 and r2[0]["state"] == "held" and "rejected 2 times" in r2[0]["verify"]["reason"], r2
print("learned rule: blog.example.com is now held; a page-verified proposal from it no longer costs a human's time")

# ---- an accepted proposal from a good source becomes a real, sourced edge; and survives a rebuild from the log
good = {"value": "The Bank of New York Mellon", "url": "https://good.example.org/usyc", "quote": "Hashnote International Short Duration Yield Fund (USYC) names The Bank of New York Mellon as custodian of its assets."}
gap = next(x for x in auditor.gaps(g, M.read(log)) if x["fund"] == "usyc" and x["field"] == "custodian")
ev = {"type": "proposal", "id": loop.pid(gap, good), "at": "2026-12-10T12:00:00Z", "run": "r-t", **{"fund": "usyc", "field": "custodian"}, **good, "verify": verifier.verify(gap, good, fetcher=fetch), "state": "pending"}
assert ev["verify"]["ok"], ev["verify"]
M.append(ev, log); M.apply_event(g, ev)
loop.decide(g, ev["id"], "accept", log=log)
row = g.execute("MATCH (f:Fund {id:'usyc'})-[e:CUSTODIED_BY]->(x) WHERE e.via='analyst-loop' RETURN x.name AS n, e.status AS s, e.source AS u, e.quote AS q").data
assert row and row[0]["n"] == "The Bank of New York Mellon" and row[0]["s"] == "confirmed" and row[0]["u"] == good["url"], row
assert not any(x["fund"] == "usyc" and x["field"] == "custodian" for x in auditor.gaps(g, M.read(log))), "gap should close"
print("accepted -> confirmed edge with the source and the quote; the gap closed; name matched the existing BNY Mellon node (no duplicate)")
assert g.execute("MATCH (n:Custodian {name:'The Bank of New York Mellon'}) RETURN count(n) AS c").data[0]["c"] == 1

fresh = os.path.join(tmp, "f.rl"); shutil.copy(os.path.join(ROOT, "data", "tokenstation.rl"), fresh)
g2 = relate.Database(fresh); n = M.replay(g2, log)
assert g2.execute("MATCH (f:Fund {id:'usyc'})-[e:CUSTODIED_BY {via:'analyst-loop'}]->() RETURN count(e) AS c").data[0]["c"] == 1
print(f"replayed {n} log events into a fresh graph: same state")
print("ok")
