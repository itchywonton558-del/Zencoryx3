/* Zencoryx3 XVENUE_ML_v1 demo relay — Supabase Edge Function (Deno).
 *
 * Same contract as relay/api/demo.js (Vercel port):
 *   GET  ?action=health | markets | events | market | orderbook
 *   POST ?action=execute  body {dry_run, max}   (auth: x-relay-token/Bearer iff XV3_RELAY_TOKEN set)
 *   GET  ?action=balance|positions|orders|fills|settlements  (auth: x-relay-token/Bearer)
 *
 * Pre-registration: strategies/demo_lab/xvenue_ml_v1.json
 *   sha256 5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1 (FROZEN)
 * Official signing: https://docs.kalshi.com/getting_started/api_keys
 * Official fees:    https://kalshi.com/docs/kalshi-fee-schedule.pdf
 * Secrets (namespaced to avoid collisions with other sessions' functions):
 *   XV3_KALSHI_KEY_ID, XV3_KALSHI_PRIVATE_KEY, XV3_KALSHI_BASE_URL,
 *   XV3_ENABLE_DEMO_TRADES, XV3_RELAY_TOKEN
 *
 * Source of truth: repo supabase/functions/zencoryx3-demo/index.ts (deployed via connector).
 */
import { DK_EVENT_MAP } from "./map.ts";
// Supabase Edge Runtime's WebCrypto does not support Ed25519 ("unsupported
// algorithm"), so the Ed25519 path uses vendored @noble/ed25519 v1.7.3 (MIT).
// RSA-PSS keys continue through crypto.subtle.
import { sign as ed25519Sign } from "./noble_ed25519.ts";

const DEMO_BASE = (Deno.env.get("XV3_KALSHI_BASE_URL") || "https://external-api.demo.kalshi.co").replace(/\/+$/, "");
const ACCESS_KEY_ID = Deno.env.get("XV3_KALSHI_KEY_ID") || "";
const PRIVATE_KEY = Deno.env.get("XV3_KALSHI_PRIVATE_KEY") || "";
const TOKEN = Deno.env.get("XV3_RELAY_TOKEN") || "";
const ALLOWED_ORIGINS = (Deno.env.get("XV3_RELAY_ALLOWED_ORIGINS") || "*").split(",").map((s) => s.trim()).filter(Boolean);

const STRATEGY_ID = "XVENUE_ML_v1";
const PREREG = "strategies/demo_lab/xvenue_ml_v1.json @ sha256:5c65dcd5bd8892eb7b25776188a81bf3bb98308af3e0862aed9a257d6ea345e1";
const NET_THRESHOLD = 0.05;
const MAX_ORDER_USD = 10.0;
const MAX_CONTRACTS = 10;
const MAX_OPEN_CONTRACTS = 30;
const MIN_BOOK = 10;
const PRICE_BAND = [0.05, 0.95];
const PREGAME_BUFFER_S = 120;
const MAX_DK_FETCHES_PER_CYCLE = 3;
const DK_CYCLE_BUDGET_MS = 30_000;

// ---------- helpers ----------
function b64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64.replace(/\s+/g, ""));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
function bytesToB64(bytes: Uint8Array): string {
  let bin = "";
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}
function normalizePem(p: string): string {
  const s = (p || "").trim().replace(/\\n/g, "\n");
  if (s.includes("BEGIN")) return s;
  return `-----BEGIN PRIVATE KEY-----\n${s.replace(/\s+/g, "")}\n-----END PRIVATE KEY-----\n`;
}
function pemToDer(p: string): Uint8Array {
  const body = normalizePem(p)
    .replace(/-----[^-]+-----/g, "")
    .replace(/\s+/g, "");
  return b64ToBytes(body);
}

function configured(): boolean {
  return Boolean(ACCESS_KEY_ID && PRIVATE_KEY);
}
function tradesEnabled(): boolean {
  return configured() && ["1", "true", "yes", "on"].includes(
    String(Deno.env.get("XV3_ENABLE_DEMO_TRADES") || "").toLowerCase(),
  );
}

