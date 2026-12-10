"""Four-stage agent: Retriever -> Verifier -> Critic -> Writer.

  Retriever  picks a graph query and its parameters (LLM if a key is set, keyword router otherwise) and runs it on Relate.
  Verifier   recomputes every number in plain Python (graph/verify.py). The LLM never does arithmetic.
  Critic     rule-based honesty gate: abstains on out-of-scope questions, forces gaps (unconfirmed, conflicting, missing) into the answer.
  Writer     writes the first-person answer from verified facts only (LLM if a key is set, template otherwise) and cites path + sources.

LLM (optional, for routing and prose): Anthropic API, model claude-sonnet-5-5, key from ANTHROPIC_API_KEY. No key => offline mode.
Usage:  python graph/agent.py "How concentrated is custody?"      (add --offline to skip the LLM even if a key is set)
"""
from __future__ import annotations
import json, os, re, sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import queries as Q
import verify as V
import cypher_tool as C

MODEL = "claude-sonnet-5-5"
FUNDS = ["buidl", "benji", "ousg", "usdy", "usyc", "ustb"]
ALIASES = {"buidl": "buidl", "blackrock": "buidl", "benji": "benji", "franklin": "benji", "ousg": "ousg", "usdy": "usdy", "usyc": "usyc", "hashnote": "usyc", "circle": "usyc", "ustb": "ustb", "superstate": "ustb"}
ELIG = {"retail": "us_retail", "accredited": "us_accredited", "qualified purchaser": "us_qualified_purchaser", "non-us individual": "non_us_individual", "non-us institution": "non_us_institution"}
OUT_OF_SCOPE = ["will the price", "predict", "should i buy", "best investment", "tax advice", "is it safe", "recommend", "go up", "go down", "next month", "next year", "forecast", "safest", "lowest risk", "riskiest", "which should i"]


def mentioned_funds(text: str):
    t = text.lower()
    found = []
    for k, v in ALIASES.items():
        if re.search(rf"\b{k}\b", t) and v not in found:
            found.append(v)
    return found


# ---------------- Stage 1: Retriever ----------------
def route(question: str, use_llm: bool):
    qlow = question.lower()
    funds = mentioned_funds(question)
    plan = None
    if use_llm:
        plan = _llm_route(question)
    if plan is None:
        if any(w in qlow for w in OUT_OF_SCOPE):
            plan = {"tool": "out_of_scope"}
        elif len(funds) >= 2 and any(w in qlow for w in ["compare", " vs", "versus", "differ", "share", "common", "overlap"]):
            plan = {"tool": "pair", "a": funds[0], "b": funds[1]}
        elif len(funds) == 1 and any(w in qlow for w in ("change", "delta", "since", "yesterday")) and any(
            w in qlow for w in ("aum", "assets under management", "apy", "yield")
        ):
            plan = {"tool": "change", "fund": funds[0]}
            if "yesterday" in qlow:
                plan["comparison"] = "yesterday"
            if any(w in qlow for w in ("aum", "assets under management")):
                plan["metric"] = "aum_usd"
            elif any(w in qlow for w in ("apy", "yield")):
                plan["metric"] = "apy_defillama"
        elif any(w in qlow for w in ("concentrat", "single point", "across", "share of")) and any(
            w in qlow for w in ("custod", "concentrat", "single point", "bny", "bank of new york")
        ):
            plan = {"tool": "custody_concentration"}
        elif len(funds) == 1 and any(w in qlow for w in ("custodian", "custody", "auditor", "audit")):
            plan = {"tool": "provider", "fund": funds[0],
                    "role": "auditor" if "audit" in qlow else "custodian"}
        elif any(w in qlow for w in ("custod", "bny", "bank of new york")):
            plan = {"tool": "custody_concentration"}
        elif any(w in qlow for w in ["fresh", "stale", "how old", "up to date", "as of", "when was"]):
            plan = {"tool": "freshness"}
        elif any(k in qlow for k in ELIG) and any(w in qlow for w in ["can ", "which", "eligible", "who"]):
            plan = {"tool": "eligibility", "who": next(v for k, v in ELIG.items() if k in qlow)}
        elif funds and any(w in qlow for w in ["hold", "exposure", "underlying", "backed", "depend", "counterpart", "repo", "ultimately"]):
            plan = {"tool": "exposure", "fund": funds[0]}
        elif funds and any(w in qlow for w in ["yield", "apy", "fee", "cost", "net"]):
            plan = {"tool": "yield", "fund": funds[0]}
        elif funds and any(w in qlow for w in ["unconfirmed", "conflict", "gap", "missing", "don't know", "do not know", "uncertain"]):
            plan = {"tool": "gaps", "fund": funds[0]}
        elif funds:
            plan = {"tool": "exposure", "fund": funds[0]}
        else:
            plan = {"tool": "out_of_scope"}
    return plan


