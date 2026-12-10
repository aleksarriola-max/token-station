# When does the cheaper cash leg change?

On a hypothetical **$50,000** cash leg, the modeled comparison changes from ACH
to FedWire at **292/393 of an elapsed calendar day** of ACH delay, about **17 hours
and 50 minutes**. The FedWire scenario stays at zero elapsed days throughout.
The published Kraken fees are $0 for ACH and $4 for FedWire through Dart Bank.
[Kraken USD withdrawal schedule, updated December 8, 2026](https://support.kraken.com/articles/360000423043)

| Assumed ACH delay | ACH modeled cost | FedWire modeled cost | Lower modeled cost |
|---|---:|---:|---|
| Same day, modeled as zero elapsed days | $0.00 | $4.00 | ACH |
| Exactly 292/393 calendar days | $4.00 | $4.00 | Tie |
| One elapsed calendar day | $5.38 | $4.00 | FedWire |
| Unknown | Unknown | $4.00 | Unknown |

The calculation starts with USD already available in a Kraken account and
compares two ways to withdraw to the same US bank account. It uses the
December 9 Token Station snapshot’s **3.93% historical USTB APY** solely to
value time out of the market. The model uses simple calendar-day accrual
and the exact calculation is `fee + 50,000 × 0.0393 × days / 365`.
At the boundary the time cost equals the $4 fee difference. Kraken quotes
business-day estimates. The scenario assumes adjacent weekdays and an
illustrative same-day wire; actual settlement time remains unknown.
[Committed fund snapshot](../data/snapshots/2026-12-09-metrics.json)

The full switch price and availability stay **unknown**. This comparison
does not establish account eligibility, withdrawal caps for the amount,
receiving-bank charges, conversion and network costs, holds, fund access,
downstream costs or taxes. A missing fee, APY or modeled duration also blocks
the cash-leg ranking. The calculation uses the 3.93% figure only as a historical benchmark.

## Reproduce offline

```sh
python graph/crew/route_crossover.py --reports reports/switch-crossover
```

Use a new reports directory. The command independently reads the source
snapshot and replays the vendored Switcher SQL. The receipt checks dates
and values against the attached withdrawal evidence and the Relate store.
The calculation changes only the assumed ACH duration. It writes a
comparison and a Router Claim linked to both dated sources, the USTB
metric, and the venue on a copy of the store. The command reopens that copy
and checks the payload and the original snapshot and store hashes.

The fixture records the two relevant Kraken table rows with their publication
and verification dates. The calculation runs offline and makes no transfers.
[Checked withdrawal evidence](../switcher/evidence/kraken-usd-withdrawals.json)
