import { describe, expect, it } from 'vitest'
import { currentAlert, currentWeight, gauge, pickAudit, previousWeight, publisher } from './controlRoomModel'

describe('exposure gauge', () => {
  it('places the historical OUSG example where the sketch does', () => {
    const g = gauge(3200, 3341, 3170)
    expect(g.state).toBe('crossed')
    expect(g.headline).toBe('Exposure limit crossed')
    expect(g.deltaText).toBe('1.41 percentage points above your limit')
    expect(g.limitLabel).toBe('32% limit')
    expect(g.markers.map(m => [m.kind, m.left, m.label])).toEqual([['previous', 42.5, '31.70%'], ['current', 85.25, '33.41%']])
  })
  it('omits the marker and says unverified when the weight is missing', () => {
    const g = gauge(3200, null, null)
    expect(g.state).toBe('unknown')
    expect(g.markers).toEqual([])
    expect(g.deltaText).toBeNull()
  })
  it('distinguishes staying above from crossing, and within', () => {
    expect(gauge(3200, 3400, 3300).state).toBe('above')
    expect(gauge(3200, 3000, null).state).toBe('within')
    expect(gauge(3200, 3000, null).deltaText).toBe('2.00 percentage points below your limit')
    expect(gauge(3200, 3200, null).deltaText).toBe('At your limit')
  })
  it('widens the scale for far values and stacks labels that would collide', () => {
    const far = gauge(1000, 5000, null)
    expect(far.markers[0].left).toBeLessThanOrEqual(97)
    const close = gauge(3200, 3341, 3330)
    expect(close.markers[0].row).toBe(1)
  })
})

describe('audit selection and evidence', () => {
  const base = { id: 'a', origin: 'buidl', target: 'ousg', revisions: 2 }
  it('uses an alert only while it describes the latest weight', () => {
    const alert = { publication: 'p', date: '2026-12-09', source: 'https://ondo.finance/ousg', prior: 3170, weight: 3341, maximum: 3200 }
    expect(currentAlert({ ...base, limitBps: 3200, weight: 3341, alerts: [alert] })).toBe(alert)
    expect(currentAlert({ ...base, weight: 3000, alerts: [alert] })).toBeUndefined()
    expect(previousWeight({ ...base, limitBps: 3200, weight: 3341, alerts: [alert] })).toBe(3170)
    expect(currentAlert({ ...base, limitBps: 3400, weight: 3341, alerts: [alert] })).toBeUndefined()
    expect(currentAlert({ ...base, limitBps: 3200, weight: 3341, weightPublication: 'newer', alerts: [alert] })).toBeUndefined()
  })
  it('falls back to the prior revision position, else unknown', () => {
    const pos = [{ fund: 'ousg', underlying: 'buidl', date: '2026-11-28', source: 's', weight_bps: 3100 }]
    expect(previousWeight({ ...base, weight: 3341 }, pos)).toBe(3100)
    expect(previousWeight({ ...base, weight: 3341 })).toBeNull()
  })
  it('prefers the opened audit, then one with a saved limit', () => {
    const list = [{ ...base, id: 'x' }, { ...base, id: 'y', limitBps: 3200 }]
    expect(pickAudit(list)?.id).toBe('y')
    expect(pickAudit(list, 'x')?.id).toBe('x')
    expect(pickAudit([])).toBeUndefined()
  })
  it('names known issuers from the source host and keeps unknown hosts as they are', () => {
    expect(publisher('https://ondo.finance/ousg')).toBe('Ondo Finance')
    expect(publisher('https://example.org/a')).toBe('example.org')
    expect(publisher('not a url')).toBe('Source')
  })
})

it('keeps an unreported watched weight unknown even when the revision has older evidence', () => {
  const audit = { id: 'a', origin: 'buidl', target: 'ousg', limitBps: 3200, weight: null, revisions: 2 }
  const position = { fund: 'ousg', underlying: 'buidl', date: '2026-12-09', source: 's', weight_bps: 3341 }
  expect(currentWeight(audit, position)).toBeNull()
  expect(currentWeight({ ...audit, limitBps: null }, position)).toBe(3341)
})