def _llm_route(question: str):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    try:
        import anthropic
        c = anthropic.Anthropic(api_key=key)
        msg = c.messages.create(
            model=MODEL, max_tokens=200,
            system="Pick one tool for a question about six tokenized Treasury funds (buidl, benji, ousg, usdy, usyc, ustb). Reply with JSON only. Tools: exposure{fund}, provider{fund,role:auditor|custodian}, change{fund}, custody_concentration{}, yield{fund}, pair{a,b}, eligibility{who: us_retail|us_accredited|us_qualified_purchaser|non_us_individual|non_us_institution}, freshness{}, gaps{fund}, cypher{} (a question about the graph's facts that none of the other tools covers), out_of_scope{} (price predictions, buy/sell advice, tax advice, anything the graph cannot hold).",
            messages=[{"role": "user", "content": question}],
        )
        return json.loads(re.search(r"\{.*\}", msg.content[0].text, re.S).group(0))
    except Exception as e:  # fall back to the keyword router
        print(f"[retriever] LLM routing failed ({type(e).__name__}); using keyword router", file=sys.stderr)
        return None


def retrieve(g, plan):
    t = plan["tool"]
    if t == "exposure":
        return {"rows": Q.q_exposure(g, plan["fund"]), "gaps": Q.q_gaps(g, plan["fund"])}
    if t == "custody_concentration":
        return {"rows": Q.q_custody_concentration(g), "all_aum": Q.q_all_aum(g)}
    if t == "provider":
        rows = Q.q_provider_facts(g, plan["role"], fund=plan["fund"])
        name, reason = V.current_provider(rows)
        return {"rows": rows, "name": name, "unknown": reason}
    if t == "change":
        result = Q.q_change(g, plan["fund"])
        metrics = {plan["metric"]: result[plan["metric"]]} if "metric" in plan else result
        if plan.get("comparison") == "yesterday":
            today = datetime.now(timezone.utc).date()
            expected = {today.isoformat(), (today - timedelta(days=1)).isoformat()}
            for row in metrics.values():
                if {r["asOf"] for r in row["observations"]} != expected:
                    row.update(delta=None, unknown="The graph lacks sourced observations for today and yesterday (UTC).")
        return metrics
    if t == "yield":
        return Q.q_yield(g, plan["fund"]) | {"gaps": Q.q_gaps(g, plan["fund"])}
    if t == "pair":
        return Q.q_pair(g, plan["a"], plan["b"])
    if t == "eligibility":
        return {"rows": Q.q_eligibility(g, plan["who"])}
    if t == "freshness":
        return {"rows": Q.q_freshness(g)}
    if t == "gaps":
        return {"rows": Q.q_gaps(g, plan["fund"])}
    if t == "cypher":
        q, rows = plan["_run"]
        return {"cypher": q, "rows": rows}
    return {}


# ---------------- Stage 2: Verifier ----------------
def verify(plan, data):
    t = plan["tool"]
    if t == "exposure":
        total, rows = V.shares(data["rows"])
        return {"total_usd": total, "rows": rows, "hhi": V.hhi(data["rows"]), "gaps": data["gaps"], "asOf": data["rows"][0]["asOf"] if data["rows"] else None, "source": data["rows"][0]["source"] if data["rows"] else None}
    if t == "custody_concentration":
        return V.custody_concentration(data["rows"], data["all_aum"])
    if t == "yield":
        return V.net_apy(data["apy"], data["fees"]) | {"twin": data["twin"], "gaps": data["gaps"]}
    return data


