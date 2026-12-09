import { parsePools, POOLS_URL, type Pool } from './ingest';

export interface Env { DB: D1Database }

async function ingest(env: Env): Promise<number> {
  const res = await fetch(POOLS_URL);
  if (!res.ok) throw new Error(`DefiLlama ${res.status}`);
  const pools = ((await res.json()) as { data: Pool[] }).data;
  const rows = parsePools(pools, new Date().toISOString());
  if (rows.length === 0) throw new Error('no rows parsed; refusing to write');
  await env.DB.batch(rows.map(r =>
    env.DB.prepare('INSERT OR IGNORE INTO metrics (product_id, metric, value, source, source_url, fetched_at) VALUES (?,?,?,?,?,?)')
      .bind(r.product_id, r.metric, r.value, r.source, r.source_url, r.fetched_at)));
  return rows.length;
}

const json = (d: unknown) => new Response(JSON.stringify(d), {
  headers: { 'content-type': 'application/json', 'access-control-allow-origin': '*', 'cache-control': 'public, max-age=300' } });

export default {
  async scheduled(_e: ScheduledController, env: Env, ctx: ExecutionContext) { ctx.waitUntil(ingest(env)); },
  async fetch(req: Request, env: Env): Promise<Response> {
    const { pathname } = new URL(req.url);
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
