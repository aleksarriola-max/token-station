import { describe, it, expect } from 'vitest'
import { decidingStop, flapFrame } from './motionMath'

describe('flapFrame', () => {
  it('settles each letter in turn and keeps spaces', () => {
    const r = () => 0 // always 'A'
    expect(flapFrame('No go', 0, 2, r)).toBe('AA AA')
    expect(flapFrame('No go', 3, 2, r)).toBe('No AA')
    expect(flapFrame('No go', 99, 2, r)).toBe('No go')
  })
})

describe('decidingStop', () => {
  it('maps rule ids to the stop on the line', () => {
    expect(decidingStop('R1_ELIGIBILITY')).toBe(0)
    expect(decidingStop('R4_YES_INSTITUTION')).toBe(3)
    expect(decidingStop('R6_DEFAULT')).toBe(5)
  })
  it('falls back to the last stop', () => expect(decidingStop(undefined)).toBe(5))
})

import { sectionProgress } from './motionMath'
describe('sectionProgress', () => {
  it('runs 0 to 1 across the sticky stretch', () => {
    expect(sectionProgress(0, 3000, 1000)).toBe(0)
    expect(sectionProgress(-1000, 3000, 1000)).toBe(0.5)
    expect(sectionProgress(-5000, 3000, 1000)).toBe(1)
  })
  it('is complete when the section is no taller than the screen', () => expect(sectionProgress(0, 800, 1000)).toBe(1))
})
