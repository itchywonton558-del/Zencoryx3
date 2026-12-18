'use strict';
/* E6-2 hardening regression tests (arena/e6a93597, 2026-12-18).
 *
 * Covers the four remediation requests logged by arena-416b549b's audit:
 *   A. execute route: POST-only, token enforced when configured, query-string
 *      tokens rejected, dry by default (explicit {"dry_run":false} for live);
 *   B. orders gate: fail closed on non-200 + cursor pagination (dedup set
 *      must be complete before any submit);
 *   C. position cap: current PLUS proposed exposure must fit the cap;
 *   D. NO-side sizing: depth comes from yes_bid_size_fp, not yes_ask_size_fp;
 * plus the GTC finding: submitted orders use immediate_or_cancel.
 * Run: node --test relay/tests/*.test.js   (no network required) */
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');

const dkPath = require.resolve('../api/dk.js');
const realDk = require(dkPath);

// fetchDkMoneyline performs live reader-proxy fetches; engine.test.js proves
// the parsers, so here the DK leg is stubbed AFTER loading the real module
// (engine destructures at require time — mutate the cache before loading it).
const DK_STUB = {
  away_ml: '+400',
  home_ml: '-500',
  layout: 'stub_v1',
  source_url: 'https://example.invalid/dk',
  attempts: 1,
};
require.cache[dkPath].exports = { ...realDk, fetchDkMoneyline: async () => ({ ...DK_STUB }) };

const engine = require('../execute.js');
const demo = require('../api/demo.js');

const EVENT = 'KXNCAAFGAME-26DEC18CONNFAU'; // real row in relay/api/dk_event_map.json
const NOW = Date.parse('2026-12-18T18:00:00Z');
const OCC = '2026-12-18T22:00:00Z'; // > NOW + 120s pre-game buffer

const SAVE = { ...process.env };
function setEnv(patch) {
  for (const [k, v] of Object.entries(patch)) process.env[k] = v;
}
function restoreEnv() {
  for (const k of Object.keys(process.env)) delete process.env[k];
  Object.assign(process.env, SAVE);
}

// Valid Ed25519 key so signHeaders() can run without touching the network.
const { publicKey: _pub, privateKey } = crypto.generateKeyPairSync('ed25519');
const KEY_PEM = privateKey.export({ type: 'pkcs8', format: 'pem' });
const TRADES_ENV = { KALSHI_KEY_ID: 'test-key-id', KALSHI_PRIVATE_KEY: KEY_PEM, ENABLE_DEMO_TRADES: '1' };

function jsonResponse(status, obj) {
  return { status, text: async () => JSON.stringify(obj) };
}

/** Build a fetchImpl that serves the signed-read endpoints from `state`.
 *  state = { balance, positionsPages, ordersPages, onOrder } — each *Pages is
 *  an array of page objects; cursor flow is exercised automatically. */
function mockFetch(state) {
  const calls = [];
  return {
    calls,
    impl: async (url, init) => {
      const u = new URL(url);
      const method = (init && init.method) || 'GET';
      calls.push({ method, path: u.pathname + u.search });
      if (u.pathname.endsWith('/portfolio/balance')) {
        return jsonResponse(200, { available_balance: state.balance ?? 5000 });
      }
      if (u.pathname.endsWith('/portfolio/positions')) {
        const cursor = u.searchParams.get('cursor') || '';
        const idx = cursor ? Number(cursor) : 0;
        const pages = state.positionsPages || [{ positions: [] }];
        return jsonResponse(200, pages[idx]);
      }
      if (u.pathname.endsWith('/portfolio/orders')) {
        const cursor = u.searchParams.get('cursor') || '';
        const idx = cursor ? Number(cursor) : 0;
        const pages = state.ordersPages || [{ orders: [] }];
        return jsonResponse(200, pages[idx]);
      }
      if (u.pathname.endsWith('/portfolio/events/orders') && method === 'POST') {
        if (state.onOrder) state.onOrder(JSON.parse(init.body));
        return jsonResponse(201, { order: { client_order_id: 'x' } });
      }
      if (u.pathname.endsWith('/events')) {
        // Only the mapped event exists in the universe for these tests.
        const series = u.searchParams.get('series_ticker') || '';
        const ev = series === 'KXNCAAFGAME'
          ? [{ event_ticker: EVENT, occurrence_datetime: OCC, markets: marketsFor('CONN', 'FAU') }]
          : [];
        return jsonResponse(200, { events: ev });
      }
      return jsonResponse(404, { error: 'unmocked ' + u.pathname });
    },
  };
}

