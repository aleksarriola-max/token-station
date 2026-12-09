-- Allow the holders_ethereum metric (single-chain holder count; deliberately separate from 'holders').
CREATE TABLE metrics_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id TEXT NOT NULL REFERENCES products(id),
  metric TEXT NOT NULL CHECK (metric IN ('aum_usd','holders','holders_ethereum','apy_7d','apy_30d','apy_defillama','transfer_volume_usd','tvl_usd','sec_yield_30d')),
  value REAL NOT NULL,
  source TEXT NOT NULL,
  source_url TEXT NOT NULL,
  fetched_at TEXT NOT NULL,
  is_stale INTEGER NOT NULL DEFAULT 0 CHECK (is_stale IN (0,1)),
  UNIQUE (product_id, metric, source, fetched_at)
);
INSERT INTO metrics_new (id, product_id, metric, value, source, source_url, fetched_at, is_stale) SELECT id, product_id, metric, value, source, source_url, fetched_at, is_stale FROM metrics;
DROP TABLE metrics;
ALTER TABLE metrics_new RENAME TO metrics;
CREATE INDEX metrics_latest ON metrics (product_id, metric, fetched_at DESC);
