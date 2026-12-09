import { describe, it, expect } from 'vitest'
import { plainLine } from './plain'
import type { VerdictDto } from './api'

const r4 = (inputs: Record<string, unknown>) => ({ outcome: 'YES', headline: '', ruleVersion: '2.0.0', flags: [], reasons: [{ rule: 'R4_YES_INSTITUTION', text: '', inputs }] }) as unknown as VerdictDto
const o = { personaLabel: 'Non-US institution', institution: true, needsCollateral: true }

describe('plainLine R4', () => {
  it('never prints null when the fee is unknown', () => {
    const s = plainLine(r4({ minInUsd: 100000, feePct: null }), [], o)
    expect(s).not.toContain('null'); expect(s).toContain('$100,000 minimum'); expect(s).toContain('not established')
  })
  it('names both costs when known', () => expect(plainLine(r4({ minInUsd: 5000, feePct: 0.15 }), [], o)).toContain('a 0.15% yearly fee'))
})
