// The product's promise as a test: no fact without a source and a date.
import { describe, it, expect } from 'vitest'
import { readFileSync, readdirSync } from 'node:fs'

const seed = JSON.parse(readFileSync('data/seed.json', 'utf8'))
const dateRe = /^\d{4}-\d{2}-\d{2}$/

describe('seed data', () => {
  it('every fact has a valid status, an https source and an ISO date', () => {
    for (const f of seed.facts) {
      expect(['confirmed', 'unconfirmed', 'conflicting'], `${f.product_id}.${f.field} status`).toContain(f.status)
      expect(f.source_url, `${f.product_id}.${f.field} source`).toMatch(/^https:\/\//)
      expect(f.retrieved_at, `${f.product_id}.${f.field} date`).toMatch(dateRe)
    }
  })
  it('every twin metric has a source and an as-of date', () => {
    for (const m of seed.twin_metrics) { expect(m.source_url).toMatch(/^https:\/\//); expect(m.as_of).toMatch(dateRe) }
  })
})

describe('migrations', () => {
  const files = readdirSync('d1/migrations').filter(n => n.endsWith('.sql')).sort()
  it('numbers are contiguous', () => files.forEach((n, i) => expect(n.slice(0, 4)).toBe(String(i + 1).padStart(4, '0'))))
  it('every INSERT INTO facts row carries an https URL and a date', () => {
    for (const n of files) {
      const sql = readFileSync('d1/migrations/' + n, 'utf8')
      for (const stmt of sql.split(/;\s*\n/).filter(s => /INSERT INTO facts/.test(s) && /VALUES/.test(s))) {
        expect(stmt, `${n}: ${stmt.slice(0, 80)}`).toMatch(/'https:\/\/[^']+'/)
        expect(stmt, `${n}: ${stmt.slice(0, 80)}`).toMatch(/'\d{4}-\d{2}-\d{2}'\s*\)/)
      }
    }
  })
})
