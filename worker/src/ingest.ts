// Pure parsing of DefiLlama yields pools into metric rows. No I/O here so it is testable.
export const POOLS_URL = 'https://yields.llama.fi/pools';

export interface Pool { project: string; symbol: string; chain: string; tvlUsd: number; apy: number | null }
export interface MetricRow {
  product_id: string;
  metric: 'aum_usd' | 'apy_defillama';
  value: number;
  source: string;
  source_url: string;
  fetched_at: string;
}

// Which (project, symbol) pairs map to which product. BENJI is not covered by DefiLlama.
const MAP: Record<string, string> = {
  'blackrock-buidl:BUIDL': 'buidl',
  'circle-usyc:USYC': 'usyc',
  'invesco-ustb:USTB': 'ustb',
  'ondo-yield-assets:USDY': 'usdy',
  'ondo-yield-assets:OUSG': 'ousg',
};

export function parsePools(pools: Pool[], fetchedAt: string): MetricRow[] {
  const agg = new Map<string, { tvl: number; apyWeighted: number; apyTvl: number }>();
  for (const p of pools) {
    const id = MAP[`${p.project}:${p.symbol}`];
    if (!id || !Number.isFinite(p.tvlUsd)) continue;
    const a = agg.get(id) ?? { tvl: 0, apyWeighted: 0, apyTvl: 0 };
    a.tvl += p.tvlUsd;
    if (p.apy != null && Number.isFinite(p.apy)) { a.apyWeighted += p.apy * p.tvlUsd; a.apyTvl += p.tvlUsd; }
    agg.set(id, a);
  }
  const rows: MetricRow[] = [];
  for (const [id, a] of agg) {
    const base = { product_id: id, source: 'defillama', source_url: POOLS_URL, fetched_at: fetchedAt };
    rows.push({ ...base, metric: 'aum_usd', value: Math.round(a.tvl) });
    if (a.apyTvl > 0) rows.push({ ...base, metric: 'apy_defillama', value: Math.round((a.apyWeighted / a.apyTvl) * 100) / 100 });
  }
  return rows;
}