function market(ticker, { yesAsk, yesBid, yesAskSize, yesBidSize }) {
  return {
    ticker,
    status: 'active',
    occurrence_datetime: OCC,
    yes_ask_dollars: yesAsk.toFixed(4),
    yes_bid_dollars: yesBid.toFixed(4),
    no_ask_dollars: (1 - yesBid).toFixed(4),
    no_bid_dollars: (1 - yesAsk).toFixed(4),
    yes_ask_size_fp: String(yesAskSize),
    yes_bid_size_fp: String(yesBidSize),
  };
}
function marketsFor(away, home) {
  // p_away ≈ 0.194 from (+400, -500) de-vig; book near 0.60 for the away side.
  return [
    market(`${EVENT}-${away}`, { yesAsk: 0.6, yesBid: 0.58, yesAskSize: 1000, yesBidSize: 1000 }),
    market(`${EVENT}-${home}`, { yesAsk: 0.9, yesBid: 0.88, yesAskSize: 1000, yesBidSize: 1000 }),
  ];
}

before(() => { setEnv(TRADES_ENV); });
after(() => { restoreEnv(); });

// ---------- D. NO-side depth (wrong side of the book) ----------

test('NO sizing reads yes_bid_size_fp: shallow YES-bid depth blocks the NO candidate', () => {
  const markets = marketsFor('CONN', 'FAU');
  markets[0] = market(`${EVENT}-CONN`, { yesAsk: 0.6, yesBid: 0.58, yesAskSize: 1000, yesBidSize: 5 });
  const out = engine.evaluateCandidates({
    event: { event_ticker: EVENT, occurrence_datetime: OCC },
    row: { away: 'CONN', home: 'FAU' },
    dk: { away_ml: '+400', home_ml: '-500', layout: 'stub_v1', source_url: 'x' },
    markets,
    now: NOW,
  });
  const no = out.candidates.filter((c) => c.kind === 'NO' && c.team === 'CONN');
  assert.equal(no.length, 0, 'NO must not be sized off the (huge) yes_ask depth');
  assert.ok(out.notes.some((n) => n.startsWith('size_no:CONN')), 'expected size_no refusal note');
});

test('NO sizing fires with size bounded by yes_bid_size_fp when depth is real', () => {
  const markets = marketsFor('CONN', 'FAU');
  markets[0] = market(`${EVENT}-CONN`, { yesAsk: 0.6, yesBid: 0.58, yesAskSize: 1000, yesBidSize: 12 });
  const out = engine.evaluateCandidates({
    event: { event_ticker: EVENT, occurrence_datetime: OCC },
    row: { away: 'CONN', home: 'FAU' },
    dk: { away_ml: '+400', home_ml: '-500', layout: 'stub_v1', source_url: 'x' },
    markets,
    now: NOW,
  });
  const no = out.candidates.find((c) => c.kind === 'NO' && c.team === 'CONN');
  assert.ok(no, 'NO candidate expected when bid depth clears min_book');
  // sizeFor(0.42, 12) = min(10, floor(10/0.42)=23, 12) -> 10; never above depth.
  assert.ok(no.size <= 12, `size ${no.size} must not exceed yes-bid depth`);
});