/** Official pre-sign text: timestamp_ms + METHOD + path-without-query. */
async function signHeaders(method: string, signPath: string): Promise<Record<string, string>> {
  if (!configured()) throw new Error("relay_not_configured");
  const ts = Date.now();
  const msg = new TextEncoder().encode(`${ts}${method.toUpperCase()}${signPath}`);
  const der = pemToDer(PRIVATE_KEY);
  let signature: string;
  // Ed25519 PKCS#8 starts 302e020100300506032b657004220420 (48-byte DER).
  const isEd25519 = der.length === 48 && der[0] === 0x30 && der[1] === 0x2e && der[6] === 0x05 &&
    der[9] === 0x2b && der[10] === 0x65 && der[11] === 0x70;
  if (isEd25519) {
    // PKCS#8 Ed25519 = 16-byte prefix (302e020100300506032b657004220420) + 32-byte seed.
    const seed = der.slice(16, 48);
    const sig = await ed25519Sign(msg, seed);
    signature = bytesToB64(sig);
  } else {
    // globalThis.crypto (the vendored noble module shadows the `crypto` identifier).
    const key = await globalThis.crypto.subtle.importKey("pkcs8", der.slice().buffer as ArrayBuffer, { name: "RSA-PSS", hash: "SHA-256" }, false, ["sign"]);
    const sig = await globalThis.crypto.subtle.sign({ name: "RSA-PSS", saltLength: 32 }, key, msg);
    signature = bytesToB64(new Uint8Array(sig));
  }
  return {
    "KALSHI-ACCESS-KEY": ACCESS_KEY_ID,
    "KALSHI-ACCESS-TIMESTAMP": String(ts),
    "KALSHI-ACCESS-SIGNATURE": signature,
  };
}

