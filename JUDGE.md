# What did the new evidence change?

A fund's auditor is missing from the risk graph. A source names a provider, but can it also answer who holds the assets? Follow two real investigations and compare the answers Relate returned after each review decision.

1. **Reject the custody proposal.** The evidence concerns the audit role. The watched graph answers stay the same.
2. **Approve the auditor proposal.** Relate records the dated dependency. The next audit resolves the missing-auditor finding.
3. **Recheck the other conclusions.** Custody stays unknown and the saved BNY Mellon custody claim stays fresh. Retrying approval leaves one matching auditor edge.

These are recorded outputs from isolated copies of the committed Relate database. The tables show what the graph knew under each review decision.

## BENJI

**Source location** · Consent of Independent Registered Public Accounting Firm, opening paragraph and signature. [Open the primary source](https://www.sec.gov/Archives/edgar/data/1786958/000165558926000970/ex99jotheropinin-ji.htm)

| Watched graph result | Before review | After rejection | After approval | After approval retry |
|---|---|---|---|---|
| Auditor on record | Unknown | Unknown | PricewaterhouseCoopers LLP | PricewaterhouseCoopers LLP |
| Evidence date | None on record | None on record | 2026-03-31 | 2026-03-31 |
| Matching auditor edges | 0 | 0 | 1 | 1 |
| Funds linked to this auditor | BUIDL | BUIDL | BENJI, BUIDL | BENJI, BUIDL |
| Missing-auditor finding | open | open | resolved | resolved |
| Custodian on record | Unknown | Unknown | Unknown | Unknown |
| Missing-custodian finding | open | open | open | open |
| Saved BNY Mellon custody claim | FRESH | FRESH | FRESH | FRESH |

## OUSG

**Source location** · Schedule D, section 7.B.(1), Ondo I LP, question 23(b). [Open the primary source](https://reports.adviserinfo.sec.gov/reports/ADV/325197/PDF/325197.pdf)

| Watched graph result | Before review | After rejection | After approval | After approval retry |
|---|---|---|---|---|
| Auditor on record | Unknown | Unknown | BPM LLP | BPM LLP |
| Evidence date | None on record | None on record | 2026-05-13 | 2026-05-13 |
| Matching auditor edges | 0 | 0 | 1 | 1 |
| Funds linked to this auditor | None on record | None on record | OUSG | OUSG |
| Missing-auditor finding | open | open | resolved | resolved |
| Custodian on record | Unknown | Unknown | Unknown | Unknown |
| Missing-custodian finding | open | open | open | open |
| Saved BNY Mellon custody claim | FRESH | FRESH | FRESH | FRESH |

## Reproduce either investigation

```sh
git clone --branch relate-cypher --single-branch https://github.com/aleksarriola-max/token-station.git
cd token-station
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r graph/requirements.txt
python graph/crew/research_demo.py --fund ousg --approve --reports reports/ousg --save-graph reports/ousg/audit.rl
```

The command writes a portable Relate database, an HTML review trail, and the comparison data. Swap `ousg` for `benji` to replay the other evidence file.

Inspect the saved graph with `python graph/crew/evidence_view.py reports/ousg/audit.rl --fund ousg --reports reports/reopened`. The HTML view links each proposal to the research task, fund, source, finding, and Run.

[Recording guide](docs/evidence-demo.md) · [Implementation and data scope](README.md) · [CI runs](https://github.com/aleksarriola-max/token-station/actions/workflows/evidence-impact.yml)