test('YES sizing still reads yes_ask_size_fp (regression: shallow ask depth blocks YES)', () => {
  const markets = [
    market(`${EVENT}-CONN`, { yesAsk: 0.6, yesBid: 0.58, yesAskSize: 4, yesBidSize: 1000 }),
    market(`${EVENT}-FAU`, { yesAsk: 0.9, yesBid: 0.88, yesAskSize: 1000, yesBidSize: 1000 }),
  ];
  const out = engine.evaluateCandidates({
    event: { event_ticker: EVENT, occurrence_datetime: OCC },
    row: { away: 'CONN', home: 'FAU' },
    dk: { away_ml: '-300', home_ml: '+250', layout: 'stub_v1', source_url: 'x' },
    markets,
    now: NOW,
  });
  assert.equal(out.candidates.filter((c) => c.kind === 'YES').length, 0);
  assert.ok(out.notes.some((n) => n.startsWith('size_yes:CONN')));
});

// ---------- B. orders gate: fail closed + pagination ----------

test('fetchAllPages merges cursor pages', async () => {
  const mf = mockFetch({
    positionsPages: [
      { positions: [{ position: { open_count: 2 }, cursor: 'ignored' }], cursor: '1' },
      { positions: [{ position: { open_count: 3 } }] },
    ],
  });
  const res = await engine.fetchAllPages('/portfolio/positions', 'positions', { fetchImpl: mf.impl });
  assert.equal(res.ok, true);
  assert.equal(res.pages, 2);
  assert.equal(res.items.length, 2);
  const open = res.items.reduce((s, p) => s + Number(p.position.open_count), 0);
  assert.equal(open, 5);
});

test('fetchAllPages fails closed on non-200', async () => {
  const mf = mockFetch({ ordersPages: [{ status: 500 }] });
  mf.impl = async () => jsonResponse(500, { error: 'upstream' });
  const res = await engine.fetchAllPages('/portfolio/orders', 'orders', { fetchImpl: mf.impl });
  assert.equal(res.ok, false);
  assert.equal(res.status, 500);
});

test('runExecute refuses the cycle when orders history is incomplete (no order POST)', async () => {
  const mf = mockFetch({});
  mf.impl = async (url, init) => {
    if (new URL(url).pathname.endsWith('/portfolio/orders')) return jsonResponse(500, { error: 'boom' });
    return mockFetch({}).impl(url, init);
  };
  const placed = [];
  const report = await engine.runExecute({ dryRun: false, now: NOW, fetchImpl: mf.impl });
  // balance/positions succeed, orders 500 -> fail closed before any submit
  assert.equal(report.ok, true);
  assert.ok(report.refusals.some((r) => r.startsWith('orders_http:500')));
  assert.equal(report.gates.orders_http, 500);
  assert.equal(placed.length, 0);
  assert.equal(report.ordered, null);
  assert.ok(!mf.calls.some((c) => c.method === 'POST'), 'no POST may happen on a failed dedup read');
});

// ---------- C. position cap: current + proposed ----------

test('proposed order that would breach MAX_OPEN_CONTRACTS is refused', async () => {
  const mf = mockFetch({
    positionsPages: [{ positions: Array.from({ length: 29 }, () => ({ position: { open_count: 1 } })) }],
    ordersPages: [{ orders: [] }],
  });
  const report = await engine.runExecute({ dryRun: false, now: NOW, fetchImpl: mf.impl });
  assert.equal(report.ok, true);
  assert.ok(report.refusals.some((r) => r.startsWith('positions_cap_proposed:29+')),
    `expected proposed-cap refusal, got ${JSON.stringify(report.refusals)}`);
  assert.equal(report.ordered, null);
  assert.ok(!mf.calls.some((c) => c.method === 'POST'));
});

// ---------- A + GTC: route hardening and IOC submission ----------

