"""Four-stage agent: Retriever -> Verifier -> Critic -> Writer.

  Retriever  picks a graph query and its parameters (LLM if a key is set, keyword router otherwise) and runs it on Relate.
  Verifier   recomputes every number in plain Python (graph/verify.py). The LLM never does arithmetic.
  Critic     rule-based honesty gate: abstains on out-of-scope questions, forces gaps (unconfirmed, conflicting, missing) into the answer.
  Writer     writes the first-person answer from verified facts only (LLM if a key is set, template otherwise) and cites path + sources.

LLM (optional, for routing and evidence ranking): Anthropic API, model claude-sonnet-5-5, key from ANTHROPIC_API_KEY. No key => offline mode.
Usage:  python graph/agent.py "How concentrated is custody?"      (add --offline to skip the LLM even if a key is set)
"""
from __future__ import annotations
import json, os, re, sys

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


def valid_plan(plan):
    if not isinstance(plan, dict):
        return False
    tool = plan.get("tool")
    if tool in ("out_of_scope", "custody_concentration", "freshness"):
        return True
    if tool in ("exposure", "yield", "gaps", "market_change"):
        return plan.get("fund") in FUNDS
    if tool == "pair":
        a, b = plan.get("a"), plan.get("b")
        return a in FUNDS and b in FUNDS and a != b
    if tool == "eligibility":
        return plan.get("who") in ELIG.values()
    return False


