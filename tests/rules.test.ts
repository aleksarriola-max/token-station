import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { RULE_INFO } from '../src/xray'

describe('RULE_INFO', () => {
  it('has an entry for every rule the engine can emit', () => {
    const ids = [...new Set(readFileSync('src/engine/verdict.ts', 'utf8').match(/R[1-6]_[A-Z_]+/g) ?? [])]
    expect(ids.length).toBeGreaterThan(4)
    for (const id of ids) expect(RULE_INFO[id], id).toBeDefined()
  })
})
