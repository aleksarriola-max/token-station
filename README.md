# Token Station (working name)

Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.

For six tokenized Treasury products, Token Station shows what is inside, what it costs, whether you can get your money out, and whether the traditional ETF twin is better. Rule: no number without a source and a date, no verdict without a rule.

## Status

Phase 0 (research) is done. Phase 1 in progress: schema and seed data written, verdict engine v2 implemented with tests. No pages, repo hosting or database project yet.

## Layout

- `src/engine/` verdict engine v2. A pure function: `computeVerdict(product, user)`. Rules run R1 eligibility, R2 minimum, R3 cost without benefit, R4 YES institution, R5 YES retail, R6 default. Flags run separately.
- `d1/migrations/0001_init.sql` Cloudflare D1 (SQLite) tables: products, twins, facts, metrics, verdicts, changes. Only the cron Worker writes.
- `data/seed.json` Phase 0 facts with source URLs and a confirmed/unconfirmed/conflicting status.

## Run

    npm install
    npm test

## Rules in one paragraph

Eligibility gate first (CANNOT BUY, not NO). Then a minimum barrier when the user gives a budget. Then NO if comparable net yield is below the twin's and no benefit is verified. Benefits: B1 24/7 redemption, B2 collateral acceptance, B3 registered fund with on-chain access (retail personas only). YES for an institution needing 24/7 collateral, YES for a retail persona buying a registered on-chain fund, otherwise NO CLEAR EDGE. LOW HOLDERS flags at 100 or fewer holders.

## Data

RWA.xyz data is not redisplayed (its terms bar it). Sources are issuer pages and filings, chain explorers, and DefiLlama.