# ---------------- Stage 1: Retriever ----------------
def route(question: str, use_llm: bool):
    qlow = question.lower()
    if any(w in qlow for w in OUT_OF_SCOPE):
        return {"tool": "out_of_scope"}
    funds = mentioned_funds(question)
    plan = None
    if use_llm:
        plan = _llm_route(question)
    if not valid_plan(plan):
        if any(w in qlow for w in ["custod", "concentrat", "single point", "bny", "bank of new york"]):
            plan = {"tool": "custody_concentration"}
        elif (len(funds) == 1 and re.search(r"\b(aum|apy|yield|assets under management)\b", qlow)
              and re.search(r"\b(change\w*|delta|trend|between|over time)\b", qlow)):
            plan = {"tool": "market_change", "fund": funds[0]}
        elif any(w in qlow for w in ["fresh", "stale", "how old", "up to date", "as of", "when was"]):
            plan = {"tool": "freshness"}
        elif len(funds) >= 2 and any(w in qlow for w in ["compare", " vs", "versus", "differ", "share", "common", "overlap"]):
            plan = {"tool": "pair", "a": funds[0], "b": funds[1]}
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
            system="Pick one tool for a question about six tokenized Treasury funds (buidl, benji, ousg, usdy, usyc, ustb). Reply with JSON only. Tools: exposure{fund}, custody_concentration{}, yield{fund}, market_change{fund} (latest two observations of AUM and APY), pair{a,b}, eligibility{who: us_retail|us_accredited|us_qualified_purchaser|non_us_individual|non_us_institution}, freshness{}, gaps{fund}, cypher{} (a question about the graph's facts that none of the other tools covers), out_of_scope{} (price predictions, buy/sell advice, tax advice, anything the graph cannot hold).",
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
    if t == "yield":
        return Q.q_yield(g, plan["fund"]) | {"gaps": Q.q_gaps(g, plan["fund"])}
    if t == "market_change":
        return Q.q_change(g, plan["fund"])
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
            notes.append(f"No custodian on record for: {', '.join(v['no_custodian_on_record'])} (about {usd(v['unknown_aum'])} of AUM).")
        for c in v["custodians"]:
            if c["unconfirmed"]:
                notes.append(f"{c['custodian']}: custody for {', '.join(c['unconfirmed'])} is unconfirmed in the sources.")
        notes.append("BENJI has no AUM row in the DefiLlama snapshot, so it is not in the denominator.")
    if t == "yield":
        notes.append("Displayed APY comes from DefiLlama; gross yield is not sourced, so I do not split it into fees and net.")
        if any(f["status"] != "confirmed" for f in v.get("fees", [])):
            notes.append("At least one fee for this fund is conflicting or unconfirmed.")
    if t == "market_change":
        abstain = all(entry["delta"] is None for entry in v.values())
        notes.extend(f"{label}: {v[key]['unknown']}" for key, label in (("aum_usd", "AUM"), ("apy_defillama", "APY"))
                     if v[key]["unknown"])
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
            share = c["share_of_total_pct"]
            coverage = f" ({share}% of total)" if share is not None else ""
            L.append(f"- {c['custodian']}: {usd(c['aum'])} confirmed{coverage}.")
            if c["unconfirmed"]:
                L.append(f"  Possible additional AUM: {usd(c['possible_additional_aum'])} "
                         f"({c['possible_additional_share_pct']}% of total)."
                         if share is not None else "  Possible additional AUM: denominator unavailable.")
        L.append(f"AUM without confirmed custody: {usd(v['aum_without_confirmed_custody'])}.")
    elif t == "yield":
        a = v["displayed_apy_pct"]
        L.append(f"Displayed APY: {a[0]['apy']}% as of {a[0]['asOf']} (DefiLlama)." if a else "The graph has no APY for this fund.")
        for f in v["fees"]:
            L.append(f"- {f['kind']}: {f['ratePct']}% ({f['scope'] or 'all'}; {f['status']})")
    elif t == "market_change":
        L.append(f"{plan['fund'].upper()} latest two sourced observation dates per metric.")
        for key, label in (("aum_usd", "AUM"), ("apy_defillama", "APY")):
            entry = v[key]
            if entry["delta"] is not None:
                L.append(f"- {label} change: {entry['delta']:+,g} {entry['unit']}" if key == "apy_defillama"
                         else f"- {label} change: {entry['delta']:+,.2f} USD")
            unit = "%" if key == "apy_defillama" else " USD"
            for row in entry["observations"]:
                L.append(f"  {row['asOf']}: {row['value']:,}{unit} ({row['source']})")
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
    lines = write_offline(plan, v, []).splitlines()
    # Only independent list items may move. Keep headings, sources, notes and
    # multi-line custody disclosures in their original positions.
    slots = [i for i, line in enumerate(lines) if line.startswith("- ")]
    if len(slots) < 2 or plan["tool"] == "custody_concentration":
        return None
    msg = c.messages.create(
        model=MODEL, max_tokens=600,
        system="Order all evidence items by relevance to the question. Return only a JSON array of their zero-based indexes.",
        messages=[{"role": "user", "content": json.dumps({"question": question, "items": [lines[i] for i in slots]})}],
    )
    return render_ranked(lines, slots, json.loads(msg.content[0].text), notes)


def render_ranked(lines, slots, order, notes):
    if not isinstance(order, list) or any(type(i) is not int for i in order):
        return None
    if sorted(order) != list(range(len(slots))):
        return None
    result = lines.copy()
    for slot, index in zip(slots, order):
        result[slot] = lines[slots[index]]
    if notes:
        result.append("What I can't tell you: " + " ".join(notes))
    return "\n".join(result)


def answer(question: str, offline: bool = False, cypher: str | None = None):
    use_llm = bool(os.environ.get("ANTHROPIC_API_KEY")) and not offline
    g = Q.open_db()
    try:
        plan = {"tool": "cypher"} if cypher else route(question, use_llm)
        if plan["tool"] == "cypher":
            try:
                plan["_run"] = C.run(g, cypher) if cypher else C.llm_cypher(g, question, MODEL)
            except Exception as e:
                return {"plan": {"tool": "cypher"}, "answer": f"I can't answer that from the graph: the query was rejected or failed ({e}).", "abstained": True, "llm": False}
        data = retrieve(g, plan)
    finally:
        g.close()
    v = verify(plan, data)
    abstain, notes = critic(plan, v)
    if abstain:
        return {"plan": plan, "answer": "I can't answer that from the graph. " + " ".join(notes), "abstained": True, "llm": False}
    text = None
    if use_llm:
        try:
            text = write_llm(question, plan, v, notes)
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
