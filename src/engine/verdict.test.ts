import { describe, expect, it } from 'vitest'
import { BENJI, BUIDL, SGOV_SEC_30D, USDY, USYC } from './fixtures'
import { computeVerdict } from './verdict'
import { LOW_HOLDERS_MAX, type ProductInput } from './types'

const codes = (v: ReturnType<typeof computeVerdict>) => v.flags.map((f) => f.code)

describe('R1 eligibility gate', () => {
  it('BUIDL is CANNOT BUY for US retail', () => {
    const v = computeVerdict(BUIDL, { persona: 'us_retail' })
    expect(v.outcome).toBe('CANNOT_BUY')
    expect(v.reasons[0].rule).toBe('R1_ELIGIBILITY')
  })

  it('USYC is CANNOT BUY for US retail and for non-US individuals', () => {
    expect(computeVerdict(USYC, { persona: 'us_retail' }).outcome).toBe('CANNOT_BUY')
    expect(computeVerdict(USYC, { persona: 'non_us_individual' }).outcome).toBe('CANNOT_BUY')
  })

  it('the gate fires before cost rules', () => {
    const cheapLoser: ProductInput = {
      ...BUIDL,
      yield: { value: 1, convention: 'sec_30d', isNet: true, asOf: '2026-12-08' },
    }
    expect(computeVerdict(cheapLoser, { persona: 'us_retail' }).outcome).toBe('CANNOT_BUY')
  })
})

describe('R2 minimum barrier', () => {
  it('fires only when a budget is supplied and is below the minimum', () => {
    const noBudget = computeVerdict(BUIDL, { persona: 'us_qualified_purchaser' })
    expect(noBudget.reasons[0].rule).not.toBe('R2_MINIMUM')
    const low = computeVerdict(BUIDL, { persona: 'us_qualified_purchaser', budgetUsd: 1_000_000 })
    expect(low.outcome).toBe('NO')
    expect(low.reasons[0].rule).toBe('R2_MINIMUM')
    expect(low.reasons[0].inputs.minInUsd).toBe(5_000_000)
  })
})

describe('R3 cost without benefit', () => {
  const comparable = (value: number, benefitOn = false): ProductInput => ({
    ...BUIDL,
    eligibility: ['us_qualified_purchaser'],
    yield: { value, convention: 'sec_30d', isNet: true, asOf: '2026-12-08' },
    twinYield: SGOV_SEC_30D,
    redeem24x7: benefitOn ? true : null,
  })

  it('is NO when comparable net yield is below the twin and no benefit is verified', () => {
    const v = computeVerdict(comparable(3.5), { persona: 'us_qualified_purchaser' })
    expect(v.outcome).toBe('NO')
    expect(v.reasons[0].rule).toBe('R3_COST_NO_BENEFIT')
    expect(v.reasons[0].inputs.twinYieldPct).toBe(3.89)
  })

  it('does not fire when a verified benefit exists', () => {
    const v = computeVerdict(comparable(3.5, true), { persona: 'us_qualified_purchaser' })
    expect(v.outcome).not.toBe('NO')
  })

  it('does not fire when yields are not comparable, and says so', () => {
    const v = computeVerdict(BUIDL, { persona: 'us_qualified_purchaser' })
    expect(v.reasons[0].rule).not.toBe('R3_COST_NO_BENEFIT')
    expect(codes(v)).toContain('YIELD_NOT_COMPARABLE')
  })
})

describe('R4 and R5 YES rules', () => {
  it('BUIDL for an institution is NO CLEAR EDGE while 24/7 and collateral are unverified', () => {
    const v = computeVerdict(BUIDL, { persona: 'us_qualified_purchaser', needsCollateral: true })
    expect(v.outcome).toBe('NO_CLEAR_EDGE')
  })

  it('BUIDL for an institution becomes YES once collateral acceptance is verified', () => {
    const verified: ProductInput = { ...BUIDL, collateralAccepted: true }
    const v = computeVerdict(verified, { persona: 'us_qualified_purchaser', needsCollateral: true })
    expect(v.outcome).toBe('YES')
    expect(v.reasons[0].rule).toBe('R4_YES_INSTITUTION')
  })

  it('BENJI for US retail is YES with the business-days flag', () => {
    const v = computeVerdict(BENJI, { persona: 'us_retail', budgetUsd: 100 })
    expect(v.outcome).toBe('YES')
    expect(v.reasons[0].rule).toBe('R5_YES_RETAIL')
    expect(codes(v)).toContain('BUSINESS_DAYS_ONLY')
    expect(codes(v)).not.toContain('LOW_HOLDERS')
  })

  it('USDY for a non-US individual is YES (B3 counts for retail personas)', () => {
    const usdyRegistered: ProductInput = { ...USDY, registeredFundOnChain: true }
    expect(computeVerdict(usdyRegistered, { persona: 'non_us_individual' }).outcome).toBe('YES')
  })
})

describe('LOW_HOLDERS boundary', () => {
  const withHolders = (n: number): ProductInput => ({ ...BUIDL, holders: n })
  it.each([
    [LOW_HOLDERS_MAX - 1, true],
    [LOW_HOLDERS_MAX, true],
    [LOW_HOLDERS_MAX + 1, false],
  ])('holders=%i fires=%s', (n, fires) => {
    const v = computeVerdict(withHolders(n), { persona: 'us_qualified_purchaser' })
    expect(codes(v).includes('LOW_HOLDERS')).toBe(fires)
  })

  it('does not flag when the holder count is unknown', () => {
    const v = computeVerdict({ ...BUIDL, holders: null }, { persona: 'us_qualified_purchaser' })
    expect(codes(v)).not.toContain('LOW_HOLDERS')
  })

  it('BUIDL (100 holders) and USYC (28 holders) are flagged today', () => {
    expect(codes(computeVerdict(BUIDL, { persona: 'us_qualified_purchaser' }))).toContain('LOW_HOLDERS')
    expect(codes(computeVerdict(USYC, { persona: 'non_us_institution' }))).toContain('LOW_HOLDERS')
  })
})

describe('flags and determinism', () => {
  it('stale data and source disagreement show up as flags', () => {
    const v = computeVerdict(
      { ...BENJI, dataStale: true, sourcesDisagree: true },
      { persona: 'us_retail' },
    )
    expect(codes(v)).toEqual(expect.arrayContaining(['STALE_DATA', 'SOURCES_DISAGREE']))
  })

  it('is deterministic and records its rule version', () => {
    const a = computeVerdict(BENJI, { persona: 'us_retail' })
    const b = computeVerdict(BENJI, { persona: 'us_retail' })
    expect(a).toEqual(b)
    expect(a.ruleVersion).toBe('2.0.0')
  })
})

describe('R6 text', () => {
  it('names only what is actually unverified', () => {
    const base = USYC
    const v = computeVerdict({ ...base, redeem24x7: true, collateralAccepted: null }, { persona: 'non_us_institution' })
    const r6 = v.reasons.find(r => r.rule === 'R6_DEFAULT')
    if (r6) { expect(r6.text).not.toMatch(/24\/7/); expect(r6.text).toMatch(/collateral/) }
  })
})
