-- Data refresh, 2026-12-09. Every change below has a source URL and the date the source states.

-- VFIAX: expense ratio 0.04% as of 04/28/2026; purchase and redemption fees none (Vanguard fund page).
UPDATE curated_records
SET last_reviewed = '2026-04-28',
    source_url = 'https://workplace.vanguard.com/investments/product-details/fund/0540',
    confidence = 'verified',
    notes = 'Vanguard fund page: expense ratio 0.04% as of 04/28/2026; purchase fee none; redemption fee none (also in the April 29, 2025 SEC 497K prospectus). Tax-free conversion to VOO at Vanguard Brokerage.'
WHERE record_type = 'instrument' AND key = 'VFIAX';

-- VOO: expense ratio 0.03% per the Vanguard fact sheet for the period ended 2026-09-30.
-- The 30-day median spread on Vanguard's page was only dated 2025-08-22 (0.01%), too old to enter, so it stays an input.
UPDATE curated_records
SET last_reviewed = '2026-09-30',
    source_url = 'https://workplace.vanguard.com/iippdf/pdfs/FS0968R.pdf',
    confidence = 'verified',
    notes = 'Vanguard fact sheet, period ended 2026-09-30: expense ratio 0.03% as reported in the most recent prospectus. Spread not entered: the newest dated figure found is from 2025-08-22.'
WHERE record_type = 'instrument' AND key = 'VOO';

-- IBIT: 30-day median bid/ask spread 0.02% as of 2026-11-27; sponsor fee 0.25% (iShares product page, 2026-11-30).
UPDATE curated_records
SET data = json_set(data, '$.median_spread_30d', '0.0002'),
    last_reviewed = '2026-11-27',
    source_url = 'https://www.ishares.com/us/products/333011/',
    confidence = 'verified',
    notes = 'iShares product page: 30 Day Median Bid/Ask Spread 0.02% as of Nov 27, 2026; sponsor fee 0.25%. The introductory waiver ended 2025-01-11.'
WHERE record_type = 'instrument' AND key = 'IBIT';

-- 2026 federal ordinary-income brackets (IRS Rev. Proc. 2025-32): lower bound of each rate, taxable income, USD.
UPDATE curated_records
SET data = json_set(data, '$.ordinary_brackets',
  json('[{"rate":"10","single_over":"0","mfj_over":"0"},{"rate":"12","single_over":"12400","mfj_over":"24800"},{"rate":"22","single_over":"50400","mfj_over":"100800"},{"rate":"24","single_over":"105700","mfj_over":"211400"},{"rate":"32","single_over":"201775","mfj_over":"403550"},{"rate":"35","single_over":"256225","mfj_over":"512450"},{"rate":"37","single_over":"640600","mfj_over":"768700"}]'))
WHERE record_type = 'tax_rule' AND key = 'us_2026_federal';
