import { describe, it, expect } from 'vitest'
import { parseHash, viewHash } from './api'
import { show, feeMultiple, yieldMath, gapOverYears, oldestInput, plainInputs, plainValue, ruleNo, STATUS_MARK, type Fact } from './xray'
const f = (field: string, value: unknown, unit: string | null = null): Fact =>
  ({ field, value: JSON.stringify(value), unit, scope: null, status: 'confirmed', source_url: 'https://a.b/c', retrieved_at: '2026-12-08' })
describe('xray helpers', () => {
  it('formats money, percent and null honestly', () => {
    expect(show(f('min_in_usd', 5000000, 'USD'))).toBe('$5,000,000')
    expect(show(f('fee_pct', 0.5, 'pct/yr'))).toBe('0.5% per year')
    expect(show(f('fee_pct', null))).toBe('Not established')
  })
  it('computes the fee multiple against the twin, highest share class', () => {
    expect(feeMultiple([f('fee_pct', 0.5, 'pct/yr'), f('fee_pct', 0.2, 'pct/yr')], 0.09)).toBe(5.6)
    expect(feeMultiple([], 0.09)).toBeNull()
  })
  it('shows yield math only for a net yield and prints the arithmetic', () => {
    const twin = [{ metric: 'sec_yield_30d_pct', value: 3.89, is_net: 1, source_url: 'x', as_of: '2026-11-19' }]
    const same = f('yield_7d', { value: 3.79, convention: 'sec_30d', isNet: true, asOf: '2026-11-16' })
    expect(yieldMath([same], twin)?.gap).toBe(-0.1)
    const other = f('yield_7d', { value: 3.79, convention: 'money_market_7d', isNet: true, asOf: '2026-11-16' })
    expect(yieldMath([other], twin)).toMatchObject({ comparable: false, gap: null })
    const gross = f('yield_7d', { value: 3.79, convention: 'apy_7d', isNet: null, asOf: '2026-11-16' })
    expect(yieldMath([gross], twin)).toBeNull()
  })
})

describe('parseHash views', () => {
  it('routes compare and changes', () => {
    expect(parseHash('#/compare?persona=us_accredited')).toMatchObject({ view: 'compare', persona: 'us_accredited', id: null })
    expect(parseHash('#/changes').view).toBe('changes')
    expect(parseHash('#/p/buidl?persona=us_retail').view).toBeNull()
  })
})

import { fieldLabel } from './xray'
describe('labels', () => {
  it('shows eligibility as readable names', () => expect(show(f('eligibility', ['us_qualified_purchaser', 'non_us_individual']))).toBe('US qualified purchaser, Non-US individual'))
  it('falls back to spaced words for unknown fields', () => { expect(fieldLabel('min_out_usd')).toBe('minimum to sell'); expect(fieldLabel('some_new_field')).toBe('some new field') })
})

import { sparkPoints } from './xray'
describe('sparkPoints', () => {
  it('needs two points', () => expect(sparkPoints([3], 100, 20)).toBe(''))
  it('maps low to the bottom and high to the top', () => expect(sparkPoints([1, 3], 100, 20, 0)).toBe('0,20 100,0'))
  it('draws a flat series at mid-height', () => expect(sparkPoints([2, 2, 2], 100, 20, 0)).toBe('0,10 50,10 100,10'))
})

describe('gapOverYears', () => {
  it('scales a constant gap by years', () => expect(gapOverYears(50000, 0.1, [1, 3])).toEqual([{ years: 1, dollars: 50 }, { years: 3, dollars: 150 }]))
  it('keeps the sign of a negative gap', () => expect(gapOverYears(10000, -0.25, [2])[0].dollars).toBe(-50))
})

describe('oldestInput', () => {
  it('picks the earliest date and ignores missing ones', () => expect(oldestInput([{ date: '2026-12-09' }, { date: null }, { date: '2026-12-01' }])).toBe('2026-12-01'))
  it('is null when nothing has a source', () => expect(oldestInput([{ date: null }])).toBeNull())
})

describe('status marks', () => {
  it('pair a symbol with a word, so colour is never the only signal', () => {
    for (const m of Object.values(STATUS_MARK)) { expect(m.symbol.length).toBeGreaterThan(0); expect(m.label.length).toBeGreaterThan(3) }
  })
})

describe('new views', () => {
  it('parses the matrix and methodology routes', () => {
    expect(parseHash('#/matrix?persona=us_retail&budget=5000').view).toBe('matrix')
    expect(parseHash('#/methodology').view).toBe('methodology')
  })
  it('round-trips the amount and collateral setting in the matrix link', () => {
    const h = viewHash('matrix', 'non_us_institution', { budget: 25000, collateral: true })
    const r = parseHash(h)
    expect(r.view).toBe('matrix'); expect(r.budget).toBe(25000); expect(r.collateral).toBe(true)
  })
})

describe('ruleNo', () => {
  it('shortens rule ids for display', () => { expect(ruleNo('R6_DEFAULT')).toBe('Rule 6'); expect(ruleNo('R4_YES_INSTITUTION')).toBe('Rule 4') })
  it('leaves unknown ids alone', () => expect(ruleNo('X')).toBe('X'))
})

describe('plain values', () => {
  it('turns stored JSON into words', () => {
    expect(plainValue(['Ethereum', 'Solana'])).toBe('Ethereum, Solana'); expect(plainValue(null)).toBe('not established'); expect(plainValue(true)).toBe('yes')
  })
  it('names rule inputs and never prints null', () => {
    const s = plainInputs({ minInUsd: 100000, feePct: null, holders: null })
    expect(s).toBe('minimum to buy: $100,000, fee: not established, holders: not established'); expect(s).not.toContain('null')
  })
})
