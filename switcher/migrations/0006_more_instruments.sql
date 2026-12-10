-- Three more ETFs, each with a source and the date its figures are stated. Retrieved 2026-12-09.
-- No figure without a source. A missing spread stays missing (the user enters it), it is never guessed.
INSERT INTO curated_records (record_type, key, data, source_url, retrieved_at, last_reviewed, confidence, notes) values
('instrument', 'SPY', '{"exposure_group":"S&P 500","instrument_type":"etf","issuer":"State Street SPDR","ratio_gross":"0.000945","ratio_net":"0.000945","trades_on_exchange":true,"eligibility":"retail","minimum_investment":"one share","settlement_days":1,"tax_free_conversion_available":false,"median_spread_30d":"0.0001"}',
  'https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-sp-500-etf-trust-spy', '2026-12-09T18:00:00Z', '2026-11-10', 'verified',
  'SSGA page: gross expense ratio 0.0945% (fund information as of Nov 27, 2026); 30-day median bid/ask spread 0.01% on the page version dated Nov 10, 2026. SPY is a unit investment trust, not a fund: it cannot reinvest dividends between payments.'),
('instrument', 'VTI', '{"exposure_group":"US total market","instrument_type":"etf","issuer":"Vanguard","share_class":"ETF","ratio_gross":"0.0003","ratio_net":"0.0003","trades_on_exchange":true,"eligibility":"retail","minimum_investment":"one share","settlement_days":1,"tax_free_conversion_available":false}',
  'https://workplace.vanguard.com/iippdf/pdfs/FS970R.pdf', '2026-12-09T18:00:00Z', '2026-06-30', 'verified',
  'Vanguard fact sheet as of June 30, 2026: expense ratio 0.03%. Spread not entered: no dated 2026 figure found.'),
('instrument', 'FBTC', '{"exposure_group":"BTC spot","instrument_type":"etf","issuer":"Fidelity","ratio_gross":"0.0025","ratio_net":"0.0025","trades_on_exchange":true,"eligibility":"retail","minimum_investment":"one share","settlement_days":1,"tax_free_conversion_available":false,"median_spread_30d":"0.0004"}',
  'https://cryptoslate.com/bitcoin-etfs/fbtc-review/', '2026-12-09T18:00:00Z', '2026-09-24', 'secondary',
  'Sponsor fee 0.25% (gross and net). 30-day median bid/ask spread 0.04% as of Sep 24, 2026, reported from Fidelity Institutional by CryptoSlate (secondary source). The sponsor may waive fees at its discretion.')
ON CONFLICT (record_type, key) DO UPDATE SET
  data = excluded.data, source_url = excluded.source_url, retrieved_at = excluded.retrieved_at,
  last_reviewed = excluded.last_reviewed, confidence = excluded.confidence, notes = excluded.notes;
