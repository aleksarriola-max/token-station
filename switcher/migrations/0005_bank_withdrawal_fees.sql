-- USD withdrawal to a US bank, per venue, from each venue's own fee or help pages (retrieved 2026-12-09).
-- ACH is free at all three. Fedwire: Coinbase 25 USD, Kraken 4 USD, Binance.US 25 USD (a flat fee, plus any fee the user's own bank charges).
-- Coinbase's pages found cover Coinbase Exchange and the older Pro fee table; Advanced Trade is assumed to match, so that row is secondary.
UPDATE curated_records
SET data = json_set(data, '$.ach_withdrawal', '0', '$.wire_withdrawal', '25',
      '$.bank_withdrawal_source_url', 'https://help.coinbase.com/en/exchange/funding/withdrawing-with-fedwire',
      '$.bank_withdrawal_note', 'Coinbase Exchange help pages: ACH withdrawal free, Fedwire 25 USD. Advanced Trade assumed to match.')
WHERE record_type = 'venue_fee' AND key = 'coinbase_advanced_intro';

UPDATE curated_records
SET data = json_set(data, '$.ach_withdrawal', '0', '$.wire_withdrawal', '4',
      '$.bank_withdrawal_source_url', 'https://support.kraken.com/articles/360000423043',
      '$.bank_withdrawal_note', 'Kraken cash withdrawal options: ACH free; FedWire 4 USD.')
WHERE record_type = 'venue_fee' AND key = 'kraken_pro_tier1';

UPDATE curated_records
SET data = json_set(data, '$.ach_withdrawal', '0', '$.wire_withdrawal', '25',
      '$.bank_withdrawal_source_url', 'https://www.binance.us/fees',
      '$.bank_withdrawal_note', 'Binance.US fee page: ACH free; wire a flat 25 USD plus any fee your own bank charges.')
WHERE record_type = 'venue_fee' AND key = 'binanceus_base';
