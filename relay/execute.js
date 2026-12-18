/* XVENUE_ML_v1 — gated cross-venue demo execution engine (Zencoryx3).
 *
 * Pre-registration: strategies/demo_lab/xvenue_ml_v1.json (frozen 2026-12-17,
 * sha256 5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1).
 * The caller cannot steer ticker/side/size: the engine evaluates the frozen
 * signal against live prices and applies hard caps server-side.
 *
 * Fee model (official): https://kalshi.com/docs/kalshi-fee-schedule.pdf
 *   taker fee = round_up(M * 0.07 * C * P * (1-P)), M = 1 for game series.
 * Sources: Kalshi demo REST (live), DraftKings event pages via reader proxy.
 */
'use strict';
const { call, configured, tradesEnabled, env } = require('./api/_lib');
const { deVig, fetchDkMoneyline } = require('./api/dk');

const STRATEGY_ID = 'XVENUE_ML_v1';
const PREREG = 'strategies/demo_lab/xvenue_ml_v1.json @ sha256:5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1';
const NET_THRESHOLD = 0.05;      // prereg: net edge after fees
const MAX_ORDER_USD = 10.0;      // prereg
const MAX_CONTRACTS = 10;        // prereg
const MAX_OPEN_CONTRACTS = 30;   // prereg account-level cap for this strategy
const MIN_BOOK = 10;             // prereg min_book_size
const PRICE_BAND = [0.05, 0.95];
const PREGAME_BUFFER_S = 120;
const MAX_DK_FETCHES_PER_CYCLE = 4;

function takerFeePerContract(p) {
  // Unrounded per-contract fee; the 0.05 threshold absorbs cent rounding.
  return 0.07 * p * (1 - p);
}

function ceilCents(x) { return Math.ceil(Math.round(x * 10000) / 100) / 100; }

function sizeFor(price, askSize, maxUsd = MAX_ORDER_USD, maxC = MAX_CONTRACTS) {
  const byUsd = Math.floor(maxUsd / price);
  const bySize = Math.floor(Number(askSize) || 0);
  return Math.min(maxC, byUsd, bySize);
}

function feeForOrder(c, p) { return ceilCents(0.07 * c * p * (1 - p)); }

function orderId(strategy, eventTicker, team, side, day) {
  return `${strategy === STRATEGY_ID ? 'xv1' : 'xv'}:${eventTicker}:${team}:${side}:${day}`;
}

function marketForTeam(eventTicker, team, markets) {
  return (markets || []).find((m) => m.ticker === `${eventTicker}-${team}`) || null;
}

/** Fetch every page of a list endpoint; fail closed on any non-200 or truncation.
 *  Cursor contract verified in-repo: responses carry `cursor`, requests take
 *  `cursor=` (tests/test_kalshi_client.py, tests/test_kalshi_live.py). */
async function fetchAllPages(basePath, key, { fetchImpl, maxPages = 5 } = {}) {
  const items = [];
  let cursor = '';
  let status = 0;
  for (let page = 0; page < maxPages; page++) {
    const q = `${basePath}${basePath.includes('?') ? '&' : '?'}limit=200`
      + (cursor ? `&cursor=${encodeURIComponent(cursor)}` : '');
    const r = await call('GET', q, undefined, { fetchImpl });
    status = r.status;
    if (r.status !== 200) return { ok: false, status, items, pages: page + 1 };
    const batch = (r.json && r.json[key]) || [];
    items.push(...batch);
    cursor = (r.json && r.json.cursor) || '';
    if (!cursor) return { ok: true, status, items, pages: page + 1 };
  }
  return { ok: false, status, items, pages: maxPages, truncated: true };
}

