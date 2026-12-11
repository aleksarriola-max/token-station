import { expect, it } from 'vitest'
import { inputCents, portfolioExposure } from './researchPortfolio'

it('accepts exact-cent allocations that add up to the full budget', () => {
  expect(inputCents('0.10')! + inputCents('.20')!).toBe(inputCents('0.30'))
})

it('keeps exposure exactly equal to the limit within policy', () => {
  expect(portfolioExposure([{ cents: 3, weightBps: 3341 }], 3, 3341).status).toBe('within')
  expect(portfolioExposure([{ cents: 3, weightBps: 3341 }], 3, 3340).status).toBe('above')
})

it('distinguishes unreported exposure from an explicit zero', () => {
  expect(portfolioExposure([{ cents: 50000000, weightBps: 3341 }, { cents: 50000000, weightBps: null }], 100000000, 3200))
    .toEqual({ knownDollars: 167050, maximumDollars: 667050, unreportedDollars: 500000, status: 'uncertain' })
  expect(portfolioExposure([{ cents: 50000000, weightBps: 0 }], 100000000, 0).status).toBe('within')
})

it('rejects negative, fractional-cent and unsafe inputs', () => {
  for (const value of ['-1', '10.001', '1e30', '90071992547409.92']) {
    expect(inputCents(value)).toBeNull()
  }
})
