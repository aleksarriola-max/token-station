"""The Analyst Loop. Gaps in the Relate graph -> agent research -> code verification -> human review -> memory -> better next round.

  python graph/crew/loop.py audit                       list the gaps the graph has (no LLM)
  python graph/crew/loop.py run [--limit 3] [--fund f]  research gaps (needs GROQ_API_KEY or ANTHROPIC_API_KEY), verify, queue for review
  python graph/crew/loop.py review                      interactive: accept / reject / skip each verified proposal
  python graph/crew/loop.py review --accept ID | --reject ID --reason weak_source [--note "..."]
  python graph/crew/loop.py learned [role]              what the next prompt will remember
  python graph/crew/loop.py report                      numbers per round: proposals, hallucinations caught, accept rate, trust per publisher
After review, run  python graph/seed.py && python graph/export.py  to rebuild the graph and refresh the UI data (the log replays into it).
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import queries as Q
from crew import auditor, llm, memory as M, researcher, verifier


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pid(gap, p) -> str:
    return "p-" + hashlib.sha1(f"{gap['fund']}|{gap['field']}|{p.get('value','').lower()}|{p.get('url','')}".encode()).hexdigest()[:10]


def run_round(g, limit=3, fund=None, ask=None, fetcher=None, log=None, model=None):
    """One round. Returns the list of proposal events written. `ask`/`fetcher` are injectable for tests."""
    evs = M.read(log)
    stats = M.publisher_stats(evs)
    rid = "r-" + now()
    out = []
    todo = [x for x in auditor.gaps(g, evs) if not fund or x["fund"] == fund][:limit]
    for gap in todo:
        lessons = M.lessons(g, gap["field"])  # read back out of Relate
        try:
            props, note = researcher.research(gap, lessons, ask=ask)
        except llm.LLMError as e:
            print(f"  {gap['fund']}/{gap['field']}: LLM error: {e}")
            continue
        print(f"{gap['fund']:6} {gap['field']:15} ({gap['kind']}): {len(props)} proposal(s)" + (f"; note: {note}" if not props else ""))
        for p in props:
            p = {"value": str(p.get("value", "")).strip(), "url": str(p.get("url", "")).strip(), "quote": str(p.get("quote", "")).strip()}
            i = pid(gap, p)
            if any(e["type"] == "proposal" and e["id"] == i for e in evs + out):
                continue
            v = verifier.verify(gap, p, fetcher=fetcher or verifier.fetch_text)
            held = M.is_held(p["url"], stats) if v["ok"] else None
            state = "failed" if not v["ok"] else ("held" if held else "pending")
            if held:
                v = {**v, "reason": held}
            ev = {"type": "proposal", "id": i, "at": now(), "run": rid, "fund": gap["fund"], "field": gap["field"], **p,
                  "model": model or (llm.model_name() if llm.available() else "test"), "verify": v, "state": state,
                  "trust": M.trust(p["url"], stats)}
            M.append(ev, log)
            M.apply_event(g, ev)
            out.append(ev)
            print(f"   {state:7} {p['value']} <- {M.domain(p['url'])}" + (f"  [{v['reason']}]" if state != "pending" else ""))
    return out


def decide(g, proposal_id, verdict, reason="", note="", log=None, reviewer="human"):
    evs = M.read(log)
    if not any(e["type"] == "proposal" and e["id"] == proposal_id for e in evs):
        raise SystemExit(f"no proposal {proposal_id}")
    if proposal_id in M.decisions(evs):
        raise SystemExit(f"{proposal_id} already decided")
    if verdict == "reject" and reason not in M.REASONS:
        raise SystemExit(f"reject needs --reason, one of: {', '.join(M.REASONS)}")
    ev = {"type": "decision", "proposal": proposal_id, "verdict": verdict, "reason": reason, "note": note, "at": now(), "reviewer": reviewer}
    M.append(ev, log)
    M.apply_event(g, ev)
    return ev


def queue(log=None):
    evs = M.read(log)
    done = M.decisions(evs)
    stats = M.publisher_stats(evs)
    q = [e for e in evs if e["type"] == "proposal" and e["state"] == "pending" and e["id"] not in done]
    return sorted(q, key=lambda e: -M.trust(e["url"], stats))


def report(log=None) -> dict:
    evs = M.read(log)
    done = M.decisions(evs)
    rounds: dict[str, dict] = {}
    for e in evs:
        if e["type"] != "proposal":
            continue
        r = rounds.setdefault(e["run"], {"proposals": 0, "failed_check": 0, "held": 0, "reviewed": 0, "accepted": 0})
        r["proposals"] += 1
        r["failed_check"] += e["state"] == "failed"
        r["held"] += e["state"] == "held"
        d = done.get(e["id"])
        if d:
            r["reviewed"] += 1
            r["accepted"] += d["verdict"] == "accept"
    return {"rounds": dict(sorted(rounds.items())), "publishers": {d: {**s, "trust": M.trust("https://" + d, M.publisher_stats(evs))} for d, s in M.publisher_stats(evs).items()}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("audit")
    r = sub.add_parser("run"); r.add_argument("--limit", type=int, default=3); r.add_argument("--fund")
    v = sub.add_parser("review"); v.add_argument("--accept"); v.add_argument("--reject"); v.add_argument("--reason", default=""); v.add_argument("--note", default="")
    l = sub.add_parser("learned"); l.add_argument("role", nargs="?", default="custodian")
    sub.add_parser("report")
    a = ap.parse_args()
    g = Q.open_db()
    if a.cmd == "audit":
        gs = auditor.gaps(g)
        for x in gs:
            have = ", ".join(f"{o['name']} ({o['status']})" for o in x["on_record"]) or "nothing"
            print(f"{x['fund']:6} {x['field']:15} {x['kind']:12} on record: {have}")
        print(f"{len(gs)} gaps")
    elif a.cmd == "run":
        if not llm.available():
            raise SystemExit("No LLM key. Set GROQ_API_KEY (free tier works) or ANTHROPIC_API_KEY. `audit`, `review`, `report` work without one.")
        print(f"provider={llm.provider()} model={llm.model_name()}")
        n = run_round(g, a.limit, a.fund)
        print(f"{len(n)} proposals logged; {sum(e['state']=='pending' for e in n)} await review (python graph/crew/loop.py review)")
    elif a.cmd == "review":
        if a.accept:
            print(decide(g, a.accept, "accept"))
        elif a.reject:
            print(decide(g, a.reject, "reject", a.reason, a.note))
        else:
            q = queue()
            if not q:
                print("nothing to review")
            for e in q:
                print(f"\n{e['id']}  {e['fund']} {e['field']} = {e['value']}\n  source: {e['url']} (tier {M.tier(e['url'])}, trust {e['trust']})\n  quote:  \"{e['quote']}\"\n  checks: all passed (quote is on the page, names org, role and fund)")
                k = input("  [a]ccept / [r]eject / [s]kip: ").strip().lower()
                if k == "a":
                    decide(g, e["id"], "accept")
                elif k == "r":
                    why = input(f"  reason ({'/'.join(M.REASONS)}): ").strip()
                    decide(g, e["id"], "reject", why, input("  note (optional): ").strip())
    elif a.cmd == "learned":
        print(researcher.memory_block(M.lessons(g, a.role)))
    elif a.cmd == "report":
        rep = report()
        for k, x in rep["rounds"].items():
            print(f"{k}: {x['proposals']} proposed, {x['failed_check']} failed the page check, {x['held']} held by learned rule, {x['reviewed']} reviewed, {x['accepted']} accepted")
        for d, x in rep["publishers"].items():
            print(f"  publisher {d}: +{x['accepted']} -{x['rejected']} trust {x['trust']}")
        print(f"{len(auditor.gaps(g))} gaps still open")
    try:
        g.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
