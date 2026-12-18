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
 * Parse the odds block for one game inside a league/week-page render.
 *
 * Observed layout (capture_dk_nfl_2026-12-17T1553Z.md, capture_dk_nba_...):
 *   [away team link](.../event/<slug>/<id>)
 *   at
 *   [home team link](.../event/<slug>/<id>)
 *   <spread> <spread juice> "O <line>" <glued: over juice + away ML>
 *   <spread> <spread juice> "U <line>" <glued: under juice + home ML>
 *   [SGP](.../event/<slug>/<id>) ...
 *   [More Bets](.../event/<slug>/<id>)
 * Anchored between the 2nd and LAST occurrence of the event URL so we never
 * read another game's row. Fails closed on any layout deviation.
 */
function parseWeekPage(rendered, slug, eventId) {
  if (typeof rendered !== 'string' || !slug || !eventId) return null;
  const needle = `/event/${slug}/${eventId}`;
  const idxs = [];
  let i = rendered.indexOf(needle);
  while (i >= 0) { idxs.push(i); i = rendered.indexOf(needle, i + 1); }
  if (idxs.length < 3) return null; // team links + at least one trailing link
  const from = idxs[1];
  const to = idxs[idxs.length - 1];
  if (to <= from) return null;
  const tokens = tokenize(rendered.slice(from, to));
  let iO = -1;
  let iU = -1;
  tokens.forEach((t, idx) => {
    if (/^[Oo]\s*\d/.test(t)) iO = idx;
    if (/^[Uu]\s*\d/.test(t)) iU = idx;
  });
  if (iO < 0 || iU < 0 || iU < iO) return null;
  if (tokens.length < iU + 3) return null;
  const overJuice = americanFromToken(tokens[iO + 1]);
  const mlAway = americanFromToken(tokens[iO + 2]);
  const underJuice = americanFromToken(tokens[iU + 1]);
  const mlHome = americanFromToken(tokens[iU + 2]);
  if (!overJuice || !mlAway || !underJuice || !mlHome) return null;
  if (mlAway === mlHome) return null;
  return { away_ml: mlAway, home_ml: mlHome, layout: 'week_page_v1' };
}

/**
 * Fallback page paths for a map row, observed-only:
 *  - NFL: the week-15 odds page was observed carrying moneylines for every
 *    mapped Dec 19/20 game while EVENT pages rendered empty values (fixture
 *    dk_nfl_render_failure + execute-dry 2026-12-17T1554Z, attempts
 *    parsed:false x3). The "page/nfl-odds-week-15" path is date-specific and
 *    fails closed (404 -> parse null) once the season rolls to week 16.
 *  - Otherwise: the row's own dk_source (observed on the map row).
 */
function dkFallbackPaths({ league, source }) {
  const paths = [];
  if (league === 'NFL') paths.push('page/nfl-odds-week-15');
  if (source && /^((page|leagues)\/[A-Za-z0-9._/-]+)$/.test(source)) paths.push(source);
  return [...new Set(paths)];
}

// Per-process cache so one rendered page serves every row in a cycle
// (the relay runs many rows against the same week/league page).
const WEEK_CACHE = new Map();
const WEEK_CACHE_TTL_MS = 120_000;

function weekCacheGet(path) {
  const hit = WEEK_CACHE.get(path);
  if (!hit) return null;
  if (Date.now() - hit.at > WEEK_CACHE_TTL_MS) { WEEK_CACHE.delete(path); return null; }
  return hit.text;
}

/**
 * Fetch + parse a DraftKings event page through the reader proxy, falling
 * back to the league/week page when the event page carries no odds.
 * Retries with a cache-busting query param. Returns parsed ML or null.
 */
async function fetchDkMoneyline({ slug, eventId, awayAnchor, homeAnchor, league, source, skipEventPage = false }, {
  fetchImpl, attempts = 3, timeoutMs = 30000,
} = {}) {
  const f = fetchImpl || fetch;
  const target = `https://sportsbook.draftkings.com/event/${slug}/${eventId}?category=odds&subcategory=game-lines`;
  const attemptsMade = [];
  if (!skipEventPage) {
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
  }

  // League/week-page fallback (observed to carry moneylines when the event
  // page does not). Cached across rows for the same page.
  for (const path of dkFallbackPaths({ league, source })) {
    const pageUrl = `https://sportsbook.draftkings.com/${path}`;
    let text = weekCacheGet(path);
    let readerUrl = `cached:${path}`;
    if (!text) {
      // Query-less targets need '?' before the cache-buster: appending '&cb='
      // would become part of the PATH and DK would serve a 404 page (observed
      // live 2026-12-17T16:40Z: both fallbacks fetched ok, parsed:false).
      const sep = pageUrl.includes('?') ? '&' : '?';
      readerUrl = `https://r.jina.ai/${pageUrl}${sep}cb=${Date.now()}`;
      try {
        const r = await f(readerUrl, { signal: AbortSignal.timeout(timeoutMs) });
        if (!r.ok) { attemptsMade.push({ fallback: path, http: r.status }); continue; }
        text = await r.text();
        WEEK_CACHE.set(path, { text, at: Date.now() });
      } catch (e) {
        attemptsMade.push({ fallback: path, error: String(e && e.message ? e.message : e).slice(0, 120) });
        continue;
      }
    }
    const parsed = parseWeekPage(text, slug, eventId);
    if (parsed) {
      return { ...parsed, source_url: pageUrl, reader_url: readerUrl,
        attempts: attemptsMade.concat([{ fallback: path, ok: true, layout: parsed.layout }]) };
    }
    attemptsMade.push({ fallback: path, ok: true, parsed: false });
  }
  return { null: true, source_url: target, attempts: attemptsMade };
}

module.exports = { toDecimal, deVig, americanFromToken, splitGlued, tokenize, parseGameLines, parseCompactRow, parseWeekPage, dkFallbackPaths, fetchDkMoneyline };
