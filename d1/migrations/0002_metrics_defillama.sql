-- metrics table is empty at this point; recreate to allow DefiLlama's APY (convention unspecified, so it is NOT mapped to apy_7d/apy_30d).
DROP TABLE metrics;
CREATE TABLE metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id TEXT NOT NULL REFERENCES products(id),
  metric TEXT NOT NULL CHECK (metric IN ('aum_usd','holders','apy_7d','apy_30d','apy_defillama','transfer_volume_usd','tvl_usd','sec_yield_30d')),
  value REAL NOT NULL,
  source TEXT NOT NULL,
  source_url TEXT NOT NULL,
  fetched_at TEXT NOT NULL,
  is_stale INTEGER NOT NULL DEFAULT 0 CHECK (is_stale IN (0,1)),
  UNIQUE (product_id, metric, source, fetched_at)
);
CREATE INDEX metrics_latest ON metrics (product_id, metric, fetched_at DESC);
