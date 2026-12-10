import { describe, it, expect } from 'vitest'
import { toProductInput, twinYieldFrom, type FactRow } from './adapt'
import { computeVerdict } from './verdict'

const f = (product_id: string, field: string, value: unknown, status: FactRow['status'] = 'confirmed', scope: string | null = null): FactRow =>
  ({ product_id, field, value: JSON.stringify(value), scope, status, source_url: 'https://x', retrieved_at: '2026-12-08' })
const twin = twinYieldFrom([{ metric: 'sec_yield_30d_pct', value: 3.89, is_net: 1, as_of: '2026-11-19' }])
const NOW = new Date('2026-12-09T00:00:00Z')

describe('toProductInput', () => {
  it('uses the highest share-class fee and ignores null fee values', () => {
    const { input } = toProductInput('buidl', [f('buidl', 'fee_pct', 0.5, 'confirmed', 'Ethereum'), f('buidl', 'fee_pct', 0.2), f('usdy', 'fee_pct', null)], [], twin, NOW)
    expect(input.feePct).toBe(0.5)
  })
  it('reports unconfirmed fields and marks key conflicts as sources disagree', () => {
    const { input, unconfirmed } = toProductInput('usdy', [f('usdy', 'fee_pct', null, 'conflicting'), f('usdy', 'min_in_usd', 500, 'unconfirmed')], [], twin, NOW)
    expect(unconfirmed.sort()).toEqual(['fee_pct', 'min_in_usd'])
    expect(input.sourcesDisagree).toBe(true)
  })
  it('keeps a reported USTB minimum visible as unconfirmed without issuing a budget denial', () => {
    const facts = [
      f('ustb', 'eligibility', ['us_accredited']),
      f('ustb', 'min_in_usd', 100000, 'unconfirmed'),
      f('ustb', 'min_out_usd', 0, 'conflicting'),
    ]
    const user = { persona: 'us_accredited', budgetUsd: 50000 } as const
    const { input, unconfirmed } = toProductInput('ustb', facts, [], twin, NOW)
    expect(input.minInUsd).toBeNull()
    expect(input.minOutUsd).toBeNull()
    expect(unconfirmed).toContain('min_in_usd')
    expect(computeVerdict(input, user).reasons[0].rule).toBe('R6_DEFAULT')
    const confirmed = toProductInput('ustb', [...facts, f('ustb', 'min_in_usd', 100000)], [], twin, NOW)
    expect(computeVerdict(confirmed.input, user).reasons[0].rule).toBe('R2_MINIMUM')
  })
  it('keeps B1/B2 unverified (null) unless a confirmed fact says otherwise', () => {
    expect(toProductInput('buidl', [], [], twin, NOW).input.redeem24x7).toBeNull()
    expect(toProductInput('buidl', [f('buidl', 'collateral_accepted', true)], [], twin, NOW).input.collateralAccepted).toBe(true)
  })
  it('flags stale metrics only when metrics exist and are older than 72h', () => {
    const old = [{ product_id: 'buidl', metric: 'aum_usd', value: 1, fetched_at: '2026-12-01T00:00:00Z' }]
    expect(toProductInput('buidl', [], old, twin, NOW).input.dataStale).toBe(true)
    expect(toProductInput('buidl', [], [], twin, NOW).input.dataStale).toBe(false)
  })
  it('BENJI from database-shaped rows gives a YES for US retail with the business-days flag', () => {
    const facts = [
      f('benji', 'eligibility', ['us_retail', 'us_accredited', 'us_qualified_purchaser']),
      f('benji', 'min_in_usd', 20, 'unconfirmed'), f('benji', 'fee_pct', 0.2),
      f('benji', 'registered_fund_on_chain', true), f('benji', 'redemption_business_days_only', true),
      f('benji', 'yield_7d', { value: 3.79, convention: 'money_market_7d', isNet: true, asOf: '2026-11-16' }, 'unconfirmed'),
    ]
    const { input } = toProductInput('benji', facts, [], twin, NOW)
    const v = computeVerdict(input, { persona: 'us_retail' })
    expect(v.outcome).toBe('YES')
    expect(v.flags.map(x => x.code)).toContain('BUSINESS_DAYS_ONLY')
  })
  it('BUIDL for a US retail user is CANNOT_BUY from database-shaped rows', () => {
    const { input } = toProductInput('buidl', [f('buidl', 'eligibility', ['us_qualified_purchaser'])], [], twin, NOW)
    expect(computeVerdict(input, { persona: 'us_retail' }).outcome).toBe('CANNOT_BUY')
  })
})
