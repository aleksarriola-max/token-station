import { describe, it, expect } from 'vitest'
import { freshness, sourceStatus, type Health } from './health'
import { plainLine } from './plain'
import { feeDrag, provenance, type Fact } from './xray'
import type { VerdictDto } from './api'

const now = new Date('2026-12-10T12:00:00Z')
const h = (o: Partial<Health>): Health => ({ lastRun: null, latestMetricAt: null, latestFactAt: '2026-12-09', currentFacts: 40, ...o })

describe('freshness', () => {
  it('says so before the first refresh', () => expect(freshness(h({}), now).level).toBe('none'))
  it('is ok within 36 hours', () => expect(freshness(h({ latestMetricAt: '2026-12-10T11:00:03Z' }), now).level).toBe('ok'))
  it('warns past 36 hours', () => expect(freshness(h({ latestMetricAt: '2026-12-08T11:00:00Z' }), now).level).toBe('warn'))
  it('warns when the last run failed, even if metrics are recent', () =>
    expect(freshness(h({ latestMetricAt: '2026-12-10T11:00:00Z', lastRun: { ran_at: '2026-12-10T11:00:00Z', ok: 0, rows: 0, error: 'x' } }), now).level).toBe('warn'))
  it('warns on a partial run and says what failed', () => {
    const f = freshness(h({ latestMetricAt: '2026-12-10T11:00:00Z', lastRun: { ran_at: '2026-12-10T11:00:00Z', ok: 1, rows: 9, error: 'partial: Error: Treasury feed had no usable entry' } }), now)
    expect(f.level).toBe('warn'); expect(f.text).toContain('Treasury feed')
  })
  it('always states the facts date', () => expect(freshness(h({}), now).text).toContain('2026-12-09'))
})

const v = (rule: string, inputs: Record<string, string | number | boolean | null> = {}): VerdictDto =>
  ({ outcome: 'NO', headline: '', ruleVersion: '2.0.0', flags: [], reasons: [{ rule, text: '', inputs }] }) as unknown as VerdictDto
const o = { personaLabel: 'US individual', institution: false, needsCollateral: false }

describe('plainLine', () => {
  it('R1 names who can buy and points to SGOV', () => {
    const t = plainLine(v('R1_ELIGIBILITY'), ['us_qualified_purchaser'], o)
    expect(t).toContain('US qualified purchaser'); expect(t).toContain('SGOV')
  })
  it('R2 states both numbers', () => expect(plainLine(v('R2_MINIMUM', { minInUsd: 5000000, budgetUsd: 10000 }), [], o)).toContain('$5,000,000'))
  it('R6 nudges institutions toward the collateral box only when it is unticked', () => {
    expect(plainLine(v('R6_DEFAULT'), [], { ...o, institution: true })).toContain('tick that box')
    expect(plainLine(v('R6_DEFAULT'), [], { ...o, institution: true, needsCollateral: true })).not.toContain('tick')
  })
})

describe('feeDrag', () => {
  it('computes yearly fees and the difference', () => expect(feeDrag(50000, 0.5, 0.09)).toEqual({ product: 250, twin: 45, extra: 205 }))
})

describe('provenance', () => {
  const f = (field: string, value: unknown): Fact => ({ field, value: JSON.stringify(value), unit: null, scope: null, status: 'confirmed', source_url: 'https://x.test/a', retrieved_at: '2026-12-09' })
  it('lists missing inputs as missing and sourced ones with a date', () => {
    const rows = provenance([f('min_in_usd', 5000000)], [])
    expect(rows.find(r => r.input === 'Minimum to enter')).toMatchObject({ source_url: 'https://x.test/a', date: '2026-12-09' })
    expect(rows.find(r => r.input === 'Fee')).toMatchObject({ status: 'missing', source_url: null })
  })
})

describe('sourceStatus', () => {
  it('flags a source with no good fetch', () => {
    const r = sourceStatus(h({ sources: { defillama: '2026-12-10T11:00:00Z', holders: null, treasury: '2026-12-09' } }), now)
    expect(r.find(x => x.key === 'holders')?.level).toBe('none')
    expect(r.find(x => x.key === 'defillama')?.level).toBe('ok')
  })
  it('gives Treasury five days because it publishes on business days', () => {
    const r = sourceStatus(h({ sources: { defillama: null, holders: null, treasury: '2026-12-07' } }), now)
    expect(r.find(x => x.key === 'treasury')?.level).toBe('ok')
  })
  it('warns when a source is stale', () => {
    const r = sourceStatus(h({ sources: { defillama: '2026-12-07T11:00:00Z', holders: null, treasury: null } }), now)
    expect(r.find(x => x.key === 'defillama')?.level).toBe('warn')
  })
})
