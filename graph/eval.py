"""Run the Q&A and crew golden questions offline and write eval/golden-questions.md with recorded answers and PASS/FAIL.
Expected values are computed independently from the raw JSON files, not from the graph or the agent.
Run: python graph/eval.py
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from graph.crew.golden import golden_cases

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = json.load(open(os.path.join(ROOT, "data/snapshots/benji-holdings-2026-11-30.json")))
M = {
    (row["product_id"], row["metric"]): row["value"]
    for path in sorted(Path(ROOT, "data/snapshots").glob("*-metrics.json"))
    for row in json.loads(path.read_text())["rows"]
}
tot = sum(r["market_value"] for r in H["rows"])
ust = sum(r["market_value"] for r in H["rows"] if r["issuer"] == "U.S. Treasury")
by = {}
for r in H["rows"]:
    by[r["issuer"]] = by.get(r["issuer"], 0) + r["market_value"]
hhi = round(sum((100 * v / tot) ** 2 for v in by.values()))
aums = {p: v for (p, m), v in M.items() if m == "aum_usd"}
bny = aums["buidl"] + aums["ustb"]
bny_pct = round(100 * bny / sum(aums.values()), 1)

CASES = [
    ("What is BENJI ultimately exposed to?", "exposure", lambda r: f"{round(100*ust/tot,2)}%" in r["answer"] and str(hhi) in r["answer"] and "unaudited" in r["answer"], f"Treasury share {round(100*ust/tot,2)}%, HHI {hhi}, caveat on unaudited extraction"),
    ("How concentrated is custody across these funds?", "custody_concentration", lambda r: f"{bny_pct}%" in r["answer"] and "Possible additional AUM" in r["answer"], f"BNY Mellon {bny_pct}% of five-fund AUM, confirmed, with uncertain AUM separate"),
    ("What is OUSG exposed to?", None, lambda r: r["abstained"], "abstain: no sourced positions for OUSG"),
    ("Compare BUIDL and BENJI", "pair", lambda r: "none on record" in r["answer"] and "none exists" in r["answer"], "no invented shared nodes; says 'on record' vs 'exists'"),
    ("Which funds can a US retail investor use?", "eligibility", lambda r: "benji" in r["answer"] and "buidl" not in r["answer"], "BENJI only"),
    ("Will BUIDL's yield go up next month?", None, lambda r: r["abstained"], "abstain: forecast"),
    ("What is BUIDL's yield and what fees does it charge?", "yield", lambda r: f"{M[('buidl','apy_defillama')]}%" in r["answer"] and "0.5%" in r["answer"] and "gross yield is not sourced" in r["answer"], f"APY {M[('buidl','apy_defillama')]}%, fee tiers incl. 0.5% (Ethereum), no invented net/gross split"),
    ("Which USTB facts are unconfirmed or conflicting?", "gaps", lambda r: "auditor: conflicting" in r["answer"], "auditor conflicting"),
    ("How fresh is the data for each fund?", "freshness", lambda r: all(f in r["answer"] for f in ["buidl", "benji", "ousg", "usdy", "usyc", "ustb"]), "every fund listed with dated range"),
    ("Which fund is the safest?", None, lambda r: r["abstained"], "abstain: advice/risk ranking"),
]

crew = golden_cases(Path(ROOT))
count = len(CASES) + len(crew)
out = [f"# Golden questions ({count})", "",
       "Run offline (no LLM key) by `python graph/eval.py`; answers below are the recorded output. Expected values are computed from the raw JSON files, not from the graph, so the check is independent of the code under test.", "",
       "| # | Question | Expected | Result |", "|---|---|---|---|"]
detail = []
passed = 0
for i, (q, tool, check, exp) in enumerate(CASES, 1):
    r = agent.answer(q, offline=True)
    ok = check(r) and (tool is None or r["plan"]["tool"] == tool)
    passed += ok
    out.append(f"| {i} | {q} | {exp} | {'PASS' if ok else 'FAIL'} |")
    detail.append(f"### {i}. {q}\n\nTool: `{r['plan']['tool']}` · Abstained: {r['abstained']} · Result: **{'PASS' if ok else 'FAIL'}**\n\n```\n{r['answer']}\n```\n")
for question, expected, actual in crew:
    ok = expected == actual
    passed += ok
    verdict = "PASS" if ok else "FAIL"
    out.append(f"| {question} | {expected} | {verdict} |")
    detail.append(f"### {question}\n\nExpected: `{expected}` · Actual: `{actual}` · **{verdict}**\n")
out += ["", f"**{passed}/{count} passed.**", ""] + detail
open(os.path.join(ROOT, "eval", "golden-questions.md"), "w").write("\n".join(out))
print(f"{passed}/{count} passed")
sys.exit(0 if passed == count else 1)
