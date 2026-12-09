import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { FLAG_LABEL, RULE_INFO } from '../src/xray'

describe('RULE_INFO', () => {
  it('has an entry for every rule the engine can emit', () => {
    const ids = [...new Set(readFileSync('src/engine/verdict.ts', 'utf8').match(/R[1-6]_[A-Z_]+/g) ?? [])]
    expect(ids.length).toBeGreaterThan(4)
    for (const id of ids) expect(RULE_INFO[id], id).toBeDefined()
  })

  it('has a plain label for every flag code', () => {
    const src = readFileSync('src/engine/verdict.ts', 'utf8') + readFileSync('src/engine/types.ts', 'utf8')
    const codes = [...new Set(src.match(/\b(LOW_HOLDERS|BUSINESS_DAYS_ONLY|STALE_DATA|SOURCES_DISAGREE|YIELD_NOT_COMPARABLE)\b/g) ?? [])]
    expect(codes.length).toBeGreaterThan(2)
    for (const c of codes) expect(FLAG_LABEL[c], c).toBeDefined()
  })
})