# ---------------- Stage 3: Critic ----------------
def critic(plan, v):
    notes, abstain = [], False
    t = plan["tool"]
    if t == "out_of_scope":
        return True, ["This is outside what a sourced graph of facts can answer (forecasts, advice, or data the graph does not hold)."]
    if t == "cypher":
        if not v["rows"]:
            return True, ["The query returned no rows, so the graph holds nothing on this."]
        notes.append("This answer comes from a model-written read-only Cypher query; the query is shown so you can check it.")
        if not any(k in v["rows"][0] for k in ("source", "asOf")):
            notes.append("The rows carry no source or date columns, so I cannot cite a source for them.")
    if t == "exposure":
        if not v["rows"]:
            notes.append(f"The graph holds no portfolio holdings for {plan['fund']}; only BENJI publishes a holdings file I could source (OUSG's underlying is described in prose, not as positions). I will not guess.")
            abstain = True
        else:
            notes.append("Holdings are the whole fund as published, not only the tokenized share class.")
            notes.append("Holdings rows were extracted with an LLM-assisted fetch from the issuer's file and are unaudited.")
    if t == "custody_concentration":
        if v["no_custodian_on_record"]:
            notes.append(f"No custodian on record for: {', '.join(v['no_custodian_on_record'])} (about {usd(v['unknown_aum'])} of AUM), so the concentration is a lower bound.")
        for c in v["custodians"]:
            if c["unconfirmed"]:
                notes.append(f"{c['custodian']}: custody for {', '.join(c['unconfirmed'])} is unconfirmed in the sources.")
        notes.append("BENJI has no AUM row in the DefiLlama snapshot, so it is not in the denominator.")
    if t == "yield":
        notes.append("Displayed APY comes from DefiLlama; gross yield is not sourced, so I do not split it into fees and net.")
        if any(f["status"] != "confirmed" for f in v.get("fees", [])):
            notes.append("At least one fee for this fund is conflicting or unconfirmed.")
    if t == "provider" and v["unknown"]:
        detail = {"missing_role": "No dated relationship is on record.",
                  "historical_role": "The recorded evidence applies to a past period.",
                  "unconfirmed_role": "The latest evidence is unconfirmed.",
                  "conflicting_role": "The latest evidence is conflicting."}
        notes.append(f"{plan['fund'].upper()} current {plan['role']}: unknown. {detail[v['unknown']]}")
    if t == "change" and all(row["delta"] is None for row in v.values()):
        abstain = True
        notes.extend(f"{name}: unknown. {row['unknown']}" for name, row in v.items())
        for row in v.values():
            notes.extend(f"Available source: {r['asOf']} · {r['source']}." for r in row["observations"])
    if t == "pair":
        if not any(v["shared"].values()):
            notes.append("No shared custodian, chain, obligor or auditor was found in the graph. That means none is on record, not that none exists.")
    return abstain, notes


# ---------------- Stage 4: Writer ----------------
def usd(x):
    return f"${x/1e9:.2f}B" if x >= 1e9 else f"${x/1e6:.0f}M"


def write_offline(plan, v, notes):
    t = plan["tool"]
    L = []
    if t == "exposure" and v["rows"]:
        L.append(f"I traced {plan['fund'].upper()} through its published holdings (as of {v['asOf']}, total {usd(v['total_usd'])}). Path: Fund -[HOLDS]-> Asset -[ISSUED_BY]-> Obligor.")
        for r in v["rows"]:
            L.append(f"- {r['obligor']}: {usd(r['usd'])} ({r['share_pct']}%)")
        L.append(f"Herfindahl-Hirschman index across obligors: {v['hhi']} (0 to 10,000; above 2,500 is usually called highly concentrated).")
        L.append(f"Source: {v['source']}")
    elif t == "custody_concentration":
        L.append(f"Across the five funds with an AUM figure (total {usd(v['total_aum'])}), I found custody concentrated like this. Path: Fund -[CUSTODIED_BY]-> Custodian.")
        for c in v["custodians"]:
            L.append(f"- {c['custodian']}: {usd(c['aum'])} ({c['share_of_total_pct']}% of total) across {', '.join(c['funds'])}")
    elif t == "yield":
        a = v["displayed_apy_pct"]
        L.append(f"Displayed APY: {a[0]['apy']}% as of {a[0]['asOf']} (DefiLlama)." if a else "The graph has no APY for this fund.")
        for f in v["fees"]:
            L.append(f"- {f['kind']}: {f['ratePct']}% ({f['scope'] or 'all'}; {f['status']})")
    elif t == "provider":
        if v["name"]:
            L.append(f"{plan['fund'].upper()} confirmed {plan['role']}: {v['name']}.")
        for row in v["rows"]:
            scope = f" · {row['scope']}" if row["scope"] else ""
            status = "confirmed for the stated period" if row["periodOnly"] and row["status"] == "confirmed" else row["status"]
            L.append(f"- {row['name']} · {status} · {row['date']}{scope} · {row['url']}")
    elif t == "change":
        for name, row in v.items():
            if row["delta"] is None:
                L.append(f"- {name}: unknown. {row['unknown']}")
            else:
                L.append(f"- {name} change between the two sourced dates: {row['delta']} {row['unit']}.")
            for item in row["observations"]:
                L.append(f"  {item['asOf']} · {item['value']} · {item['source']}")
    elif t == "pair":
        s = v["shared"]
        L.append("Shared nodes between the two funds: " + "; ".join(f"{k}: {', '.join(x['name'] for x in vals) or 'none on record'}" for k, vals in s.items()))
        for f, d in v["each"].items():
            L.append(f"- {f.upper()}: AUM {usd(d['aum'][0]['aum']) if d['aum'] and d['aum'][0]['aum'] else 'not on record'}; custodian {', '.join(x['name'] for x in d['custodian']) or 'not on record'}; eligibility {', '.join(x['who'] for x in d['eligibility'])}")
    elif t == "eligibility":
        L.append("Funds whose eligibility edge matches: " + (", ".join(f"{r['fund']} ({r['status']})" for r in v["rows"]) or "none on record"))
    elif t == "freshness":
        for r in v["rows"]:
            L.append(f"- {r['fund']}: facts dated {r['oldest']} to {r['newest']} ({r['facts']} sourced facts)")
    elif t == "cypher":
        L.append("Cypher run on Relate: " + v["cypher"])
        for r in v["rows"]:
            L.append("- " + ", ".join(f"{k}: {val}" for k, val in r.items()))
    elif t == "gaps":
        for r in v["rows"]:
            L.append(f"- {r['field']}: {r['status']} ({r['source']})")
    if notes:
        L.append("What I can't tell you: " + " ".join(notes))
    return "\n".join(L)


