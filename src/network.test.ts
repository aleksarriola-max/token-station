import { describe, expect, it } from 'vitest'
import { describeBlast, money, stepLayout, type Blast, type Pt } from './network'

const bny: Blast = {
  node: 'The Bank of New York Mellon', kind: 'Custodian', unknown_reason: 'no CUSTODIED_BY edge on record, so these funds may or may not depend on it',
  dependents: [{ fund: 'buidl', aum_usd: 1943426346 }, { fund: 'usyc', aum_usd: 2232246051, status: 'unconfirmed' }],
  aum_at_stake_usd: 4176, share_of_total_aum_pct: 66.6, of_which_unconfirmed_usd: 2232246051, total_aum_usd: 7166224367, unknown_funds: ['benji', 'ousg'],
}
describe('describeBlast', () => {
  it('states stake, unconfirmed share and unknowns', () => {
    const t = describeBlast({ ...bny, aum_at_stake_usd: 4176472397 }).join(' ')
    expect(t).toContain('$4.18B'); expect(t).toContain('66.6%'); expect(t).toContain('$2.23B'); expect(t).toContain('Unknown, not safe: BENJI, OUSG'); expect(t).toContain('may or may not depend')
  })
  it('never calls a missing edge safe', () => {
    expect(describeBlast(bny).join(' ')).not.toMatch(/unaffected|not affected/i)
  })
  it('money formats billions and millions', () => { expect(money(1.5e9)).toBe('$1.50B'); expect(money(150e6)).toBe('$150M') })
})
describe('stepLayout', () => {
  it('keeps nodes inside the box and separates overlapping ones', () => {
    const pts: Pt[] = [{ x: 100, y: 100, vx: 0, vy: 0 }, { x: 101, y: 100, vx: 0, vy: 0 }]
    for (let i = 0; i < 80; i++) stepLayout(pts, [], 400, 300, 1)
    expect(Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y)).toBeGreaterThan(40)
    for (const p of pts) { expect(p.x).toBeGreaterThanOrEqual(24); expect(p.x).toBeLessThanOrEqual(376) }
  })
})
