-- VFIAX shareholder fees, from the Vanguard 500 Index Fund Admiral Shares summary prospectus dated April 29, 2025
-- (SEC Form 497K): sales charge on purchases none, purchase fee none, redemption fee none, management fee 0.04%.
-- The expense ratio is as of that prospectus, so last_reviewed stays 2025-04-29 and the app shows it as stale
-- until the 2026 prospectus is entered.
UPDATE curated_records
SET data = json_set(data, '$.exit_fee', '0', '$.purchase_fee', '0'),
    source_url = 'https://www.sec.gov/Archives/edgar/data/36405/000168386325004085/f41646d1.htm',
    confidence = 'verified',
    notes = 'SEC Form 497K summary prospectus, April 29, 2025: purchase fee, redemption fee and sales loads all none; management fee 0.04%. Needs the 2026 prospectus. Tax-free conversion to VOO at Vanguard Brokerage.'
WHERE record_type = 'instrument' AND key = 'VFIAX';
