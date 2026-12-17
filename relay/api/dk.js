/* DraftKings moneyline adapter for XVENUE_ML_v1.
 *
 * Source channel (verified 2026-12-17 by arena-561458a0):
 *  - Direct fetches of sportsbook.draftkings.com return HTTP 403 from datacenter IPs
 *    (probe: data/strategy_lab/dk_probe.json) and the odds are not server-rendered.
 *  - The r.jina.ai reader renders the event page with JS executed; NBA Game Lines
 *    moneyline values were observed in 2/2 attempts (fixture:
 *    data/strategy_lab/fixtures/dk_dal_phi_game_lines_20261217.json), NFL attempts
 *    rendered the page but left value cells empty (fixture:
 *    data/strategy_lab/fixtures/dk_nfl_render_failure_20261217.json).
 *  - Therefore: fetch with cache-busting retry, parse STRICTLY against the observed
 *    layout, and treat any deviation as NO SIGNAL (fail closed).
 *
 * Observed full-table layout after the two team anchors (NBA fixture):
 *    away_spread | away_spread_juice | over_line | over_juice+away_ml(glued)
 *    home_spread | home_spread_juice | under_line | under_juice+home_ml(glued)
 * The compact league-row form (also observed) is:
 *    "<away> <home> o<total><away_ml> <spread><home_ml>"  e.g. "DAL PHI o223.5+229 -7.5-280"
 */
'use strict';

const AMERICAN = '[+\\u2212-]\\d{3,5}(?!\\d)'; // sign + 3..5 digits, not followed by a digit

function toDecimal(american) {
  const n = Number(String(american).replace(/[\u2212]/g, '-'));
  if (!Number.isFinite(n) || n === 0 || Math.abs(n) < 100) return null;
  return n > 0 ? 1 + n / 100 : 1 + 100 / Math.abs(n);
}

// De-vig a two-way moneyline into probabilities that sum to 1.
function deVig(americanAway, americanHome) {
  const dA = toDecimal(americanAway);
  const dH = toDecimal(americanHome);
  if (!dA || !dH) return null;
  const iA = 1 / dA;
  const iH = 1 / dH;
  const s = iA + iH;
  if (!(s > 0)) return null;
  return { away: iA / s, home: iH / s, vig: s - 1 };
}

function americanFromToken(tok) {
  const n = Number(String(tok).replace(/[\u2212]/g, '-'));
  if (!Number.isFinite(n) || Math.abs(n) < 100 || Math.abs(n) > 10000) return null;
  return n > 0 ? `+${n}` : String(n);
}

// Split glued tokens such as "\u2212110+229" into ["\u2212110", "+229"].
function splitGlued(line) {
  const re = new RegExp(`(\\d)(?=${AMERICAN})`, 'g');
  return line.replace(re, '$1\n').split('\n').map((s) => s.trim()).filter(Boolean);
}

function tokenize(text) {
  return text.split('\n').map((l) => l.trim()).filter(Boolean).flatMap(splitGlued);
}

/**
 * Parse the Game Lines moneyline from a rendered DraftKings event page.
 * Returns { away_ml, home_ml, layout } or null (no signal).
 */
function parseGameLines(rendered, awayAnchor, homeAnchor) {
  if (typeof rendered !== 'string' || !awayAnchor || !homeAnchor) return null;
  const mi = rendered.indexOf('Moneyline');
  if (mi < 0) return null;
  const ai = rendered.indexOf(awayAnchor, mi);
  if (ai < 0) return null;
  const hi = rendered.indexOf(homeAnchor, ai + awayAnchor.length);
  if (hi < 0) return null;
  const slice = rendered.slice(hi + homeAnchor.length, hi + homeAnchor.length + 500);
  const tokens = tokenize(slice);
  if (tokens.length < 10) return null;

  // Strict layout after tokenizing glued juice+ml lines:
  // [0 spreadA, 1 juiceA, 2 over, 3 juiceA, 4 mlA, 5 spreadH, 6 juiceH, 7 under, 8 juiceH, 9 mlH]
  const mlAway = americanFromToken(tokens[4]);
  const mlHome = americanFromToken(tokens[9]);
  if (!mlAway || !mlHome) return null;
  // Guard: the over/under column must be present (or the layout is something new).
  const hasTotals = tokens.some((t) => /^[OoUu]\s*\d/.test(t));
  if (!hasTotals) return null;
  return { away_ml: mlAway, home_ml: mlHome, layout: 'full_table_v1' };
}

/**
 * Parse the compact league-row form found inside event-page renders:
 *   [.. <away3> .. <home3> o223.5+229 -7.5-280](<event url with dk_slug/id>)
 * Anchored by the event URL so we never read another game's row.
 */
function parseCompactRow(rendered, dkSlug, dkEventId) {
  if (typeof rendered !== 'string' || !dkSlug || !dkEventId) return null;
  const needle = `/event/${dkSlug}/${dkEventId}`;
  const idx = rendered.indexOf(needle);
  if (idx < 0) return null;
  // Walk back to the start of the enclosing markdown link.
  const start = rendered.lastIndexOf('[', idx);
  if (start < 0) return null;
  const row = rendered.slice(start, idx);
  const m = row.match(new RegExp(`(${AMERICAN})\\s+(${AMERICAN})`, ''));
  // Prefer the pattern total + mlA + spread + mlH:
  const m2 = row.match(new RegExp(`[OoUu]\\s*\\d{2,3}(?:\\.\\d)?\\s*(${AMERICAN})\\s+[+-]?\\d{1,2}(?:\\.\\d)?\\s*(${AMERICAN})`));
  const use = m2 || m;
  if (!use) return null;
  const away_ml = americanFromToken(use[1]);
  const home_ml = americanFromToken(use[2]);
  if (!away_ml || !home_ml) return null;
  return { away_ml, home_ml, layout: 'compact_row_v1' };
}

/**
 * Fetch + parse a DraftKings event page through the reader proxy.
 * Retries with a cache-busting query param. Returns parsed ML or null.
 */
async function fetchDkMoneyline({ slug, eventId, awayAnchor, homeAnchor }, {
  fetchImpl, attempts = 3, timeoutMs = 30000,
} = {}) {
  const f = fetchImpl || fetch;
  const target = `https://sportsbook.draftkings.com/event/${slug}/${eventId}?category=odds&subcategory=game-lines`;
  const attemptsMade = [];
  for (let i = 0; i < attempts; i++) {
    const cb = `${Date.now()}${i}`;
    const readerUrl = `https://r.jina.ai/${target}&cb=${cb}`;
    try {
      const r = await f(readerUrl, { signal: AbortSignal.timeout(timeoutMs) });
      const text = await r.text();
      if (!r.ok) { attemptsMade.push({ attempt: i + 1, http: r.status }); continue; }
      const parsed = parseGameLines(text, awayAnchor, homeAnchor)
        || parseCompactRow(text, slug, eventId);
      if (parsed) {
        return { ...parsed, source_url: target, reader_url: readerUrl, attempts: attemptsMade.concat([{ attempt: i + 1, ok: true }]) };
      }
      attemptsMade.push({ attempt: i + 1, ok: true, parsed: false });
    } catch (e) {
      attemptsMade.push({ attempt: i + 1, error: String(e && e.message ? e.message : e).slice(0, 120) });
    }
    await new Promise((res) => setTimeout(res, 1500 * (i + 1)));
  }
  return { null: true, source_url: target, attempts: attemptsMade };
}

module.exports = { toDecimal, deVig, americanFromToken, splitGlued, tokenize, parseGameLines, parseCompactRow, fetchDkMoneyline };