test('runExecute submits an immediate_or_cancel marketable limit when all gates pass', async () => {
  let orderBody = null;
  const mf = mockFetch({ onOrder: (b) => { orderBody = b; }, ordersPages: [{ orders: [] }] });
  const report = await engine.runExecute({ dryRun: false, now: NOW, fetchImpl: mf.impl });
  assert.equal(report.ok, true, JSON.stringify(report.refusals));
  assert.ok(orderBody, 'order must be placed');
  assert.equal(orderBody.time_in_force, 'immediate_or_cancel');
  assert.equal(orderBody.side, 'ask'); // NO buy = ask on the YES book
  assert.match(orderBody.client_order_id, /^xv1:KXNCAAFGAME-26DEC18CONNFAU:/);
  assert.equal(typeof orderBody.count, 'string');
  // dedup: a second cycle the same day must refuse as already ordered
  const mf2 = mockFetch({
    ordersPages: [{ orders: [{ client_order_id: orderBody.client_order_id }] }],
  });
  const report2 = await engine.runExecute({ dryRun: false, now: NOW, fetchImpl: mf2.impl });
  assert.ok(report2.refusals.some((r) => r.startsWith('already_ordered_today:')));
  assert.equal(report2.ordered, null);
});

function mockRes() {
  return {
    statusCode: null,
    body: null,
    status(c) { this.statusCode = c; return this; },
    json(o) { this.body = o; return this; },
    end() { return this; },
    setHeader() { return this; },
  };
}

test('execute over GET is refused (405) — state changes require POST', async () => {
  const res = mockRes();
  await demo({ method: 'GET', query: { action: 'execute' }, headers: {} }, res);
  assert.equal(res.statusCode, 405);
  assert.match(res.body.error, /POST/);
});

test('POST execute without a configured token runs dry-default and says so', async () => {
  delete process.env.RELAY_TOKEN;
  delete process.env.DEMO_RELAY_TOKEN;
  delete process.env.KALSHI_KEY_ID; // no credentials -> fast gate refusal, no network
  delete process.env.KALSHI_PRIVATE_KEY;
  delete process.env.ENABLE_DEMO_TRADES;
  const res = mockRes();
  await demo({ method: 'POST', query: { action: 'execute' }, headers: {}, body: {} }, res);
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.auth_mode, 'unauthenticated_token_unset');
  assert.equal(res.body.dry_run, true, 'default must be dry until first verified cycle');
  assert.ok(res.body.refusals.includes('gate_trades_or_credentials'));
});

test('POST execute with RELAY_TOKEN configured requires the header (401)', async () => {
  // Credentials are removed so an accepted call hits the fast
  // gate_trades_or_credentials refusal instead of any network — the test stays
  // hermetic while still proving token enforcement.
  setEnv({ RELAY_TOKEN: 'unit-test-relay-token' });
  delete process.env.KALSHI_KEY_ID;
  delete process.env.KALSHI_PRIVATE_KEY;
  delete process.env.ENABLE_DEMO_TRADES;

  const res = mockRes();
  await demo({ method: 'POST', query: { action: 'execute' }, headers: {}, body: { dry_run: false } }, res);
  assert.equal(res.statusCode, 401);
  assert.equal(res.body.error, 'relay_token_required');

  const res2 = mockRes();
  await demo({
    method: 'POST', query: { action: 'execute' },
    headers: { 'x-relay-token': 'unit-test-relay-token' },
    body: { dry_run: false, max: 1 },
  }, res2);
  assert.equal(res2.statusCode, 200, JSON.stringify(res2.body));
  assert.equal(res2.body.auth_mode, 'token');
  assert.ok(res2.body.refusals.includes('gate_trades_or_credentials'));
});

test('query-string tokens are rejected even when the value is correct', async () => {
  setEnv({ ...TRADES_ENV, RELAY_TOKEN: 'unit-test-relay-token' });
  const res = mockRes();
  await demo({
    method: 'GET',
    query: { action: 'balance', token: 'unit-test-relay-token' },
    headers: {},
  }, res);
  assert.equal(res.statusCode, 401, '?token= must no longer authenticate');
});
