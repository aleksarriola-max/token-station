import { changesRss, type ChangeRow, parsePools, parseHolders, parseTreasury, treasuryUrl, treasuryPage, POOLS_URL, ETH_TOKENS, BLOCKSCOUT, type Pool } from './ingest';
import { toProductInput, twinYieldFrom, type FactRow, type MetricRowDb, type TwinMetricRow } from '../../src/engine/adapt';
import { computeVerdict } from '../../src/engine/verdict';
import type { Persona } from '../../src/engine/types';

const PERSONAS: Persona[] = ['us_retail', 'us_accredited', 'us_qualified_purchaser', 'non_us_individual', 'non_us_institution'];

export interface Env { DB: D1Database }

async function ingest(env: Env): Promise<{ rows: number; errors: string[] }> {
  const fetchedAt = new Date().toISOString();
  const rows: { product_id: string; metric: string; value: number; source: string; source_url: string; fetched_at: string }[] = [];
  const errors: string[] = [];
  let treasuryOk = false;
  const HDRS = { 'User-Agent': 'token-station/1.0 (read-only educational tool; +https://token-station.aleksarriola.workers.dev)', Accept: '*/*' };

  try {
    const res = await fetch(POOLS_URL, { headers: HDRS });
    if (!res.ok) throw new Error(`DefiLlama ${res.status}`);
    rows.push(...parsePools(((await res.json()) as { data: Pool[] }).data, fetchedAt));
  } catch (e) { errors.push(String(e)); }

  try {
    const counts: Record<string, (string | null)[]> = {};
    await Promise.all(Object.entries(ETH_TOKENS).map(async ([id, addrs]) => {
      counts[id] = await Promise.all(addrs.map(async a => {
        const r = await fetch(`${BLOCKSCOUT}/api/v2/tokens/${a}`, { headers: HDRS });
        if (!r.ok) { errors.push(`Blockscout ${id} ${r.status}`); return null; }
        return ((await r.json()) as { holders_count?: string }).holders_count ?? null;
      }));
    }));
    const hr = parseHolders(counts, fetchedAt);
    if (hr.length === 0 && !errors.some(e => e.startsWith('Blockscout'))) errors.push('Blockscout returned no usable holder counts');
    rows.push(...hr);
  } catch (e) { errors.push(String(e)); }

  // Treasury bill reference rates (a context line in Lens 3, never ranked).
  try {
    const now = new Date();
    const ym = (d: Date) => `${d.getUTCFullYear()}${String(d.getUTCMonth() + 1).padStart(2, '0')}`;
    const prev = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - 1, 1));
    let found: { ym: string; r: NonNullable<ReturnType<typeof parseTreasury>> } | null = null;
    for (const m of [ym(now), ym(prev)]) {
      const res = await fetch(treasuryUrl(m), { headers: HDRS });
      if (!res.ok) { errors.push(`Treasury ${m} ${res.status}`); continue; }
      const body = await res.text();
      const r = parseTreasury(body);
      if (r) { found = { ym: m, r }; break; }
      errors.push(`Treasury ${m} parsed 0 entries (${body.length} bytes, ${body.includes('<entry') ? 'has' : 'no'} entry tags)`);
    }
    if (!found) throw new Error('Treasury feed had no usable entry');
    const url = treasuryPage(found.ym);
    await env.DB.batch([
      env.DB.prepare("INSERT OR IGNORE INTO twin_metrics (twin_id, metric, value, is_net, source_url, as_of) VALUES ('sgov','tbill_1m_cmt_pct',?,NULL,?,?)").bind(found.r.m1, url, found.r.asOf),
      env.DB.prepare("INSERT OR IGNORE INTO twin_metrics (twin_id, metric, value, is_net, source_url, as_of) VALUES ('sgov','tbill_3m_cmt_pct',?,NULL,?,?)").bind(found.r.m3, url, found.r.asOf),
    ]);
    treasuryOk = true;
  } catch (e) { errors.push(String(e)); }

  if (rows.length === 0 && !treasuryOk) throw new Error('no rows parsed; refusing to write: ' + errors.join('; '));
  await env.DB.batch(rows.map(r =>
    env.DB.prepare('INSERT OR IGNORE INTO metrics (product_id, metric, value, source, source_url, fetched_at) VALUES (?,?,?,?,?,?)')
      .bind(r.product_id, r.metric, r.value, r.source, r.source_url, r.fetched_at)));
  return { rows: rows.length + (treasuryOk ? 2 : 0), errors };
}

