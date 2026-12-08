import type { ProductInput, YieldFact } from './types'

// Phase 0 snapshot, retrieved Dec 7-8, 2026. Test fixtures only: the app reads the database.
// null = not verified. See the Phase 0 research doc for sources and open conflicts.

export const SGOV_SEC_30D: YieldFact = {
  value: 3.89,
  convention: 'sec_30d',
  isNet: true,
  asOf: '2026-11-19',
}

const base = {
  twinYield: SGOV_SEC_30D,
  dataStale: false,
  sourcesDisagree: false,
  redeem24x7: null,
  collateralAccepted: null,
  registeredFundOnChain: false,
  redemptionBusinessDaysOnly: false,
} satisfies Partial<ProductInput>

export const BUIDL: ProductInput = {
  ...base,
  id: 'buidl',
  eligibility: ['us_qualified_purchaser'],
  minInUsd: 5_000_000,
  minOutUsd: 250_000,
  feePct: 0.5,
  yield: { value: 3.83, convention: 'apy_7d', isNet: null, asOf: '2026-12-08' },
  holders: 100,
}

export const BENJI: ProductInput = {
  ...base,
  id: 'benji',
  eligibility: ['us_retail', 'us_accredited', 'us_qualified_purchaser'],
  minInUsd: 20,
  minOutUsd: null,
  feePct: 0.2,
  yield: { value: 3.79, convention: 'money_market_7d', isNet: true, asOf: '2026-11-16' },
  holders: 1144,
  registeredFundOnChain: true,
  redemptionBusinessDaysOnly: true,
}

export const USYC: ProductInput = {
  ...base,
  id: 'usyc',
  eligibility: ['non_us_institution'],
  minInUsd: 100_000,
  minOutUsd: null,
  feePct: null,
  yield: { value: 3.67, convention: 'apy_7d', isNet: null, asOf: '2026-12-07' },
  holders: 28,
}

export const USDY: ProductInput = {
  ...base,
  id: 'usdy',
  eligibility: ['non_us_individual', 'non_us_institution'],
  minInUsd: 500,
  minOutUsd: 500,
  feePct: null,
  yield: { value: 3.78, convention: 'apy_7d', isNet: null, asOf: '2026-12-08' },
  holders: 18714,
  sourcesDisagree: true, // fee is 0% on two trackers and 0.25% on a third
}