async function call(
  method: string,
  path: string,
  body?: unknown,
  opts: { auth?: boolean } = {},
): Promise<{ status: number; json: unknown; text: string }> {
  const auth = opts.auth !== false;
  const qIdx = path.indexOf("?");
  const signPath = `/trade-api/v2${qIdx >= 0 ? path.slice(0, qIdx) : path}`;
  const headers: Record<string, string> = { accept: "application/json" };
  if (auth) Object.assign(headers, await signHeaders(method, signPath));
  const init: RequestInit = { method, headers };
  if (body !== undefined) {
    (headers as Record<string, string>)["content-type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  // Kalshi REST paths are rooted at /trade-api/v2 on the demo host.
  const r = await fetch(`${DEMO_BASE}/trade-api/v2${path}`, init);
  const text = await r.text();
  let json: unknown = null;
  try { json = text ? JSON.parse(text) : null; } catch { json = null; }
  return { status: r.status, json, text };
}

/** Fetch every page of a list endpoint; fail closed on any non-200 or truncation.
 *  Cursor contract verified in-repo: responses carry `cursor`, requests take
 *  `cursor=` (tests/test_kalshi_client.py, tests/test_kalshi_live.py). */
async function fetchAllPages(
  basePath: string,
  key: string,
  opts: { maxPages?: number } = {},
): Promise<{ ok: boolean; status: number; items: Array<Record<string, unknown>>; pages: number; truncated?: boolean }> {
  const maxPages = opts.maxPages ?? 5;
  const items: Array<Record<string, unknown>> = [];
  let cursor = "";
  let status = 0;
  for (let page = 0; page < maxPages; page++) {
    const q = `${basePath}${basePath.includes("?") ? "&" : "?"}limit=200` +
      (cursor ? `&cursor=${encodeURIComponent(cursor)}` : "");
    const r = await call("GET", q);
    status = r.status;
    if (r.status !== 200) return { ok: false, status, items, pages: page + 1 };
    const batch = ((r.json as Record<string, unknown>)?.[key] as Array<Record<string, unknown>>) || [];
    items.push(...batch);
    cursor = String((r.json as Record<string, unknown>)?.cursor || "");
    if (!cursor) return { ok: true, status, items, pages: page + 1 };
  }
  return { ok: false, status, items, pages: maxPages, truncated: true };
}

function timingSafeEqualStr(aStr: string, bStr: string): boolean {
  const a = new TextEncoder().encode(aStr);
  const b = new TextEncoder().encode(bStr);
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}
function tokenOk(req: Request): boolean {
  if (!TOKEN) return false;
  const h = req.headers.get("x-relay-token") || "";
  const b = (req.headers.get("authorization") || "").replace(/^Bearer\s+/i, "");
  // Header/Bearer only: query-string tokens leak via logs, referrers and run
  // metadata (audit 2026-12-18 arena-416b549b, "do not expose a token in URLs").
  return timingSafeEqualStr(h || b, TOKEN);
}
function tokenConfigured(): boolean {
  return Boolean(TOKEN);
}

// ---------- DraftKings adapter (ported from relay/api/dk.js; fixture-tested) ----------
const AMERICAN = "[+−-]\\d{3,5}(?!\\d)";

function toDecimal(american: string): number | null {
  const n = Number(String(american).replace(/[−]/g, "-"));
  if (!Number.isFinite(n) || n === 0 || Math.abs(n) < 100) return null;
  return n > 0 ? 1 + n / 100 : 1 + 100 / Math.abs(n);
}
function deVig(aA: string, aH: string): { away: number; home: number; vig: number } | null {
  const dA = toDecimal(aA);
  const dH = toDecimal(aH);
  if (!dA || !dH) return null;
  const iA = 1 / dA;
  const iH = 1 / dH;
  const s = iA + iH;
  if (!(s > 0)) return null;
  return { away: iA / s, home: iH / s, vig: s - 1 };
}
function americanFromToken(tok: string): string | null {
  const n = Number(String(tok).replace(/[−]/g, "-"));
  if (!Number.isFinite(n) || Math.abs(n) < 100 || Math.abs(n) > 10000) return null;
  return n > 0 ? `+${n}` : String(n);
}
function splitGlued(line: string): string[] {
  const re = new RegExp(`(\\d)(?=${AMERICAN})`, "g");
  return line.replace(re, "$1\n").split("\n").map((s) => s.trim()).filter(Boolean);
}
function tokenize(text: string): string[] {
  return text.split("\n").map((l) => l.trim()).filter(Boolean).flatMap(splitGlued);
}
interface DkParsed { away_ml: string; home_ml: string; layout: string }

function parseGameLines(rendered: string, awayAnchor: string, homeAnchor: string): DkParsed | null {
  if (typeof rendered !== "string" || !awayAnchor || !homeAnchor) return null;
  const mi = rendered.indexOf("Moneyline");
  if (mi < 0) return null;
  const ai = rendered.indexOf(awayAnchor, mi);
  if (ai < 0) return null;
  const hi = rendered.indexOf(homeAnchor, ai + awayAnchor.length);
  if (hi < 0) return null;
  const slice = rendered.slice(hi + homeAnchor.length, hi + homeAnchor.length + 500);
  const tokens = tokenize(slice);
  if (tokens.length < 10) return null;
  const mlAway = americanFromToken(tokens[4]);
  const mlHome = americanFromToken(tokens[9]);
  if (!mlAway || !mlHome) return null;
  const hasTotals = tokens.some((t) => /^[OoUu]\s*\d/.test(t));
  if (!hasTotals) return null;
  return { away_ml: mlAway, home_ml: mlHome, layout: "full_table_v1" };
}
function parseCompactRow(rendered: string, dkSlug: string, dkEventId: string): DkParsed | null {
  if (typeof rendered !== "string" || !dkSlug || !dkEventId) return null;
  const needle = `/event/${dkSlug}/${dkEventId}`;
  const idx = rendered.indexOf(needle);
  if (idx < 0) return null;
  const start = rendered.lastIndexOf("[", idx);
  if (start < 0) return null;
  const row = rendered.slice(start, idx);
  const m2 = row.match(new RegExp(`[OoUu]\\s*\\d{2,3}(?:\\.\\d)?\\s*(${AMERICAN})\\s+[+-]?\\d{1,2}(?:\\.\\d)?\\s*(${AMERICAN})`));
  const m = row.match(new RegExp(`(${AMERICAN})\\s+(${AMERICAN})`, ""));
  const use = m2 || m;
  if (!use) return null;
  const away_ml = americanFromToken(use[1]);
  const home_ml = americanFromToken(use[2]);
  if (!away_ml || !home_ml) return null;
  return { away_ml, home_ml, layout: "compact_row_v1" };
}

interface DkResult extends Partial<DkParsed> {
  null?: boolean; source_url?: string; reader_url?: string;
  attempts?: Array<Record<string, unknown>>;
}

/**
 * Parse the odds block for one game inside a league/week-page render.
 *
 * Observed layout (data/demo_exec/capture_dk_nfl_2026-12-17T1553Z.md):
 *   [away team link](.../event/<slug>/<id>) at [home team link](.../event/...)
 *   <spread> <juice> "O <line>" <glued: over juice + away ML>
 *   <spread> <juice> "U <line>" <glued: under juice + home ML>
 *   [SGP](.../event/...) ... [More Bets](.../event/...)
 * Anchored between the 2nd and LAST occurrence of the event URL so we never
 * read another game's row. Fails closed on any layout deviation.
 */
function parseWeekPage(rendered: string, slug: string, eventId: string): DkParsed | null {
  if (typeof rendered !== "string" || !slug || !eventId) return null;
  const needle = `/event/${slug}/${eventId}`;
  const idxs: number[] = [];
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
  return { away_ml: mlAway, home_ml: mlHome, layout: "week_page_v1" };
}

/**
 * Fallback page paths for a map row, observed-only:
 *  - NFL: the week-15 odds page was observed carrying moneylines for every
 *    mapped Dec 19/20 game while EVENT pages rendered empty values (fixture
 *    dk_nfl_render_failure + execute-dry 2026-12-17T1554Z parsed:false x3).
 *    The "page/nfl-odds-week-15" path is date-specific and fails closed
 *    (404 -> parse null) once the season rolls to week 16.
 *  - Otherwise: the row's own dk_source (observed on the map row).
 */
function dkFallbackPaths({ league, source }: { league?: string; source?: string }): string[] {
  const paths: string[] = [];
  if (league === "NFL") paths.push("page/nfl-odds-week-15");
  if (source && /^((page|leagues)\/[A-Za-z0-9._/-]+)$/.test(source)) paths.push(source);
  return [...new Set(paths)];
}

// Per-invocation cache so one rendered page serves every row in a cycle.
const WEEK_CACHE = new Map<string, { text: string; at: number }>();
const WEEK_CACHE_TTL_MS = 120_000;

function weekCacheGet(path: string): string | null {
  const hit = WEEK_CACHE.get(path);
  if (!hit) return null;
  if (Date.now() - hit.at > WEEK_CACHE_TTL_MS) { WEEK_CACHE.delete(path); return null; }
  return hit.text;
}

async function fetchDkMoneyline(
  spec: { slug: string; eventId: string; awayAnchor: string; homeAnchor: string;
    league?: string; source?: string; skipEventPage?: boolean },
  opts: { attempts?: number; timeoutMs?: number; deadline?: number } = {},
): Promise<DkResult> {
  const attempts = opts.attempts ?? 2;
  const timeoutMs = opts.timeoutMs ?? 15_000;
  const deadline = opts.deadline ?? Date.now() + DK_CYCLE_BUDGET_MS;
  const target = `https://sportsbook.draftkings.com/event/${spec.slug}/${spec.eventId}?category=odds&subcategory=game-lines`;
  const attemptsMade: Array<Record<string, unknown>> = [];
  if (!spec.skipEventPage) {
    for (let i = 0; i < attempts; i++) {
      if (Date.now() > deadline && i > 0) break;
      const cb = `${Date.now()}${i}`;
      const readerUrl = `https://r.jina.ai/${target}&cb=${cb}`;
      try {
        const r = await fetch(readerUrl, { signal: AbortSignal.timeout(timeoutMs) });
        const text = await r.text();
        if (!r.ok) { attemptsMade.push({ attempt: i + 1, http: r.status }); continue; }
        const parsed = parseGameLines(text, spec.awayAnchor, spec.homeAnchor) ||
          parseCompactRow(text, spec.slug, spec.eventId);
        if (parsed) {
          return { ...parsed, source_url: target, reader_url: readerUrl, attempts: attemptsMade.concat([{ attempt: i + 1, ok: true }]) };
        }
        attemptsMade.push({ attempt: i + 1, ok: true, parsed: false });
      } catch (e) {
        attemptsMade.push({ attempt: i + 1, error: String((e as Error)?.message ?? e).slice(0, 120) });
      }
      await new Promise((res) => setTimeout(res, 1000 * (i + 1)));
    }
  }

  // League/week-page fallback (observed to carry moneylines when the event
  // page does not). Cached across rows for the same page.
  for (const path of dkFallbackPaths({ league: spec.league, source: spec.source })) {
    if (Date.now() > deadline) { attemptsMade.push({ fallback: path, skipped: "deadline" }); break; }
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
        const r = await fetch(readerUrl, { signal: AbortSignal.timeout(timeoutMs) });
        if (!r.ok) { attemptsMade.push({ fallback: path, http: r.status }); continue; }
        text = await r.text();
        WEEK_CACHE.set(path, { text, at: Date.now() });
      } catch (e) {
        attemptsMade.push({ fallback: path, error: String((e as Error)?.message ?? e).slice(0, 120) });
        continue;
      }
    }
    const parsed = parseWeekPage(text, spec.slug, spec.eventId);
    if (parsed) {
      return { ...parsed, source_url: pageUrl, reader_url: readerUrl,
        attempts: attemptsMade.concat([{ fallback: path, ok: true, layout: parsed.layout }]) };
    }
    attemptsMade.push({ fallback: path, ok: true, parsed: false });
  }
  return { null: true, source_url: target, attempts: attemptsMade };
}

