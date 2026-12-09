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

// ---- Ethereum holder counts (Blockscout, keyless). One chain only: a lower bound, never fed to the LOW_HOLDERS flag. ----
export const BLOCKSCOUT = 'https://eth.blockscout.com';
export const ETH_TOKENS: Record<string, string[]> = {
  buidl: ['0x7712c34205737192402172409a8F7ccef8aA2AEc', '0x6a9DA2D710BB9B700acde7Cb81F10F1fF8C89041'], // BUIDL and BUIDL-I share classes
  usdy: ['0x96F6eF951840721AdBF46Ac996b59E0235CB985C'],
  ousg: ['0x1B19C19393e2d034D8Ff31ff34c81252FcBbee92'],
  ustb: ['0x43415eB6ff9DB7E26A15b704e7A3eDCe97d31C4e'],
  usyc: ['0x136471a34f6ef19fE571EFFC1CA711fdb8E49f2b'],
};

export interface HolderRow { product_id: string; metric: 'holders_ethereum'; value: number; source: string; source_url: string; fetched_at: string }

/** counts: product id -> holder counts per contract (Blockscout returns them as strings). Skips products with any bad count. */
export function parseHolders(counts: Record<string, (string | number | null | undefined)[]>, fetchedAt: string): HolderRow[] {
  const rows: HolderRow[] = [];
  for (const [id, list] of Object.entries(counts)) {
    const nums = list.map(c => (c === null || c === undefined || c === '' ? NaN : Number(c)));
    if (!nums.length || nums.some(n => !Number.isFinite(n) || n < 0)) continue;
    const classes = nums.length > 1 ? `; sum of ${nums.length} share-class contracts, wallets in more than one counted twice` : '';
    rows.push({ product_id: id, metric: 'holders_ethereum', value: nums.reduce((a, b) => a + b, 0),
      source: `blockscout-ethereum${classes}`, source_url: `${BLOCKSCOUT}/token/${ETH_TOKENS[id]?.[0] ?? ''}`, fetched_at: fetchedAt });
  }
  return rows;
}

export const treasuryUrl = (yyyymm: string) =>
  `https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month=${yyyymm}`
export const treasuryPage = (yyyymm: string) =>
  `https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve&field_tdr_date_value_month=${yyyymm}`

export interface TreasuryRates { asOf: string; m1: number; m3: number }
/** Newest daily par-yield entry in Treasury's monthly Atom feed. Returns null when the month has no usable entry. */
export function parseTreasury(xml: string): TreasuryRates | null {
  let best: TreasuryRates | null = null
  for (const entry of xml.split('<entry').slice(1)) {
    const date = /<d:NEW_DATE[^>]*>(\d{4}-\d{2}-\d{2})/.exec(entry)?.[1]
    const m1 = Number(/<d:BC_1MONTH[^>]*>([\d.]+)</.exec(entry)?.[1])
    const m3 = Number(/<d:BC_3MONTH[^>]*>([\d.]+)</.exec(entry)?.[1])
    if (!date || !Number.isFinite(m1) || !Number.isFinite(m3) || m1 <= 0 || m3 <= 0) continue
    if (!best || date > best.asOf) best = { asOf: date, m1, m3 }
  }
  return best
}
