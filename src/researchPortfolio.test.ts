import { expect, it } from 'vitest'
import { inputCents } from './researchPortfolio'

it('accepts exact-cent allocations that add up to the full budget', () => {
  expect(inputCents('0.10')! + inputCents('.20')!).toBe(inputCents('0.30'))
})

it('rejects negative, fractional-cent and unsafe inputs', () => {
  for (const value of ['-1', '10.001', '1e30', '90071992547409.92']) {
    expect(inputCents(value)).toBeNull()
  }
})