// ---------- engine (ported from relay/execute.js) ----------
function takerFeePerContract(p: number): number { return 0.07 * p * (1 - p); }
function ceilCents(x: number): number { return Math.ceil(Math.round(x * 10000) / 100) / 100; }
function sizeFor(price: number, askSize: number): number {
  return Math.min(MAX_CONTRACTS, Math.floor(MAX_ORDER_USD / price), Math.floor(Number(askSize) || 0));
}
function orderId(eventTicker: string, team: string, side: string, day: string): string {
  return `xv1:${eventTicker}:${team}:${side}:${day}`;
}
function marketForTeam(eventTicker: string, team: string, markets: Record<string, unknown>[]): Record<string, unknown> | null {
  return markets.find((m) => m.ticker === `${eventTicker}-${team}`) || null;
}

interface Candidate {
  kind: "YES" | "NO"; team: string; ticker: string; price: number; size: number;
  p_dk: number; edge_net: number; side: "bid" | "ask"; limit: number;
}
interface EventRec {
  event_ticker: string; occurrence_datetime?: string;
  markets?: Array<Record<string, unknown>>;
}

function evaluateCandidates(
  ev: EventRec, row: { away: string; home: string }, dk: DkParsed, now: number,
): { event_ticker: string; candidates: Candidate[]; notes: string[]; devig?: unknown; dk?: unknown } {
  const out: { event_ticker: string; candidates: Candidate[]; notes: string[]; devig?: unknown; dk?: unknown } = {
    event_ticker: ev.event_ticker, candidates: [], notes: [],
  };
  const markets = ev.markets || [];
  const occ = Date.parse(ev.occurrence_datetime || (markets[0]?.occurrence_datetime as string) || "0");
  if (!(occ > now + PREGAME_BUFFER_S * 1000)) {
    out.notes.push("in_play_or_started");
    return out;
  }
  const pm = deVig(dk.away_ml, dk.home_ml);
  if (!pm) { out.notes.push("devig_failed"); return out; }
  out.devig = pm;
  out.dk = { away_ml: dk.away_ml, home_ml: dk.home_ml, layout: dk.layout };

  for (const side of ["away", "home"] as const) {
    const team = side === "away" ? row.away : row.home;
    const m = marketForTeam(ev.event_ticker, team, markets);
    if (!m || m.status !== "active") { out.notes.push(`no_market:${team}`); continue; }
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

    const edgeYes = p - yesAsk - takerFeePerContract(yesAsk);
    if (edgeYes >= NET_THRESHOLD) {
      const c = sizeFor(yesAsk, yesSize);
      if (c >= 1 && yesSize >= MIN_BOOK) {
        out.candidates.push({ kind: "YES", team, ticker: m.ticker as string, price: yesAsk, size: c,
          p_dk: p, edge_net: Number(edgeYes.toFixed(4)), side: "bid", limit: yesAsk });
      } else out.notes.push(`size_yes:${team}:${c}`);
    }
    const edgeNo = (1 - p) - noAsk - takerFeePerContract(noAsk);
    if (edgeNo >= NET_THRESHOLD) {
      const c = sizeFor(noAsk, yesBidSize);
      if (c >= 1 && yesBidSize >= MIN_BOOK) {
        out.candidates.push({ kind: "NO", team, ticker: m.ticker as string, price: noAsk, size: c,
          p_dk: p, edge_net: Number(edgeNo.toFixed(4)), side: "ask", limit: Number((1 - noAsk).toFixed(4)) });
      } else out.notes.push(`size_no:${team}:${c}`);
    }
  }
  return out;
}

