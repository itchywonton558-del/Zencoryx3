/* Zencoryx3 Kalshi DEMO relay router.
 *
 * GET /api/demo?action=health
 * GET /api/demo?action=execute[&dry_run=1]          gated XVENUE_ML_v1 engine (not steerable)
 * GET /api/demo?action=balance|positions|orders|fills|settlements   (auth: x-relay-token or ?token=)
 * GET /api/demo?action=markets&series=KXNBAGAME&status=open         (public)
 * GET /api/demo?action=events&series=KXNFLGAME&limit=20             (public)
 * GET /api/demo?action=market|orderbook&ticker=...                  (public)
 *
 * Demo environment only. Official docs: https://docs.kalshi.com/getting_started/api_environments
 */
'use strict';
const { call, cors, tokenOk, configured, tradesEnabled, DEMO_BASE } = require('./_lib');
const { runExecute } = require('../execute');

const PUBLIC_ACTIONS = new Set(['markets', 'market', 'events', 'orderbook']);
const PRIVATE_ACTIONS = new Set(['balance', 'positions', 'orders', 'fills', 'settlements']);

module.exports = async (req, res) => {
  cors(req, res);
  if (req.method === 'OPTIONS') { res.status(204).end(); return; }
  if (req.method !== 'GET') { res.status(405).json({ error: 'GET only' }); return; }
  const action = String((req.query && req.query.action) || 'health');

  if (action === 'health') {
    res.status(200).json({
      ok: true, service: 'zencoryx3-kalshi-demo-relay', environment: 'demo',
      base_url: DEMO_BASE, key_configured: configured(), trades_enabled: tradesEnabled(),
      strategy: 'XVENUE_ML_v1',
      preregistration: 'strategies/demo_lab/xvenue_ml_v1.json sha256:5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1',
      time: new Date().toISOString(),
      docs: 'https://docs.kalshi.com/getting_started/api_environments',
    });
    return;
  }

  try {
    if (PUBLIC_ACTIONS.has(action)) {
      if (action === 'markets') {
        const series = String(req.query.series || '').replace(/[^A-Z0-9_-]/gi, '');
        const status = String(req.query.status || 'open').replace(/[^a-z]/g, '');
        const limit = Math.min(Number(req.query.limit || 100) || 100, 200);
        const q = `/markets?limit=${limit}&status=${status}` + (series ? `&series_ticker=${series}` : '');
        const out = await call('GET', q, undefined, { auth: false });
        res.status(out.status).json(out.json || { error: 'upstream', text: out.text });
        return;
      }
      if (action === 'events') {
        const series = String(req.query.series || 'KXNBAGAME').replace(/[^A-Z0-9_-]/gi, '');
        const status = String(req.query.status || 'open').replace(/[^a-z]/g, '');
        const limit = Math.min(Number(req.query.limit || 20) || 20, 200);
        const nested = String(req.query.nested || '') === '1' ? '&with_nested_markets=true' : '';
        const out = await call('GET', `/events?series_ticker=${series}&status=${status}${nested}&limit=${limit}`, undefined, { auth: false });
        res.status(out.status).json(out.json || { error: 'upstream', text: out.text });
        return;
      }
      if (action === 'market' || action === 'orderbook') {
        const ticker = String(req.query.ticker || '').replace(/[^A-Za-z0-9._~-]/g, '');
        if (!ticker) { res.status(400).json({ error: 'ticker required' }); return; }
        const path = action === 'market' ? `/markets/${ticker}` : `/markets/${ticker}/orderbook`;
        const out = await call('GET', path, undefined, { auth: false });
        res.status(out.status).json(out.json || { error: 'upstream', text: out.text });
        return;
      }
    }

    if (action === 'execute') {
      // Capped, pre-registered demo execution. Caller cannot steer ticker/side/size.
      const dryRun = String((req.query && req.query.dry_run) || '') === '1'
        || String((req.query && req.query.mode) || '') === 'dry';
      const result = await runExecute({ dryRun });
      res.status(200).json(result);
      return;
    }

    if (PRIVATE_ACTIONS.has(action)) {
      if (!configured()) { res.status(503).json({ error: 'relay_not_configured', detail: 'Set KALSHI_KEY_ID and KALSHI_PRIVATE_KEY in Vercel env vars' }); return; }
      if (!tokenOk(req)) { res.status(401).json({ error: 'relay_token_required', hint: 'x-relay-token header or ?token=' }); return; }
      const limit = Math.min(Number((req.query && req.query.limit) || 50) || 50, 200);
      const path = action === 'balance' ? '/portfolio/balance'
        : action === 'positions' ? '/portfolio/positions'
        : action === 'fills' ? `/portfolio/fills?limit=${limit}`
        : action === 'settlements' ? `/portfolio/settlements?limit=${limit}`
        : `/portfolio/orders?limit=${limit}`;
      const out = await call('GET', path);
      res.status(out.status).json({ upstream_status: out.status, action, data: out.json || out.text });
      return;
    }

    res.status(400).json({ error: 'unknown action', allowed: ['health', 'execute', ...PUBLIC_ACTIONS, ...PRIVATE_ACTIONS] });
  } catch (e) {
    res.status(502).json({ error: 'upstream_unavailable', detail: String(e && e.message ? e.message : e) });
  }
};
