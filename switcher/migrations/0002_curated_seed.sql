-- Curated rows from the approved Phase 0 tables (Table A and Table B), reviewed 2026-12-09. (D1 / SQLite syntax.)
-- Rates are decimal fractions. A real zero is 0, not missing. confidence says how the figure was verified.
-- Do not add a figure here that has no source_url.

INSERT INTO curated_records (record_type, key, data, source_url, retrieved_at, last_reviewed, confidence, notes) values
('instrument', 'BTC', '{"exposure_group":"BTC spot","instrument_type":"crypto","ratio_gross":"0","ratio_net":"0","trades_on_exchange":true,"eligibility":"retail","settlement_days":0}',
  'https://www.irs.gov/taxtopics/tc409', '2026-12-09T18:00:00Z', '2026-12-09', 'verified', 'Raw BTC has no fund fee. Zero is real.'),
('instrument', 'ETH', '{"exposure_group":"ETH spot","instrument_type":"crypto","ratio_gross":"0","ratio_net":"0","trades_on_exchange":true,"eligibility":"retail","settlement_days":0}',
  'https://www.irs.gov/taxtopics/tc409', '2026-12-09T18:00:00Z', '2026-12-09', 'verified', 'Raw ETH has no fund fee. Zero is real. Staking yield not included.'),
('instrument', 'IBIT', '{"exposure_group":"BTC spot","instrument_type":"etf","issuer":"BlackRock iShares","ratio_gross":"0.0025","ratio_net":"0.0025","waiver_expires_on":"2025-01-11","trades_on_exchange":true,"eligibility":"retail","minimum_investment":"one share","settlement_days":1,"tax_free_conversion_available":false}',
  'https://www.blackrock.com/us/individual/products/333011/fund', '2026-12-09T18:00:00Z', '2026-12-09', 'secondary', 'Temporary 0.12% waiver for the first 12 months from Jan 11, 2024 has expired. 30-day median spread not retrieved.'),
('instrument', 'ETHA', '{"exposure_group":"ETH spot","instrument_type":"etf","issuer":"BlackRock iShares","ratio_gross":"0.0025","ratio_net":"0.0025","waiver_expires_on":"2025-07-23","trades_on_exchange":true,"eligibility":"retail","minimum_investment":"one share","settlement_days":1,"tax_free_conversion_available":false,"median_spread_30d":"0.0002"}',
  'https://www.ishares.com/ETHA', '2026-12-09T18:00:00Z', '2026-12-09', 'secondary', 'Temporary 0.12% waiver for the first 12 months from Jul 23, 2024 has expired. Spread from a secondary source dated Nov 27, 2026.'),
('instrument', 'SGOV', '{"exposure_group":"US 3-month T-bill","instrument_type":"etf","issuer":"BlackRock iShares","ratio_gross":"0.0009","ratio_net":"0.0009","trades_on_exchange":true,"eligibility":"retail","minimum_investment":"one share","settlement_days":1,"tax_free_conversion_available":false,"median_spread_30d":"0.0001","avg_daily_volume_shares":"22500000"}',
  'https://www.ishares.com/SGOV', '2026-12-09T18:00:00Z', '2026-12-09', 'secondary', 'Spread as of Nov 20, 2026; volume as of Oct 23, 2026.'),
('instrument', 'BUIDL', '{"exposure_group":"US Treasury","instrument_type":"tokenized_fund","issuer":"BlackRock / Securitize","ratio_gross":"0.005","ratio_net":"0.005","trades_on_exchange":false,"eligibility":"qualified_purchasers","minimum_investment":"5000000","minimum_redemption":"250000","settlement_days":1,"exit_fee":"0","purchase_fee":"0","tax_free_conversion_available":false}',
  'https://app.rwa.xyz/assets/BUIDL', '2026-12-09T18:00:00Z', '2026-12-09', 'unconfirmed', 'Aggregator only; issuer documents not opened. Qualified purchasers only: the ELIGIBILITY flag fires for retail users. Fee listed between 0.20% and 0.50% by the aggregator.'),
('instrument', 'VFIAX', '{"exposure_group":"S&P 500","instrument_type":"mutual_fund","issuer":"Vanguard","share_class":"Admiral","ratio_gross":"0.0004","ratio_net":"0.0004","trades_on_exchange":false,"eligibility":"retail","minimum_investment":"3000","settlement_days":1,"tax_free_conversion_available":true}',
  'https://investor.vanguard.com/mutual-funds/profile/distributions/vfiax', '2026-12-09T18:00:00Z', '2025-04-29', 'secondary', 'Expense ratio as of 2025-04-29 on the page retrieved; needs a 2026 refresh. Tax-free conversion to VOO at Vanguard Brokerage.'),
('instrument', 'VOO', '{"exposure_group":"S&P 500","instrument_type":"etf","issuer":"Vanguard","share_class":"ETF","ratio_gross":"0.0003","ratio_net":"0.0003","trades_on_exchange":true,"eligibility":"retail","minimum_investment":"one share","settlement_days":1,"tax_free_conversion_available":false}',
  'https://investor.vanguard.com/investment-products/etfs/profile/VOO', '2026-12-09T18:00:00Z', '2025-04-29', 'secondary', 'Expense ratio as of 2025-04-29 on the page retrieved; needs a 2026 refresh. Spread not retrieved.'),
('venue_fee', 'coinbase_advanced_intro', '{"maker":"0.005","taker":"0.009","tier":"Intro, under $10K 30-day volume"}',
  'https://www.coinbase.com/advanced-vip', '2026-12-09T18:00:00Z', '2026-12-09', 'unconfirmed', 'From a page snippet; column order inferred; earlier 2026 sources gave different tiers. Confirm signed in.'),
('venue_fee', 'kraken_pro_tier1', '{"maker":"0.004","taker":"0.008","simple_buy":"0.01","tier":"Tier 1"}',
  'https://www.kraken.com/en-us/pro/fees', '2026-12-09T18:00:00Z', '2026-12-09', 'verified', 'Fee page copy retrieved Dec 8, 2026. Simple-buy fee 1% plus spread.'),
('venue_fee', 'binanceus_base', '{"maker":"0","taker":"0.0002","tier":"All pairs (0.01% on BNB/USD)"}',
  'https://www.binance.us/en/fee', '2026-12-09T18:00:00Z', '2026-12-09', 'secondary', 'Read as a search result, not opened.'),
('tax_rule', 'us_2026_federal', '{"holding_period_long_term":"more than one year","ltcg_0_max_single":"49450","ltcg_15_max_single":"545500","ltcg_0_max_mfj":"98900","ltcg_15_max_mfj":"613700","niit_threshold_single":"200000","niit_threshold_mfj":"250000","niit_rate":"0.038","capital_loss_limit":"3000","crypto_wash_sale_applies":false}',
  'https://www.irs.gov/pub/irs-drop/rp-25-32.pdf', '2026-12-09T18:00:00Z', '2026-12-09', 'verified', 'Rev. Proc. 2025-32. NIIT 3.8% rate is from the statute, not stated on the IRS page opened. Short-term bracket table not yet extracted. Crypto wash-sale extension bills are proposals, not law.')
ON CONFLICT (record_type, key) DO UPDATE SET
  data = excluded.data, source_url = excluded.source_url, retrieved_at = excluded.retrieved_at,
  last_reviewed = excluded.last_reviewed, confidence = excluded.confidence, notes = excluded.notes;
