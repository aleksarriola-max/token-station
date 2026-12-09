-- Twin (SGOV) numbers were in seed.json but never loaded; plus two BENJI facts the verdict rules need.
CREATE TABLE twin_metrics (
  twin_id TEXT NOT NULL REFERENCES twins(id),
  metric TEXT NOT NULL,
  value REAL NOT NULL,
  is_net INTEGER CHECK (is_net IN (0,1)),
  source_url TEXT NOT NULL,
  as_of TEXT NOT NULL,
  PRIMARY KEY (twin_id, metric, as_of)
);
INSERT INTO twin_metrics VALUES ('sgov','expense_ratio_pct',0.09,NULL,'https://www.ishares.com/SGOV','2026-11-20');
INSERT INTO twin_metrics VALUES ('sgov','sec_yield_30d_pct',3.89,1,'https://www.ishares.com/SGOV','2026-11-19');
INSERT INTO facts (product_id,field,value,unit,scope,status,source_url,retrieved_at) VALUES ('benji','registered_fund_on_chain','true',NULL,'SEC-registered money market fund, on-chain share register','confirmed','https://www.franklintempleton.com/investments/options/money-market-funds/products/29386','2026-12-08');
INSERT INTO facts (product_id,field,value,unit,scope,status,source_url,retrieved_at) VALUES ('benji','yield_7d','{"value":3.79,"convention":"money_market_7d","isNet":true,"asOf":"2026-11-16"}','pct','7-day current yield, net','unconfirmed','https://www.franklintempleton.com/investments/options/money-market-funds/products/29386','2026-12-08');