// eslint-disable-next-line no-explicit-any
async function runExecute(opts: { dryRun?: boolean; maxFetches?: number } = {}): Promise<Record<string, any>> {
  const dryRun = Boolean(opts.dryRun);
  const maxFetches = Math.min(Math.max(opts.maxFetches ?? MAX_DK_FETCHES_PER_CYCLE, 1), MAX_DK_FETCHES_PER_CYCLE);
  const now = Date.now();
  const report: Record<string, any> = {
    ok: false, mode: "kalshi-demo-signed", dry_run: dryRun,
    executed_at: new Date(now).toISOString(),
    strategy: { id: STRATEGY_ID, preregistration: PREREG,
      demo_rule: "net edge >= 0.05 after taker fee, <= 10 contracts, <= $10, pre-game only, one order per market per day" },
    host: "supabase-edge",
    gates: {}, candidates: [], refusals: [], dk: [], ordered: null,
  };

  report.gates.trades_enabled = tradesEnabled();
  report.gates.credentials_configured = configured();
  if (!report.gates.trades_enabled || !report.gates.credentials_configured) {
    report.refusals.push("gate_trades_or_credentials");
    return report;
  }

  const bal = await call("GET", "/portfolio/balance");
  report.gates.balance_http = bal.status;
  const balance = Number((bal.json as Record<string, unknown>) &&
    (((bal.json as Record<string, unknown>).available_balance ?? (bal.json as Record<string, unknown>).balance)));
  report.gates.balance_ok = bal.status === 200 && Number.isFinite(balance) && balance >= MAX_ORDER_USD;
  if (!report.gates.balance_ok) report.refusals.push(`balance:${bal.status}:${Number.isFinite(balance) ? balance : "na"}`);

  const posRes = await fetchAllPages("/portfolio/positions", "positions");
  report.gates.positions_http = posRes.status;
  report.gates.positions_pages = posRes.pages;
  const openContracts = posRes.items.reduce((s, p) =>
    s + Number((p.position as Record<string, unknown>)?.open_count ?? p.open_count ?? 0), 0);
  report.gates.open_contracts = openContracts;
  report.gates.positions_cap_ok = posRes.ok && openContracts < MAX_OPEN_CONTRACTS;
  if (!report.gates.positions_cap_ok) report.refusals.push(`positions_cap:${posRes.ok ? openContracts : `http:${posRes.status}`}`);

  const ordRes = await fetchAllPages("/portfolio/orders", "orders");
  report.gates.orders_http = ordRes.status;
  report.gates.orders_pages = ordRes.pages;
  if (!ordRes.ok) {
    // Fail closed: without the full order history the one-order-per-market
    // dedup set is incomplete, so no candidate may be evaluated for submission.
    report.refusals.push(`orders_http:${ordRes.status}${ordRes.truncated ? ":truncated" : ""}`);
    report.ok = true;
    return report;
  }
  const existingIds = new Set(ordRes.items.map((o) => String(o.client_order_id ?? "")));

  const series = ["KXNBAGAME", "KXNFLGAME", "KXNCAAFGAME"];
  const eventsByTicker: Record<string, EventRec> = {};
  for (const s of series) {
    const r = await call("GET", `/events?series_ticker=${s}&status=open&with_nested_markets=true&limit=100`, undefined, { auth: false });
    for (const e of (((r.json as Record<string, unknown>)?.events as EventRec[]) || [])) eventsByTicker[e.event_ticker] = e;
    report.gates[`universe_${s}`] = r.status;
  }

  const rows = DK_EVENT_MAP.rows
    .filter((r: { kalshi_event: string }) => eventsByTicker[r.kalshi_event])
    .map((r: Record<string, unknown>) => ({ row: r, event: eventsByTicker[r.kalshi_event as string] }))
    .filter(({ event }: { event: EventRec }) => {
      const occ = Date.parse(event.occurrence_datetime || (event.markets?.[0]?.occurrence_datetime as string) || "0");
      return occ > now + PREGAME_BUFFER_S * 1000;
    })
    .sort((a: { event: EventRec }, b: { event: EventRec }) =>
      Date.parse(a.event.occurrence_datetime || (a.event.markets?.[0]?.occurrence_datetime as string) || "0") -
      Date.parse(b.event.occurrence_datetime || (b.event.markets?.[0]?.occurrence_datetime as string) || "0"));

  let dkFetches = 0;
  const day = new Date(now).toISOString().slice(0, 10);
  const deadline = now + DK_CYCLE_BUDGET_MS;
  for (const { row, event } of rows) {
    if (dkFetches >= maxFetches) break;
    if (Date.now() > deadline) { report.refusals.push("dk_cycle_budget_exhausted"); break; }
    const alreadyOrdered = [...existingIds].some((id) => id.startsWith(`xv1:${event.event_ticker}:`));
    if (alreadyOrdered) { report.refusals.push(`already_ordered_today:${event.event_ticker}`); continue; }
    dkFetches++;
    // NFL event pages systematically render without odds values (fixture
    // dk_nfl_render_failure; execute-dry 2026-12-17T1554Z parsed:false x3), so
    // skip straight to the observed league/week-page channel for NFL rows.
    const dk = await fetchDkMoneyline(
      { slug: row.dk_slug as string, eventId: row.dk_event_id as string,
        awayAnchor: row.dk_away_anchor as string, homeAnchor: row.dk_home_anchor as string,
        league: row.league as string, source: row.dk_source as string,
        // NCAAF event pages have systematically rendered without parseable
        // odds since 2026-12-17T1554Z (execute-dry attempts parsed:false x2-x3
        // every cycle) while the league/week page parses (week_page_v1 observed
        // 2026-12-18T02:22Z and 02:24Z). Same channel fix class as the NFL
        // skip above — signal, thresholds, universe and sizing are untouched.
        skipEventPage: row.league === "NFL" || row.league === "NCAAF" },
      { deadline },
    );
    report.dk.push({ event: event.event_ticker, dk_event: row.dk_event_id,
      result: dk.null ? "no_signal" : dk.layout, attempts: dk.attempts });
    if (dk.null) { report.refusals.push(`dk_render:${event.event_ticker}`); continue; }
    const ev = evaluateCandidates(event, row as { away: string; home: string }, dk as DkParsed, now);
    report.candidates.push(ev);
  }

  const all = report.candidates.flatMap((c: { candidates: Candidate[]; event_ticker: string }) =>
    c.candidates.map((x) => ({ ...x, event_ticker: c.event_ticker })));
  all.sort((a: Candidate & { event_ticker: string }, b: Candidate & { event_ticker: string }) =>
    (b.edge_net - a.edge_net) || (a.kind === "YES" ? -1 : 1));
  const pick = all[0] || null;
  report.gates.signal_present = Boolean(pick);
  if (!pick) { report.refusals.push("no_qualifying_signal"); report.ok = true; return report; }
  if (!report.gates.balance_ok || !report.gates.positions_cap_ok) { report.ok = true; return report; }
  // Cap must hold for current PLUS proposed exposure (audit 2026-12-18:
  // testing only the current count let open=29 + size=10 reach 39 > 30).
  if (openContracts + pick.size > MAX_OPEN_CONTRACTS) {
    report.refusals.push(`positions_cap_proposed:${openContracts}+${pick.size}`);
    report.ok = true;
    return report;
  }

  const cid = orderId(pick.event_ticker, pick.team, pick.kind, day);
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
    time_in_force: "immediate_or_cancel",
    self_trade_prevention_type: "taker_at_cross",
    post_only: false,
    cancel_order_on_pause: false,
    reduce_only: false,
    subaccount: 0,
    exchange_index: 0,
  };
  report.ordered = { ...pick, client_order_id: cid, request: body };

  if (dryRun) { report.ok = true; report.mode = "dry-run"; return report; }

  const placed = await call("POST", "/portfolio/events/orders", body);
  report.order_response = { status: placed.status, body: placed.json || placed.text };
  report.ok = placed.status === 201;
  if (!report.ok) report.refusals.push(`order_rejected:${placed.status}`);
  return report;
}