def write_llm(question, plan, v, notes):
    key = os.environ.get("ANTHROPIC_API_KEY")
    import anthropic
    c = anthropic.Anthropic(api_key=key)
    msg = c.messages.create(
        model=MODEL, max_tokens=600,
        system="You write in the first person ('I traced...'). Use ONLY the verified JSON given. Do not compute or invent numbers; copy them exactly. Name the graph path used and the source URLs. State every caveat in 'critic_notes'. Under 180 words.",
        messages=[{"role": "user", "content": json.dumps({"question": question, "plan": plan, "verified": v, "critic_notes": notes}, default=str)}],
    )
    return msg.content[0].text


def numbers_ok(answer: str, v) -> list[str]:
    """Final guard: every figure with a % or $ in an LLM answer must appear (rounded) in the verified payload."""
    blob = json.dumps(v, default=str)
    bad = []
    for m in re.findall(r"\d[\d,]*\.?\d*", answer):
        raw = m.replace(",", "")
        if len(raw) < 3 and "." not in raw:
            continue
        if raw not in blob and raw.rstrip("0").rstrip(".") not in blob:
            # allow $B/$M rounding of verified raw values
            vals = [float(x) for x in re.findall(r"\d+\.?\d*", blob) if len(x) >= 6]
            f = float(raw)
            if not any(abs(f - x / 1e9) < 0.006 or abs(f - x / 1e6) < 0.6 for x in vals):
                bad.append(m)
    return bad


def answer(question: str, offline: bool = False, cypher: str | None = None):
    use_llm = bool(os.environ.get("ANTHROPIC_API_KEY")) and not offline
    g = Q.open_db()
    plan = {"tool": "cypher"} if cypher else route(question, use_llm)
    if plan["tool"] == "cypher":
        try:
            plan["_run"] = C.run(g, cypher) if cypher else C.llm_cypher(g, question, MODEL)
        except Exception as e:
            return {"plan": {"tool": "cypher"}, "answer": f"I can't answer that from the graph: the query was rejected or failed ({e}).", "abstained": True, "llm": False}
    data = retrieve(g, plan)
    v = verify(plan, data)
    abstain, notes = critic(plan, v)
    if abstain:
        return {"plan": plan, "answer": "I can't answer that from the graph. " + " ".join(notes), "abstained": True, "llm": False}
    if plan["tool"] == "provider" and v["unknown"]:
        return {"plan": plan, "answer": write_offline(plan, v, notes), "abstained": True, "llm": False}
    text = None
    if use_llm:
        try:
            text = write_llm(question, plan, v, notes)
            bad = numbers_ok(text, v)
            if bad:
                print(f"[critic] LLM answer contained unverified numbers {bad}; using the offline writer", file=sys.stderr)
                text = None
        except Exception as e:
            print(f"[writer] LLM failed ({type(e).__name__}); using the offline writer", file=sys.stderr)
    llm = text is not None
    if text is None:
        text = write_offline(plan, v, notes)
    return {"plan": plan, "answer": text, "abstained": False, "llm": llm}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    cy = sys.argv[sys.argv.index("--cypher") + 1] if "--cypher" in sys.argv else None
    if cy:
        args = [a for a in args if a != cy]
    r = answer(" ".join(args), offline="--offline" in sys.argv, cypher=cy)
    print(json.dumps({k: v for k, v in r["plan"].items() if not k.startswith("_")}))
    print(r["answer"])
