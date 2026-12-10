-- True-Cost Switcher on Cloudflare D1: two tables (Spec v2, section 10).
-- Curated data is slow and hand-reviewed. Live data is fast and carries source and fetch time.
-- The interface never mixes them. Nothing personal is stored here.
-- D1 is not reachable from the browser: the Worker exposes GET endpoints only, so the public is read-only.

CREATE TABLE IF NOT EXISTS curated_records (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  record_type   TEXT NOT NULL CHECK (record_type IN ('instrument', 'venue_fee', 'tax_rule')),
  key           TEXT NOT NULL,
  data          TEXT NOT NULL CHECK (json_valid(data)),
  source_url    TEXT NOT NULL,
  retrieved_at  TEXT NOT NULL,
  last_reviewed TEXT NOT NULL,
  confidence    TEXT NOT NULL CHECK (confidence IN ('verified', 'secondary', 'unconfirmed')),
  notes         TEXT,
  UNIQUE (record_type, key)
);

CREATE TABLE IF NOT EXISTS live_quotes (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  venue       TEXT NOT NULL CHECK (venue IN ('coinbase', 'kraken', 'binanceus')),
  pair        TEXT NOT NULL,
  best_bid    REAL NOT NULL,
  best_ask    REAL NOT NULL,
  bids        TEXT NOT NULL CHECK (json_valid(bids)),  -- [[price, size], ...] best first, up to 50 levels
  asks        TEXT NOT NULL CHECK (json_valid(asks)),
  source_url  TEXT NOT NULL,
  fetched_at  TEXT NOT NULL,
  UNIQUE (venue, pair)
);
