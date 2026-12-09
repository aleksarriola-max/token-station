import { describe, it, expect } from 'vitest'
import { readFileSync, readdirSync } from 'node:fs'
import { STATUS_MARK } from '../src/xray'

describe('fact statuses', () => {
  it('every status written by the seed or a migration has a marker', () => {
    const seed = JSON.parse(readFileSync('data/seed.json', 'utf8')) as { facts: { status: string }[] }
    const used = new Set(seed.facts.map(f => f.status))
    for (const f of readdirSync('d1/migrations')) {
      for (const line of readFileSync(`d1/migrations/${f}`, 'utf8').split('\n').filter(l => l.startsWith('INSERT INTO facts'))) {
        const m = /'([a-z]+)','https:/.exec(line)
        if (m) used.add(m[1])
      }
    }
    for (const st of used) expect(STATUS_MARK[st as keyof typeof STATUS_MARK], st).toBeDefined()
  })
})
