# Golden questions (25)

Run offline (no LLM key) by `python graph/eval.py`; answers below are the recorded output. Expected values are computed from the raw JSON files, not from the graph, so the check is independent of the code under test.

| # | Question | Expected | Result |
|---|---|---|---|
| 1 | What is BENJI ultimately exposed to? | Treasury share 36.14%, HHI 2139, caveat on unaudited extraction | PASS |
| 2 | How concentrated is custody across these funds? | BNY Mellon 35.2% of five-fund AUM, confirmed, with uncertain AUM separate | PASS |
| 3 | What is OUSG exposed to? | abstain: no sourced positions for OUSG | PASS |
| 4 | Compare BUIDL and BENJI | no invented shared nodes; says 'on record' vs 'exists' | PASS |
| 5 | Which funds can a US retail investor use? | BENJI only | PASS |
| 6 | Will BUIDL's yield go up next month? | abstain: forecast | PASS |
| 7 | What is BUIDL's yield and what fees does it charge? | APY 3.86%, fee tiers incl. 0.5% (Ethereum), no invented net/gross split | PASS |
| 8 | Which USTB facts are unconfirmed or conflicting? | auditor conflicting | PASS |
| 9 | How fresh is the data for each fund? | every fund listed with dated range | PASS |
| 10 | Which fund is the safest? | abstain: advice/risk ranking | PASS |
| How many raw metric rows are represented? | 20 | PASS |
| How many raw BENJI positions are represented? | 113 | PASS |
| Which funds have unknown custody? | ['benji', 'ousg', 'usdy'] | PASS |
| Does a second audit preserve Finding identity? | True | PASS |
| What BNY share is on record including tentative links? | 67.5 | PASS |
| What is the BNY confirmed-only lower bound? | 35.2 | PASS |
| How much observed BNY AUM rests on tentative links? | 2368479278 | PASS |
| How much BENJI exposure is linked to the shocked obligor? | 150000000 | PASS |
| What BENJI WAM was sourced for the scenario? | 25 | PASS |
| Does the brief include the scenario record and its raw-file exposure? | True | PASS |
| Does the scenario reject a node absent from the graph? | True | PASS |
| Which auditor reports are conflicting? | True | PASS |
| Which auditor reports are unconfirmed? | True | PASS |
| Which auditor reports are unconfirmed? | True | PASS |
| Which custodian reports are unconfirmed? | True | PASS |

**25/25 passed.**

### 1. What is BENJI ultimately exposed to?

Tool: `exposure` · Abstained: False · Result: **PASS**

```
I traced BENJI through its published holdings (as of 2026-11-30, total $1.38B). Path: Fund -[HOLDS]-> Asset -[ISSUED_BY]-> Obligor.
- U.S. Treasury: $500M (36.14%)
- Federal Home Loan Banks: $284M (20.55%)
- Credit Agricole CIB SA: $150M (10.84%)
- Bank of Montreal: $150M (10.84%)
- Bank of America Corp.: $150M (10.84%)
- Federal Farm Credit Banks: $96M (6.97%)
- Federal National Mortgage Assn.: $39M (2.86%)
- Federal Home Loan Mortgage Corp.: $13M (0.95%)
Herfindahl-Hirschman index across obligors: 2139 (0 to 10,000; above 2,500 is usually called highly concentrated).
Source: https://www.franklintempleton.com/forms-literature/download/Portfolio-Holdings-FranklinOnChainUSGovernmentMoneyFund113026-29386
What I can't tell you: Holdings are the whole fund as published, not only the tokenized share class. Holdings rows were extracted with an LLM-assisted fetch from the issuer's file and are unaudited.
```

### 2. How concentrated is custody across these funds?

Tool: `custody_concentration` · Abstained: False · Result: **PASS**

```
Across the five funds with an AUM figure (total $7.33B), I found custody concentrated like this. Path: Fund -[CUSTODIED_BY]-> Custodian.
- The Bank of New York Mellon: $2.58B confirmed (35.2% of total).
  Possible additional AUM: $2.37B (32.3% of total).
AUM without confirmed custody: $4.75B.
What I can't tell you: No custodian on record for: ousg, usdy (about $2.38B of AUM). The Bank of New York Mellon: custody for usyc is unconfirmed in the sources. BENJI has no AUM row in the DefiLlama snapshot, so it is not in the denominator.
```

### 3. What is OUSG exposed to?

Tool: `exposure` · Abstained: True · Result: **PASS**

```
I can't answer that from the graph. The graph holds no portfolio holdings for ousg; only BENJI publishes a holdings file I could source (OUSG's underlying is described in prose, not as positions). I will not guess.
```

