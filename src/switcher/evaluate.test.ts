import { describe, expect, it } from 'vitest'
import { evaluate } from './evaluate'
import type { SwitchInput } from './types'

const example: SwitchInput = {
  amount: '1000000', holdingYears: '1', fX: '0.005', fY: '0.0015',
  feeTiers: { Y: { thresholdUsd: '25000000', rateAbove: '0.0005' } },
  sell: { X2: { usd: '100' } }, buy: { Y5: { usd: '50' } }, tax: { account: 'skipped' },
}

describe('marginal annual fee tiers', () => {
  it('reproduces the published receipt below the USTB threshold', () => {
    expect(evaluate(example)).toMatchObject({ C: '150.00', VY: '999850.00', S: '3499.48', N: '3349.48' })
  })

  it('uses the lower rate only on the invested balance above $25 million', () => {
    const verdict = evaluate({ ...example, amount: '50000000' })
    expect(verdict).toMatchObject({ VY: '49999850.00', S: '199999.33', N: '199849.33' })
    expect(verdict.derived.find(line => line.id === 'S')?.formula).toContain('0.05% × 24,999,850.00')
  })
})
