import { describe, it, expect } from 'vitest';
import { parsePools } from './ingest';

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