function evaluateCandidates({ event, row, dk, markets, now }) {
  const out = { event_ticker: event.event_ticker, candidates: [], notes: [] };
  const occ = Date.parse(event.occurrence_datetime || (markets[0] && markets[0].occurrence_datetime) || 0);
  if (!(occ > now + PREGAME_BUFFER_S * 1000)) {
    out.notes.push('in_play_or_started');
    return out;
  }
  const pm = deVig(dk.away_ml, dk.home_ml);
  if (!pm) { out.notes.push('devig_failed'); return out; }
  out.devig = pm;
  out.dk = { away_ml: dk.away_ml, home_ml: dk.home_ml, source_url: dk.source_url, layout: dk.layout };

  for (const side of ['away', 'home']) {
    const team = side === 'away' ? row.away : row.home;
    const m = marketForTeam(event.event_ticker, team, markets);
    if (!m || m.status !== 'active') { out.notes.push(`no_market:${team}`); continue; }
    const yesAsk = Number(m.yes_ask_dollars);
    const noAsk = Number(m.no_ask_dollars);
    const yesSize = Number(m.yes_ask_size_fp || 0);
    // NO-side depth: a NO buy at no_ask matches resting YES bids, so the
    // available size is yes_bid_size_fp (no_ask = 1 - yes_bid, verified on a
    // verbatim capture: data/demo_exec/capture_kxnbagame_2026-12-17T1553Z.json).
    // Audit 2026-12-18 (arena-416b549b): sizing NO off yes_ask_size_fp was
    // reading the wrong side of the book.
    const yesBidSize = Number(m.yes_bid_size_fp || 0);
    if (!(yesAsk >= PRICE_BAND[0] && yesAsk <= PRICE_BAND[1])) { out.notes.push(`band:${team}`); continue; }
    const p = pm[side];

    // YES buy at ask
    const edgeYes = p - yesAsk - takerFeePerContract(yesAsk);
    if (edgeYes >= NET_THRESHOLD) {
      const c = sizeFor(yesAsk, yesSize);
      if (c >= 1 && yesSize >= MIN_BOOK) {
        out.candidates.push({ kind: 'YES', team, ticker: m.ticker, price: yesAsk, size: c,
          p_dk: p, edge_net: Number(edgeYes.toFixed(4)), side: 'bid', limit: yesAsk });
      } else out.notes.push(`size_yes:${team}:${c}`);
    }
    // NO buy at no_ask (equivalent sell-YES at 1-no_ask)
    const edgeNo = (1 - p) - noAsk - takerFeePerContract(noAsk);
    if (edgeNo >= NET_THRESHOLD) {
      const c = sizeFor(noAsk, yesBidSize);
      if (c >= 1 && yesBidSize >= MIN_BOOK) {
        out.candidates.push({ kind: 'NO', team, ticker: m.ticker, price: noAsk, size: c,
          p_dk: p, edge_net: Number(edgeNo.toFixed(4)), side: 'ask', limit: Number((1 - noAsk).toFixed(4)) });
      } else out.notes.push(`size_no:${team}:${c}`);
    }
  }
  return out;
}