async function runIngest(env: Env): Promise<void> {
  const ranAt = new Date().toISOString();
  let ok = 1, rows = 0, error: string | null = null;
  try { const r = await ingest(env); rows = r.rows; if (r.errors.length) error = ('partial: ' + r.errors.join('; ')).slice(0, 500); } catch (e) { ok = 0; error = String(e).slice(0, 500); }
  try { await env.DB.prepare('INSERT INTO ingest_runs (ran_at, ok, rows, error) VALUES (?,?,?,?)').bind(ranAt, ok, rows, error).run(); } catch { /* run log is best-effort */ }
}

const json = (d: unknown, ttl = 300) => new Response(JSON.stringify(d), {
  headers: { 'content-type': 'application/json', 'access-control-allow-origin': '*', 'cache-control': ttl ? `public, max-age=${ttl}` : 'no-store' } });

/** Optional user inputs from the query string. Bad values are ignored, never guessed. */
function userOpts(q: URLSearchParams): { budgetUsd?: number; needsCollateral?: boolean } {
  const b = Number(q.get('budget'));
  return { budgetUsd: Number.isFinite(b) && b > 0 ? b : undefined, needsCollateral: q.get('collateral') === '1' ? true : undefined };
}

export default {
  async scheduled(_e: ScheduledController, env: Env, ctx: ExecutionContext) { ctx.waitUntil(runIngest(env)); },
  async fetch(req: Request, env: Env): Promise<Response> {
    const { pathname } = new URL(req.url);
    if (pathname === '/api/issuer/ousg') {
      const feedUrl = new URL('https://raw.githubusercontent.com/aleksarriola-max/token-station/issuer-feed/ousg-feed.json');
      // Refresh GitHub Raw's branch cache at five-minute boundaries.
      feedUrl.searchParams.set('window', String(Math.floor(Date.now() / 300_000)));
      const upstream = await fetch(feedUrl.toString(),
        { cf: { cacheTtl: 60 }, headers: { Accept: 'application/json' } });
      if (!upstream.ok) return new Response('Issuer observation unavailable', { status: 503 });
      return json(await upstream.json(), 60);
    }
    if (pathname === '/api/verdicts') {
      const q = new URL(req.url).searchParams;
      const persona = q.get('persona') as Persona;
      if (!PERSONAS.includes(persona)) return new Response('persona must be one of ' + PERSONAS.join(', '), { status: 400 });
      const opts = userOpts(q);
      const [prods, facts, mets, twinRows] = await Promise.all([
        env.DB.prepare('SELECT id, name, issuer, symbols FROM products').all<{ id: string; name: string; issuer: string; symbols: string }>(),
        env.DB.prepare('SELECT product_id, field, value, scope, status, source_url, retrieved_at FROM facts WHERE superseded_at IS NULL').all<FactRow>(),
        env.DB.prepare(`SELECT m.product_id, m.metric, m.value, m.fetched_at FROM metrics m WHERE m.fetched_at = (SELECT max(fetched_at) FROM metrics WHERE product_id = m.product_id AND metric = m.metric)`).all<MetricRowDb>(),
        env.DB.prepare(`SELECT metric, value, is_net, as_of FROM twin_metrics t WHERE twin_id = 'sgov' AND as_of = (SELECT max(as_of) FROM twin_metrics WHERE twin_id = t.twin_id AND metric = t.metric)`).all<TwinMetricRow>(),
      ]);
      const twin = twinYieldFrom(twinRows.results);
      const now = new Date();
      const out = prods.results.map(p => {
        const { input, unconfirmed } = toProductInput(p.id, facts.results, mets.results, twin, now);
        const metrics = mets.results.filter(m => m.product_id === p.id).map(m => ({ metric: m.metric, value: m.value, asOf: m.fetched_at }));
        return { product: { id: p.id, name: p.name, issuer: p.issuer, symbols: JSON.parse(p.symbols) }, verdict: computeVerdict(input, { persona, ...opts }), unconfirmed, metrics };
      });
      return json(out);
    }
    if (pathname === '/api/product') {
      const q = new URL(req.url).searchParams;
      const id = q.get('id') ?? '';
      const persona = (q.get('persona') ?? 'us_retail') as Persona;
      if (!PERSONAS.includes(persona)) return new Response('bad persona', { status: 400 });
      const p = await env.DB.prepare('SELECT id, name, issuer, symbols FROM products WHERE id = ?').bind(id).first<{ id: string; name: string; issuer: string; symbols: string }>();
      if (!p) return new Response('unknown product', { status: 404 });
      const [facts, mets, twinRows] = await Promise.all([
        env.DB.prepare('SELECT product_id, field, value, unit, scope, status, source_url, retrieved_at FROM facts WHERE superseded_at IS NULL AND product_id = ?').bind(id).all<FactRow & { unit: string | null }>(),
        env.DB.prepare(`SELECT m.product_id, m.metric, m.value, m.source, m.source_url, m.fetched_at FROM metrics m WHERE m.product_id = ? AND m.fetched_at = (SELECT max(fetched_at) FROM metrics WHERE product_id = m.product_id AND metric = m.metric)`).bind(id).all<MetricRowDb & { source: string; source_url: string }>(),
        env.DB.prepare(`SELECT metric, value, is_net, source_url, as_of FROM twin_metrics t WHERE twin_id = 'sgov' AND as_of = (SELECT max(as_of) FROM twin_metrics WHERE twin_id = t.twin_id AND metric = t.metric)`).all<TwinMetricRow & { source_url: string }>(),
      ]);
      const { input, unconfirmed } = toProductInput(id, facts.results, mets.results, twinYieldFrom(twinRows.results), new Date());
      return json({
        product: { id: p.id, name: p.name, issuer: p.issuer, symbols: JSON.parse(p.symbols) },
        verdict: computeVerdict(input, { persona, ...userOpts(q) }),
        input, unconfirmed, facts: facts.results, metrics: mets.results, twin: twinRows.results,
      });
    }
    if (pathname === '/api/compare') {
      const cq = new URL(req.url).searchParams;
      const persona = (cq.get('persona') ?? 'us_retail') as Persona;
      if (!PERSONAS.includes(persona)) return new Response('bad persona', { status: 400 });
      const [prods, facts, mets, twinRows] = await Promise.all([
        env.DB.prepare('SELECT id, name, issuer, symbols FROM products').all<{ id: string; name: string; issuer: string; symbols: string }>(),
        env.DB.prepare('SELECT product_id, field, value, unit, scope, status, source_url, retrieved_at FROM facts WHERE superseded_at IS NULL').all<FactRow & { unit: string | null }>(),
        env.DB.prepare(`SELECT m.product_id, m.metric, m.value, m.source, m.source_url, m.fetched_at FROM metrics m WHERE m.fetched_at = (SELECT max(fetched_at) FROM metrics WHERE product_id = m.product_id AND metric = m.metric)`).all<MetricRowDb & { source: string; source_url: string }>(),
        env.DB.prepare(`SELECT metric, value, is_net, source_url, as_of FROM twin_metrics t WHERE twin_id = 'sgov' AND as_of = (SELECT max(as_of) FROM twin_metrics WHERE twin_id = t.twin_id AND metric = t.metric)`).all<TwinMetricRow & { source_url: string }>(),
      ]);
      const twin = twinYieldFrom(twinRows.results);
      const items = prods.results.map(p => {
        const pf = facts.results.filter(f => f.product_id === p.id);
        const { input } = toProductInput(p.id, pf, mets.results, twin, new Date());
        return { product: { id: p.id, name: p.name, issuer: p.issuer, symbols: JSON.parse(p.symbols) },
          verdict: computeVerdict(input, { persona, ...userOpts(cq) }), facts: pf, metrics: mets.results.filter(m => m.product_id === p.id) };
      });
      return json({ twin: twinRows.results, items });
    }
    if (pathname === '/api/health') {
      const one = async <T,>(sql: string): Promise<T | null> => { try { return await env.DB.prepare(sql).first<T>(); } catch { return null; } };
      const [lastRun, m, f, n, sd, sh, st] = await Promise.all([
        one<{ ran_at: string; ok: number; rows: number; error: string | null }>('SELECT ran_at, ok, rows, error FROM ingest_runs ORDER BY id DESC LIMIT 1'),
        one<{ t: string | null }>('SELECT max(fetched_at) AS t FROM metrics'),
        one<{ t: string | null }>('SELECT max(retrieved_at) AS t FROM facts WHERE superseded_at IS NULL'),
        one<{ n: number }>('SELECT count(*) AS n FROM facts WHERE superseded_at IS NULL'),
        one<{ t: string | null }>("SELECT max(fetched_at) AS t FROM metrics WHERE metric IN ('aum_usd','apy_defillama')"),
        one<{ t: string | null }>("SELECT max(fetched_at) AS t FROM metrics WHERE metric = 'holders_ethereum'"),
        one<{ t: string | null }>("SELECT max(as_of) AS t FROM twin_metrics WHERE metric = 'tbill_1m_cmt_pct'"),
      ]);
      return json({ lastRun, latestMetricAt: m?.t ?? null, latestFactAt: f?.t ?? null, currentFacts: n?.n ?? 0,
        sources: { defillama: sd?.t ?? null, holders: sh?.t ?? null, treasury: st?.t ?? null } }, 0);
    }
    if (pathname === '/api/history') {
      const q = new URL(req.url).searchParams;
      const metric = q.get('metric') ?? '';
      if (!['aum_usd', 'apy_defillama', 'holders_ethereum', 'holders'].includes(metric)) return new Response('bad metric', { status: 400 });
      const { results } = await env.DB.prepare('SELECT value, fetched_at AS t FROM metrics WHERE product_id = ? AND metric = ? ORDER BY fetched_at DESC LIMIT 400').bind(q.get('product') ?? '', metric).all<{ value: number; t: string }>();
      return json(results.reverse());
    }
    if (pathname === '/api/changes.rss') {
      const { results } = await env.DB.prepare('SELECT id, product_id, field, old_value, new_value, source_url, changed_at FROM changes ORDER BY changed_at DESC, id DESC LIMIT 50').all<ChangeRow>();
      return new Response(changesRss(results, new URL(req.url).origin), { headers: { 'content-type': 'application/rss+xml; charset=utf-8', 'cache-control': 'public, max-age=300' } });
    }
    if (pathname === '/api/changes') {
      const { results } = await env.DB.prepare('SELECT product_id, field, old_value, new_value, source_url, changed_at FROM changes ORDER BY changed_at DESC, id DESC LIMIT 200').all();
      return json(results);
    }
    if (pathname === '/api/products') {
      const { results } = await env.DB.prepare('SELECT id, name, issuer, symbols FROM products').all();
      return json(results);
    }
    if (pathname === '/api/facts') {
      const { results } = await env.DB.prepare('SELECT product_id, field, value, unit, scope, status, source_url, retrieved_at FROM facts WHERE superseded_at IS NULL').all();
      return json(results);
    }
    if (pathname === '/api/metrics') {
      const { results } = await env.DB.prepare(
        `SELECT m.product_id, m.metric, m.value, m.source, m.source_url, m.fetched_at FROM metrics m
         WHERE m.fetched_at = (SELECT max(fetched_at) FROM metrics WHERE product_id = m.product_id AND metric = m.metric)`).all();
      return json(results);
    }
    return new Response('Educational tool. Not investment advice. Yields move with rates; nothing here is guaranteed.', { status: 404 });
  },
};
