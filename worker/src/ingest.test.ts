import { describe, it, expect } from 'vitest';
import { parsePools, parseTreasury, changesRss } from './ingest';

const T = '2026-12-08T11:00:00Z';
describe('parsePools', () => {
  it('sums TVL across chains and TVL-weights APY per product', () => {
    const rows = parsePools([
      { project: 'blackrock-buidl', symbol: 'BUIDL', chain: 'Ethereum', tvlUsd: 300, apy: 4 },
      { project: 'blackrock-buidl', symbol: 'BUIDL', chain: 'Solana', tvlUsd: 100, apy: 3 },
    ], T);
    expect(rows.find(r => r.metric === 'aum_usd')?.value).toBe(400);
    expect(rows.find(r => r.metric === 'apy_defillama')?.value).toBe(3.75);
  });
  it('splits Ondo pools by symbol and ignores unmapped pools', () => {
    const rows = parsePools([
      { project: 'ondo-yield-assets', symbol: 'USDY', chain: 'Ethereum', tvlUsd: 10, apy: 3.78 },
      { project: 'ondo-yield-assets', symbol: 'OUSG', chain: 'XRPL', tvlUsd: 5, apy: 3.92 },
      { project: 'uniswap-v2', symbol: 'WETH-BENJI', chain: 'Base', tvlUsd: 1, apy: 0.5 },
    ], T);
    expect(rows.map(r => r.product_id).sort()).toEqual(['ousg', 'ousg', 'usdy', 'usdy']);
  });
  it('omits APY when no pool reports one, and every row carries source and date', () => {
    const rows = parsePools([{ project: 'circle-usyc', symbol: 'USYC', chain: 'BSC', tvlUsd: 7, apy: null }], T);
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ source: 'defillama', fetched_at: T });
    expect(rows[0].source_url).toContain('yields.llama.fi');
  });
});

import { parseHolders } from './ingest';
describe('parseHolders', () => {
  it('parses string counts and sums share classes with a caveat in the source', () => {
    const rows = parseHolders({ buidl: ['55', '10'], usdy: ['1385'] }, T);
    expect(rows.find(r => r.product_id === 'buidl')).toMatchObject({ value: 65, metric: 'holders_ethereum' });
    expect(rows.find(r => r.product_id === 'buidl')?.source).toContain('counted twice');
    expect(rows.find(r => r.product_id === 'usdy')?.value).toBe(1385);
  });
  it('skips a product when any contract count is missing or invalid', () => {
    expect(parseHolders({ ousg: ['52', null], ustb: ['abc'], usyc: ['24'] }, T).map(r => r.product_id)).toEqual(['usyc']);
  });
});

describe('parseTreasury', () => {
  const entry = (d: string, m1: string, m3: string) => `<entry><content><m:properties><d:NEW_DATE m:type="Edm.DateTime">${d}T00:00:00</d:NEW_DATE><d:BC_1MONTH m:type="Edm.Double">${m1}</d:BC_1MONTH><d:BC_3MONTH m:type="Edm.Double">${m3}</d:BC_3MONTH></m:properties></content></entry>`
  it('picks the newest dated entry, whatever the order', () => {
    const xml = `<feed>${entry('2026-12-08', '4.29', '4.37')}${entry('2026-12-05', '4.30', '4.38')}</feed>`
    expect(parseTreasury(xml)).toEqual({ asOf: '2026-12-08', m1: 4.29, m3: 4.37 })
  })
  it('returns null for an empty month or bad numbers', () => {
    expect(parseTreasury('<feed></feed>')).toBeNull()
    expect(parseTreasury(`<feed>${entry('2026-12-08', 'N/A', '4.37')}</feed>`)).toBeNull()
  })
})

describe('changesRss', () => {
  const row = { id: 7, product_id: 'ustb', field: 'min_out_usd', old_value: '0', new_value: null, source_url: 'https://x.y/z?a=1&b=2', changed_at: '2026-12-09' }
  it('escapes markup and keeps a stable guid', () => {
    const x = changesRss([row], 'https://s.example')
    expect(x).toContain('ts-change-7'); expect(x).toContain('a=1&amp;b=2'); expect(x).not.toContain('&b=2')
  })
  it('is valid with no changes', () => expect(changesRss([], 'https://s.example')).toContain('</channel></rss>'))
})
