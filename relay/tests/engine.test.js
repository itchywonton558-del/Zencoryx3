'use strict';
/* Unit tests for the XVENUE_ML_v1 engine — pure functions + mocked network.
 * Run: node --test relay/tests/   (no network required) */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');

const dk = require('../api/dk.js');
const engine = require('../execute.js');

const FIXTURE_RENDERED = [
  '[Tomorrow 7:10 PM ...] DAL PHI o223.5+229 -7.5\u2212280](https://sportsbook.draftkings.com/event/dal-mavericks-%40-phi-76ers/35200572)',
  '## Game\n\nSpread\n\nTotal\n\nMoneyline\n\nDAL Mavericks\n\nat\n\nPHI 76ers\n\n+7.5\n\n\u2212110\n\nO 223.5\n\n\u2212110+229\n\n-7.5\n\n\u2212110\n\nU 223.5\n\n\u2212110\u2212280',
].join('\n');

test('deVig sums to 1 and matches fixture', () => {
  const r = dk.deVig('+229', '-280');
  assert.ok(Math.abs(r.away + r.home - 1) < 1e-12);
  assert.ok(Math.abs(r.away - 0.29203811865969875) < 1e-9);
  assert.ok(r.vig > 0.03 && r.vig < 0.05);
});

test('toDecimal rejects non-American values', () => {
  assert.equal(dk.toDecimal('+229'), 3.29);
  assert.equal(dk.toDecimal('-280'), 1 + 100 / 280);
  assert.equal(dk.toDecimal('+50'), null);
  assert.equal(dk.toDecimal('junk'), null);
});

test('parseGameLines extracts moneyline from observed NBA layout', () => {
  const r = dk.parseGameLines(FIXTURE_RENDERED, 'DAL Mavericks', 'PHI 76ers');
  assert.deepEqual(r, { away_ml: '+229', home_ml: '-280', layout: 'full_table_v1' });
});

test('parseGameLines fails closed on empty NFL layout', () => {
  const empty = 'Spread\n\nTotal\n\nMoneyline\n\nSF 49ers\n\nat\n\nLA Chargers\n\nSpread Alternate\n\nTotal Alternate';
  assert.equal(dk.parseGameLines(empty, 'SF 49ers', 'LA Chargers'), null);
});

test('parseGameLines fails closed when anchors are missing', () => {
  assert.equal(dk.parseGameLines(FIXTURE_RENDERED, 'DAL Mavericks', 'LA Chargers'), null);
  assert.equal(dk.parseGameLines('no moneyline here', 'a', 'b'), null);
});

test('parseCompactRow anchors on the event url', () => {
  const r = dk.parseCompactRow(FIXTURE_RENDERED, 'dal-mavericks-%40-phi-76ers', '35200572');
  assert.deepEqual(r, { away_ml: '+229', home_ml: '-280', layout: 'compact_row_v1' });
  // A different event id on the same page must not match.
  assert.equal(dk.parseCompactRow(FIXTURE_RENDERED, 'dal-mavericks-%40-phi-76ers', '99999999'), null);
});

test('fee model matches official schedule shape (max ~2c/contract at 0.50)', () => {
  // https://kalshi.com/docs/kalshi-fee-schedule.pdf: fee = round_up(0.07*C*P*(1-P))
  assert.equal(Math.ceil(0.07 * 10 * 0.5 * 0.5 * 100) / 100, 0.18);
  assert.ok(engine.takerFeePerContract(0.5) <= 0.0176);
  assert.ok(engine.takerFeePerContract(0.15) < 0.01);
});

test('sizeFor respects all three caps', () => {
  assert.equal(engine.sizeFor(0.16, 386.5), 10);           // usd allows62, size huge -> max10
  assert.equal(engine.sizeFor(0.95, 4), 4);                // size binds
  assert.equal(engine.sizeFor(0.99, 100), 10);             // $10 / .99 =10
  assert.equal(engine.sizeFor(0.5, 100, 10, 10), 10);
});

test('orderId is deterministic and namespaced', () => {
  const id = engine.orderId('XVENUE_ML_v1', 'KXNFLGAME-26DEC19SEAPHI', 'SEA', 'YES', '2026-12-17');
  assert.equal(id, 'xv1:KXNFLGAME-26DEC19SEAPHI:SEA:YES:2026-12-17');
});

test('evaluateCandidates: qualifies a clear YES edge and ignores in-play', () => {
  const now = Date.parse('2026-12-17T04:00:00Z');
  const event = {
    event_ticker: 'KXNBAGAME-26DEC18TEST',
    occurrence_datetime: '2026-12-19T01:00:00Z',
    markets: [
      { ticker: 'KXNBAGAME-26DEC18TEST-AAA', status: 'active', yes_ask_dollars: '0.3000', yes_ask_size_fp: '100.00', no_ask_dollars: '0.7200', occurrence_datetime: '2026-12-19T01:00:00Z' },
      { ticker: 'KXNBAGAME-26DEC18TEST-BBB', status: 'active', yes_ask_dollars: '0.7400', yes_ask_size_fp: '100.00', no_ask_dollars: '0.2800', occurrence_datetime: '2026-12-19T01:00:00Z' },
    ],
  };
  const row = { away: 'AAA', home: 'BBB' };
  // DK says AAA ~50% (even) but Kalshi asks 0.30 for AAA YES -> edge ~0.19
  const dkp = { away_ml: '+100', home_ml: '+100', source_url: 'u', layout: 'full_table_v1' };
  const ev = engine.evaluateCandidates({ event, row, dk: dkp, markets: event.markets, now });
  assert.ok(ev.candidates.some((c) => c.kind === 'YES' && c.team === 'AAA' && c.edge_net >= 0.19 - 0.01));

  // In-play: occurrence in the past -> no candidates
  const live = { ...event, occurrence_datetime: '2026-12-17T03:00:00Z' };
  const ev2 = engine.evaluateCandidates({ event: live, row, dk: dkp, markets: event.markets, now });
  assert.equal(ev2.candidates.length, 0);
  assert.ok(ev2.notes.includes('in_play_or_started'));
});

test('runExecute fails closed without credentials (no network touched)', async () => {
  delete process.env.KALSHI_KEY_ID;
  delete process.env.KALSHI_PRIVATE_KEY;
  delete process.env.ENABLE_DEMO_TRADES;
  const called = [];
  const fetchImpl = async (u) => { called.push(String(u)); throw new Error('network must not be used'); };
  const r = await engine.runExecute({ fetchImpl });
  assert.equal(r.ok, false);
  assert.equal(r.gates.trades_enabled, false);
  assert.equal(r.gates.credentials_configured, false);
  assert.ok(r.refusals.includes('gate_trades_or_credentials'));
  assert.equal(called.length, 0);
});