async function runExecute({ dryRun = false, fetchImpl, now = Date.now(), maxDkFetches = MAX_DK_FETCHES_PER_CYCLE } = {}) {
  const report = {
    ok: false, mode: 'kalshi-demo-signed', dry_run: Boolean(dryRun),
    executed_at: new Date(now).toISOString(),
    strategy: { id: STRATEGY_ID, preregistration: PREREG,
      demo_rule: 'net edge >= 0.05 after taker fee, <= 10 contracts, <= $10, pre-game only, one order per market per day' },
    gates: {}, candidates: [], refusals: [], dk: [], ordered: null,
  };

  report.gates.trades_enabled = tradesEnabled();
  report.gates.credentials_configured = configured();
  if (!report.gates.trades_enabled || !report.gates.credentials_configured) {
    report.refusals.push('gate_trades_or_credentials');
    return report;
  }

  // Signed reads: balance, positions, orders (idempotency). All list reads are
  // paginated and fail closed on any non-200 (audit 2026-12-18 arena-416b549b:
  // an incomplete dedup set or cap read must refuse the cycle, not pass it).
  const bal = await call('GET', '/portfolio/balance', undefined, { fetchImpl });
  report.gates.balance_http = bal.status;
  const balance = Number(bal.json && (bal.json.available_balance ?? bal.json.balance));
  report.gates.balance_ok = bal.status === 200 && Number.isFinite(balance) && balance >= MAX_ORDER_USD;
  if (!report.gates.balance_ok) report.refusals.push(`balance:${bal.status}:${Number.isFinite(balance) ? balance : 'na'}`);

  const posRes = await fetchAllPages('/portfolio/positions', 'positions', { fetchImpl });
  report.gates.positions_http = posRes.status;
  report.gates.positions_pages = posRes.pages;
  const openContracts = posRes.items.reduce((s, p) => s + Number(p.position?.open_count ?? p.open_count ?? 0), 0);
  report.gates.open_contracts = openContracts;
  report.gates.positions_cap_ok = posRes.ok && openContracts < MAX_OPEN_CONTRACTS;
  if (!report.gates.positions_cap_ok) report.refusals.push(`positions_cap:${posRes.ok ? openContracts : `http:${posRes.status}`}`);

  const ordRes = await fetchAllPages('/portfolio/orders', 'orders', { fetchImpl });
  report.gates.orders_http = ordRes.status;
  report.gates.orders_pages = ordRes.pages;
  if (!ordRes.ok) {
    // Fail closed: without the full order history the one-order-per-market
    // dedup set is incomplete, so no candidate may be evaluated for submission.
    report.refusals.push(`orders_http:${ordRes.status}${ordRes.truncated ? ':truncated' : ''}`);
    report.ok = true;
    return report;
  }
  const existingIds = new Set(ordRes.items.map((o) => o.client_order_id));

  // Universe from the public demo API.
  const map = require('./api/dk_event_map.json');
  const series = ['KXNBAGAME', 'KXNFLGAME', 'KXNCAAFGAME'];
  const eventsByTicker = {};
  for (const s of series) {
    const r = await call('GET', `/events?series_ticker=${s}&status=open&with_nested_markets=true&limit=100`, undefined, { auth: false, fetchImpl });
    for (const e of (r.json && r.json.events) || []) eventsByTicker[e.event_ticker] = e;
    report.gates[`universe_${s}`] = r.status;
  }

  // Soonest-first evaluation, bounded DK fetch count per cycle.
  const rows = map.rows
    .filter((r) => eventsByTicker[r.kalshi_event])
    .map((r) => ({ row: r, event: eventsByTicker[r.kalshi_event] }))
    .filter(({ event }) => {
      const occ = Date.parse(event.occurrence_datetime || event.markets?.[0]?.occurrence_datetime || 0);
      return occ > now + PREGAME_BUFFER_S * 1000;
    })
    .sort((a, b) => Date.parse(a.event.occurrence_datetime || a.event.markets?.[0]?.occurrence_datetime || 0)
      - Date.parse(b.event.occurrence_datetime || b.event.markets?.[0]?.occurrence_datetime || 0));

  let dkFetches = 0;
  const day = new Date(now).toISOString().slice(0, 10);
  for (const { row, event } of rows) {
    if (dkFetches >= maxDkFetches) break;
    const alreadyOrdered = [...existingIds].some((id) => typeof id === 'string' && id.startsWith(`xv1:${event.event_ticker}:`));
    if (alreadyOrdered) {
      report.refusals.push(`already_ordered_today:${event.event_ticker}`);
      continue;
    }
    dkFetches++;
    // NFL event pages systematically render without odds values (fixture
    // dk_nfl_render_failure; execute-dry 2026-12-17T1554Z parsed:false x3), so
    // skip straight to the observed league/week-page channel for NFL rows.
    const dk = await fetchDkMoneyline(
      { slug: row.dk_slug, eventId: row.dk_event_id, awayAnchor: row.dk_away_anchor,
        homeAnchor: row.dk_home_anchor, league: row.league, source: row.dk_source,
        // NCAAF event pages have systematically rendered without parseable
        // odds since 2026-12-17T1554Z (execute-dry attempts parsed:false x2-x3
        // every cycle) while the league/week page parses (week_page_v1 observed
        // 2026-12-18T02:22Z and 02:24Z). Same channel fix class as the NFL
        // skip above — signal, thresholds, universe and sizing are untouched.
        skipEventPage: row.league === 'NFL' || row.league === 'NCAAF' },
      { fetchImpl },
    );
    report.dk.push({ event: event.event_ticker, dk_event: row.dk_event_id,
      result: dk.null ? 'no_signal' : dk.layout, attempts: dk.attempts });
    if (dk.null) { report.refusals.push(`dk_render:${event.event_ticker}`); continue; }

    const ev = evaluateCandidates({ event, row, dk, markets: event.markets || [], now });
    report.candidates.push(ev);
  }

  // Choose the single best candidate (YES preferred on near-ties).
  const all = report.candidates.flatMap((c) => c.candidates.map((x) => ({ ...x, event_ticker: c.event_ticker })));
  all.sort((a, b) => (b.edge_net - a.edge_net) || (a.kind === 'YES' ? -1 : 1));
  const pick = all[0] || null;
  report.gates.signal_present = Boolean(pick);
  if (!pick) { report.refusals.push('no_qualifying_signal'); report.ok = true; return report; }
  if (!report.gates.balance_ok || !report.gates.positions_cap_ok) { report.ok = true; return report; }
  // Cap must hold for current PLUS proposed exposure (audit 2026-12-18:
  // testing only the current count let open=29 + size=10 reach 39 > 30).
  if (openContracts + pick.size > MAX_OPEN_CONTRACTS) {
    report.refusals.push(`positions_cap_proposed:${openContracts}+${pick.size}`);
    report.ok = true;
    return report;
  }

  const cid = orderId(STRATEGY_ID, pick.event_ticker, pick.team, pick.kind, day);
  const body = {
    ticker: pick.ticker,
    client_order_id: cid,
    side: pick.side,
    count: pick.size.toFixed(2),
    price: pick.limit.toFixed(4),
    // Marketable limit that must cross now: IOC fills what the book can take
    // and cancels the rest, so no order can rest into game time (audit
    // 2026-12-18 GTC finding). Enum verified in-repo against the v2 schema
    // tests (tests/test_kalshi_v2_schema.py, tests/test_kalshi_order_schema.py).
    time_in_force: 'immediate_or_cancel',
    self_trade_prevention_type: 'taker_at_cross',
    post_only: false,
    cancel_order_on_pause: false,
    reduce_only: false,
    subaccount: 0,
    exchange_index: 0,
  };
  report.ordered = { ...pick, client_order_id: cid, request: body };

  if (dryRun) { report.ok = true; report.mode = 'dry-run'; return report; }

  const placed = await call('POST', '/portfolio/events/orders', body, { fetchImpl });
  report.order_response = { status: placed.status, body: placed.json || placed.text };
  report.ok = placed.status === 201;
  if (!report.ok) report.refusals.push(`order_rejected:${placed.status}`);
  return report;
}

module.exports = { runExecute, takerFeePerContract, sizeFor, feeForOrder, orderId, evaluateCandidates, fetchAllPages, deVigExport: deVig };
