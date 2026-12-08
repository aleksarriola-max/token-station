-- Token Station schema for Cloudflare D1 (SQLite). Read-only public API; only the cron Worker writes.
-- Rule: no number without a source and a date, enforced by NOT NULL constraints.
-- JSON values are stored as TEXT. Dates are ISO strings.

CREATE TABLE twins (
  id     TEXT PRIMARY KEY,
  name   TEXT NOT NULL,
  ticker TEXT NOT NULL
);

CREATE TABLE products (
  id             TEXT PRIMARY KEY,
  name           TEXT NOT NULL,
  issuer         TEXT NOT NULL,
  symbols        TEXT NOT NULL DEFAULT '[]',
  twin_id        TEXT REFERENCES twins(id),
  in_scope_since TEXT NOT NULL
);

-- Curated facts. A changed fact is a new row; the old one is superseded, never edited.
CREATE TABLE facts (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id       TEXT NOT NULL REFERENCES products(id),
  field            TEXT NOT NULL,
  value            TEXT NOT NULL,
  unit             TEXT,
  scope            TEXT,
  yield_convention TEXT CHECK (yield_convention IN ('apy_7d','sec_30d','money_market_7d','tbill_bey')),
  is_net           INTEGER CHECK (is_net IN (0,1)),
  status           TEXT NOT NULL DEFAULT 'unconfirmed' CHECK (status IN ('confirmed','unconfirmed','conflicting')),
  source_url       TEXT NOT NULL,
  evidence_quote   TEXT,
  retrieved_at     TEXT NOT NULL,
  reviewed_at      TEXT,
  superseded_at    TEXT
);
CREATE INDEX facts_current ON facts (product_id, field) WHERE superseded_at IS NULL;

-- Fast numbers, one row per product, metric, source and fetch. History kept for charts.
CREATE TABLE metrics (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id TEXT NOT NULL REFERENCES products(id),
  metric     TEXT NOT NULL CHECK (metric IN ('aum_usd','holders','apy_7d','apy_30d','transfer_volume_usd','tvl_usd','sec_yield_30d')),
  value      REAL NOT NULL,
  source     TEXT NOT NULL,
  source_url TEXT NOT NULL,
  fetched_at TEXT NOT NULL,
  is_stale   INTEGER NOT NULL DEFAULT 0 CHECK (is_stale IN (0,1)),
  UNIQUE (product_id, metric, source, fetched_at)
);
CREATE INDEX metrics_latest ON metrics (product_id, metric, fetched_at DESC);

CREATE TABLE verdicts (
  product_id   TEXT NOT NULL REFERENCES products(id),
  persona      TEXT NOT NULL,
  rule_version TEXT NOT NULL,
  outcome      TEXT NOT NULL CHECK (outcome IN ('YES','NO','NO_CLEAR_EDGE','CANNOT_BUY')),
  headline     TEXT NOT NULL,
  reasons      TEXT NOT NULL,
  flags        TEXT NOT NULL,
  inputs       TEXT NOT NULL,
  computed_at  TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (product_id, persona, rule_version)
);

CREATE TABLE changes (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id TEXT NOT NULL REFERENCES products(id),
  field      TEXT NOT NULL,
  old_value  TEXT,
  new_value  TEXT,
  source_url TEXT,
  changed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Log a change and supersede the previous row whenever a fact for the same product, field and scope arrives.
CREATE TRIGGER facts_change AFTER INSERT ON facts
BEGIN
  INSERT INTO changes (product_id, field, old_value, new_value, source_url)
  SELECT NEW.product_id, NEW.field, f.value, NEW.value, NEW.source_url
  FROM facts f
  WHERE f.product_id = NEW.product_id AND f.field = NEW.field
    AND COALESCE(f.scope,'') = COALESCE(NEW.scope,'')
    AND f.superseded_at IS NULL AND f.id <> NEW.id
    AND f.value IS NOT NEW.value;
  UPDATE facts SET superseded_at = NEW.retrieved_at
  WHERE product_id = NEW.product_id AND field = NEW.field
    AND COALESCE(scope,'') = COALESCE(NEW.scope,'')
    AND superseded_at IS NULL AND id <> NEW.id;
END;
