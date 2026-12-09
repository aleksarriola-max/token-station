-- One row per daily refresh, so the site can say when it last worked and when it failed.
CREATE TABLE ingest_runs (
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  ran_at TEXT NOT NULL,
  ok     INTEGER NOT NULL CHECK (ok IN (0,1)),
  rows   INTEGER NOT NULL DEFAULT 0,
  error  TEXT
);