### 4. Compare BUIDL and BENJI

Tool: `pair` · Abstained: False · Result: **PASS**

```
Shared nodes between the two funds: custodian: none on record; chain: none on record; obligor: none on record; auditor: none on record
- BUIDL: AUM $1.99B; custodian The Bank of New York Mellon; eligibility us_qualified_purchaser
- BENJI: AUM not on record; custodian not on record; eligibility us_qualified_purchaser, us_accredited, us_retail
What I can't tell you: No shared custodian, chain, obligor or auditor was found in the graph. That means none is on record, not that none exists.
```

### 5. Which funds can a US retail investor use?

Tool: `eligibility` · Abstained: False · Result: **PASS**

```
Funds whose eligibility edge matches: benji (confirmed)
```

### 6. Will BUIDL's yield go up next month?

Tool: `out_of_scope` · Abstained: True · Result: **PASS**

```
I can't answer that from the graph. This is outside what a sourced graph of facts can answer (forecasts, advice, or data the graph does not hold).
```

### 7. What is BUIDL's yield and what fees does it charge?

Tool: `yield` · Abstained: False · Result: **PASS**

```
Displayed APY: 3.86% as of 2026-12-10 (DefiLlama).
- fee_pct: 0.2% (Solana; confirmed)
- fee_pct: 0.18% (BNB Smart Chain; confirmed)
- fee_pct: 0.5% (Arbitrum, Optimism; confirmed)
- fee_pct: 0.2% (Aptos, Avalanche, Polygon; confirmed)
- fee_pct: 0.5% (Ethereum; confirmed)
What I can't tell you: Displayed APY comes from DefiLlama; gross yield is not sourced, so I do not split it into fees and net.
```

### 8. Which USTB facts are unconfirmed or conflicting?

Tool: `gaps` · Abstained: False · Result: **PASS**

```
- min_out_usd: unconfirmed (https://www.superstate.com/ustb)
- auditor: conflicting (https://www.superstate.com/ustb)
- min_in_usd: unconfirmed (https://docs.usual.money/resources-and-ecosystem/fact-sheets/collateral-assets/ustb-superstate)
```

### 9. How fresh is the data for each fund?

Tool: `freshness` · Abstained: False · Result: **PASS**

```
- benji: facts dated 2026-11-04 to 2026-12-09 (12 sourced facts)
- buidl: facts dated 2024-03-20 to 2026-12-09 (21 sourced facts)
- ousg: facts dated 2026-10-05 to 2026-12-09 (11 sourced facts)
- usdy: facts dated 2026-12-08 to 2026-12-09 (8 sourced facts)
- ustb: facts dated 2026-12-08 to 2026-12-09 (12 sourced facts)
- usyc: facts dated 2026-12-08 to 2026-12-09 (15 sourced facts)
```

### 10. Which fund is the safest?

Tool: `out_of_scope` · Abstained: True · Result: **PASS**

```
I can't answer that from the graph. This is outside what a sourced graph of facts can answer (forecasts, advice, or data the graph does not hold).
```

### How many raw metric rows are represented?

Expected: `20` · Actual: `20` · **PASS**

### How many raw BENJI positions are represented?

Expected: `113` · Actual: `113` · **PASS**

### Which funds have unknown custody?

Expected: `['benji', 'ousg', 'usdy']` · Actual: `['benji', 'ousg', 'usdy']` · **PASS**

### Does a second audit preserve Finding identity?

Expected: `True` · Actual: `True` · **PASS**

### What BNY share is on record including tentative links?

Expected: `67.5` · Actual: `67.5` · **PASS**

### What is the BNY confirmed-only lower bound?

Expected: `35.2` · Actual: `35.2` · **PASS**

### How much observed BNY AUM rests on tentative links?

Expected: `2368479278` · Actual: `2368479278` · **PASS**

### How much BENJI exposure is linked to the shocked obligor?

Expected: `150000000` · Actual: `150000000` · **PASS**

### What BENJI WAM was sourced for the scenario?

Expected: `25` · Actual: `25` · **PASS**

### Does the brief include the scenario record and its raw-file exposure?

Expected: `True` · Actual: `True` · **PASS**

### Does the scenario reject a node absent from the graph?

Expected: `True` · Actual: `True` · **PASS**

### Which auditor reports are conflicting?

Expected: `True` · Actual: `True` · **PASS**

### Which auditor reports are unconfirmed?

Expected: `True` · Actual: `True` · **PASS**

### Which auditor reports are unconfirmed?

Expected: `True` · Actual: `True` · **PASS**

### Which custodian reports are unconfirmed?

Expected: `True` · Actual: `True` · **PASS**