// ---------- router ----------
function corsHeaders(origin: string | null): Record<string, string> {
  const allow = origin && (ALLOWED_ORIGINS.includes("*") || ALLOWED_ORIGINS.includes(origin))
    ? origin : ALLOWED_ORIGINS.includes("*") ? "*" : "";
  const h: Record<string, string> = {
    "access-control-allow-headers": "x-relay-token, authorization, content-type",
    "access-control-allow-methods": "GET, POST, OPTIONS",
    vary: "Origin",
  };
  if (allow) h["access-control-allow-origin"] = allow;
  return h;
}
function json(req: Request, status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders(req.headers.get("origin")), "content-type": "application/json; charset=utf-8" },
  });
}

Deno.serve(async (req: Request): Promise<Response> => {
  const url = new URL(req.url);
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: corsHeaders(req.headers.get("origin")) });
  const action = url.searchParams.get("action") || "health";
  // execute is the only state-changing action: POST only (audit 2026-12-18:
  // a GET route is reachable by links, crawlers and prefetchers).
  if (action === "execute" && req.method !== "POST") {
    return json(req, 405, {
      error: "execute requires POST",
      hint: 'POST JSON {"dry_run":true} or {"dry_run":false,"max":1}; GET is read-only',
    });
  }
  if (action !== "execute" && req.method !== "GET") return json(req, 405, { error: "GET only (execute uses POST)" });

  if (action === "health") {
    return json(req, 200, {
      ok: true, service: "zencoryx3-kalshi-demo-relay", environment: "demo", host: "supabase-edge",
      base_url: DEMO_BASE, key_configured: configured(), trades_enabled: tradesEnabled(),
      strategy: STRATEGY_ID, preregistration: PREREG,
      time: new Date().toISOString(),
      docs: "https://docs.kalshi.com/getting_started/api_environments",
    });
  }

  // Diagnostic: always HTTP 200 so status codes from upstreams are visible.
  if (action === "probe") {
    const out: Record<string, unknown> = { time: new Date().toISOString() };
    try {
      const r = await call("GET", "/markets?limit=1&status=open", undefined, { auth: false });
      out.public_markets = { http: r.status, body: JSON.stringify(r.json ?? r.text).slice(0, 160) };
    } catch (e) { out.public_markets = { error: String((e as Error)?.message ?? e) }; }
    try {
      const b = await call("GET", "/portfolio/balance");
      out.signed_balance = { http: b.status, body: JSON.stringify(b.json ?? b.text).slice(0, 300) };
    } catch (e) { out.signed_balance = { error: String((e as Error)?.message ?? e) }; }
    return json(req, 200, out);
  }

  try {
    const PUBLIC = ["markets", "market", "events", "orderbook"];
    if (PUBLIC.includes(action)) {
      if (action === "markets") {
        const series = (url.searchParams.get("series") || "").replace(/[^A-Za-z0-9_-]/g, "");
        const status = (url.searchParams.get("status") || "open").replace(/[^a-z]/g, "");
        const limit = Math.min(Number(url.searchParams.get("limit") || 100) || 100, 200);
        const q = `/markets?limit=${limit}&status=${status}` + (series ? `&series_ticker=${series}` : "");
        const out = await call("GET", q, undefined, { auth: false });
        return json(req, out.status, out.json || { error: "upstream", text: out.text });
      }
      if (action === "events") {
        const series = (url.searchParams.get("series") || "KXNBAGAME").replace(/[^A-Za-z0-9_-]/g, "");
        const status = (url.searchParams.get("status") || "open").replace(/[^a-z]/g, "");
        const limit = Math.min(Number(url.searchParams.get("limit") || 20) || 20, 200);
        const nested = url.searchParams.get("nested") === "1" ? "&with_nested_markets=true" : "";
        const out = await call("GET", `/events?series_ticker=${series}&status=${status}${nested}&limit=${limit}`, undefined, { auth: false });
        return json(req, out.status, out.json || { error: "upstream", text: out.text });
      }
      const ticker = (url.searchParams.get("ticker") || "").replace(/[^A-Za-z0-9._~-]/g, "");
      if (!ticker) return json(req, 400, { error: "ticker required" });
      const path = action === "market" ? `/markets/${ticker}` : `/markets/${ticker}/orderbook`;
      const out = await call("GET", path, undefined, { auth: false });
      return json(req, out.status, out.json || { error: "upstream", text: out.text });
    }

    if (action === "execute") {
      // POST only; token enforced when configured (fail-open only while no
      // XV3_RELAY_TOKEN exists, and every report then says so via auth_mode).
      if (tokenConfigured() && !tokenOk(req)) {
        return json(req, 401, { error: "relay_token_required", hint: "x-relay-token header or Authorization: Bearer" });
      }
      let body: Record<string, unknown> = {};
      if (req.method === "POST") {
        try { body = (await req.json()) as Record<string, unknown>; } catch { body = {}; }
      }
      // Fail closed to DRY: live placement requires an explicit body
      // {"dry_run": false} (prereg risk control dry_run_default_until_
      // first_verified_cycle; audit 2026-12-18 "default can reach the order POST").
      const explicitLive = body.dry_run === false || body.dry_run === "0";
      const dryRun = !explicitLive;
      // max=N caps DraftKings renders this run (1..3) so a cycle fits within
      // caller timeouts; the daily dedupe gate still applies afterwards.
      const maxFetches = Math.min(Math.max(Number(body.max || url.searchParams.get("max")) || MAX_DK_FETCHES_PER_CYCLE, 1), MAX_DK_FETCHES_PER_CYCLE);
      const result = await runExecute({ dryRun, maxFetches });
      result.auth_mode = tokenConfigured() ? "token" : "unauthenticated_token_unset";
      return json(req, 200, result);
    }

    const PRIVATE = ["balance", "positions", "orders", "fills", "settlements"];
    if (PRIVATE.includes(action)) {
      if (!configured()) return json(req, 503, { error: "relay_not_configured" });
      if (!tokenOk(req)) return json(req, 401, { error: "relay_token_required", hint: "x-relay-token header or Authorization: Bearer" });
      const limit = Math.min(Number(url.searchParams.get("limit") || 50) || 50, 200);
      const path = action === "balance" ? "/portfolio/balance"
        : action === "positions" ? "/portfolio/positions"
        : action === "fills" ? `/portfolio/fills?limit=${limit}`
        : action === "settlements" ? `/portfolio/settlements?limit=${limit}`
        : `/portfolio/orders?limit=${limit}`;
      const out = await call("GET", path);
      return json(req, out.status, { upstream_status: out.status, action, data: out.json || out.text });
    }

    return json(req, 400, { error: "unknown action", allowed: ["health", "execute", ...PUBLIC, ...PRIVATE] });
  } catch (e) {
    return json(req, 502, { error: "upstream_unavailable", detail: String((e as Error)?.message ?? e) });
  }
});
