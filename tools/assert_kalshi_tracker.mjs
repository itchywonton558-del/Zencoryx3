/* Render guard for docs/kalshi.html (the live tracker).
 *
 * tools/smoke_pages.mjs only fails on a thrown error or the "Could not load data"
 * banner. That misses the failure mode this page actually had: a tracker that
 * quietly charted the SYNTHETIC simulator while a real, provenance-stamped
 * capture sat next to it in docs/data/. This script requires the page to pick
 * the right feed tier and to render the chart chrome from it.
 *
 * Against the committed capture (data_class: LIVE) it asserts:
 *   - the badge says "REAL · Kalshi demo capture" and is classed verified
 *   - a market is selected, titled and meta-labelled with its ticker
 *   - the ladder shows resting rows from the real order book
 *   - the jump feed carries the capture's >= $0.10 moves, cause unverified
 *   - the event lifecycle says open/resolved, the chart note is filled
 *
 * Against the synthetic fixture written by tools/fixture_kalshi_sports.py
 * (data_class: SYNTHETIC) it asserts that the tracker refuses the fixture as REAL
 * and selects the next eligible tier: a data_class LIVE workflow feed when present,
 * otherwise the visibly labelled simulator. Either honest fallback must retain its
 * own label and provenance; the fixture must never be charted as exchange data.
 *
 *   node tools/assert_kalshi_tracker.mjs
 *   python tools/fixture_kalshi_sports.py --out /tmp/kalshi-fixture.json
 *   KALSHI_SPORTS_FIXTURE=/tmp/kalshi-fixture.json node tools/assert_kalshi_tracker.mjs
 *
 * Exits 0 on success, 1 on a failed assertion, 2 when jsdom is unavailable.
 */
import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const docs = path.resolve(here, "..", "docs");
const captureFixture = process.env.KALSHI_SPORTS_FIXTURE
  ? path.resolve(process.env.KALSHI_SPORTS_FIXTURE)
  : null;
const capturePath = captureFixture || path.join(docs, "data", "kalshi_sports.json");
const liveFixture = process.env.KALSHI_LIVE_FIXTURE
  ? path.resolve(process.env.KALSHI_LIVE_FIXTURE)
  : null;
const liveFallbackPath = liveFixture || path.join(docs, "data", "live", "markets.json");

let JSDOM;
try {
  ({ JSDOM } = await import("jsdom"));
} catch {
  console.error("jsdom is not installed: run `npm install jsdom` first");
  process.exit(2);
}

const page = path.join(docs, "kalshi.html");
const capture = JSON.parse(await readFile(capturePath, "utf8"));
const isRealCapture =
  capture.data_class === "LIVE" && Array.isArray(capture.markets) && capture.markets.length > 0;

// Match the tracker's actual fallback contract. A synthetic/placeholder primary
// capture may truthfully fall through to a LIVE workflow feed; it must never be
// relabelled REAL, and a non-LIVE workflow feed must fall through to SIMULATED.
let liveFallback = null;
try {
  liveFallback = JSON.parse(await readFile(liveFallbackPath, "utf8"));
} catch { /* absent fallback is a valid SIMULATED-test condition */ }
const isLiveFallback = liveFallback && liveFallback.data_class === "LIVE" &&
  Array.isArray(liveFallback.markets) && liveFallback.markets.length > 0;
const expectedMode = isRealCapture ? "REAL" : (isLiveFallback ? "LIVE" : "SIMULATED");

/* ---- static source checks (no rendering) -------------------------------- */

const liveJs = await readFile(path.join(docs, "assets", "js", "live.js"), "utf8");
let failures = 0;
const check = (ok, label) => {
  if (ok) console.log(`ok   ${label}`);
  else { console.log(`FAIL ${label}`); failures += 1; }
};

check(liveJs.includes('const REAL_URL = "data/kalshi_sports.json"'), "live.js declares the capture as a feed");
check(liveJs.indexOf('data/kalshi_sports.json') < liveJs.indexOf('data/live/markets.json'),
  "capture tier is consulted before the workflow tier");
check(liveJs.includes('cap.data_class === "LIVE"'),
  "capture tier accepts only data_class LIVE (a SYNTHETIC fixture is refused)");
check(liveJs.includes('live.data_class === "LIVE"'),
  "workflow tier also refuses non-LIVE data instead of mislabelling it");
check(liveJs.includes('Z.data("markets.json")'),
  "synthetic simulator remains the last-resort tier");
check(liveJs.includes("S.last = lastPoint ? lastPoint.v : null"),
  "an empty observed history does not become a 0.5 price");
check(liveJs.includes("source: m.source || null") && liveJs.includes("market_url: m.market_url || null"),
  "polling does not inherit stale provenance when new fields are absent");
check(!liveJs.includes("best_ask_size || 0"),
  "missing best-ask size is not coerced to zero");
try {
  new Function(liveJs); // compiles the classic script without executing it
  check(true, "live.js parses");
} catch (e) {
  check(false, `live.js parses (${e.message})`);
}

const kalshiHtml = await readFile(page, "utf8");
check(kalshiHtml.includes('id="chart-note"'), "page has the chart-cadence note");
check(kalshiHtml.includes("data_class"), "honesty section names the data_class gate");
check(kalshiHtml.includes('id="feed-badge"'), "page has the feed badge");

/* ---- headless render ---------------------------------------------------- */

const dom = new JSDOM(await readFile(page, "utf8"), {
  url: pathToFileURL(page).href,
  runScripts: "dangerously",
  resources: "usable",
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = async (input) => {
      const name = String(input).split("?")[0].replace(/^\.\//, "");
      const target = captureFixture && name === "data/kalshi_sports.json"
        ? captureFixture
        : liveFixture && name === "data/live/markets.json"
          ? liveFixture
          : path.join(docs, name);
      const text = await readFile(target, "utf8");
      return { ok: true, status: 200, async json() { return JSON.parse(text); } };
    };
    const noop = () => {};
    const gradient = { addColorStop: noop };
    const ctx = new Proxy(
      { measureText: () => ({ width: 8 }), createLinearGradient: () => gradient, setLineDash: noop, roundRect: noop },
      { get: (t, k) => (k in t ? t[k] : noop), set: (t, k, v) => ((t[k] = v), true) },
    );
    window.HTMLCanvasElement.prototype.getContext = () => ctx;
    if (!window.ResizeObserver) {
      window.ResizeObserver = class { observe() {} unobserve() {} };
    }
  },
});

await new Promise((resolve) => setTimeout(resolve, 1500));
const doc = dom.window.document;
const textOf = (id) => (doc.getElementById(id) ? doc.getElementById(id).textContent.trim() : null);

const badge = doc.getElementById("feed-badge");
if (!badge) {
  check(false, "feed badge exists");
} else if (isRealCapture) {
  check(badge.textContent.includes("REAL"), `badge names the REAL tier (got: "${badge.textContent}")`);
  check(badge.classList.contains("verified"), "REAL badge is classed verified");
} else {
  const label = badge.textContent;
  check(label.includes(expectedMode),
    `fixture/placeholder capture selects the expected ${expectedMode} fallback (got: "${label}")`);
  check(!label.includes("REAL") && !label.includes("Kalshi demo capture"),
    `fixture/placeholder capture must never be charted as the REAL capture tier (got: "${label}")`);
  check(label.includes("LIVE demo feed") || label.includes("SIMULATED feed"),
    `fixture must fall back to a labelled non-capture tier (got: "${label}")`);
  const session = textOf("session-note") || "";
  const feedNote = textOf("feed-note") || "";
  check(!session.includes("provenance URLs"),
    `fallback session note must not carry the REAL capture's provenance line (got: "${session.slice(0, 80)}")`);
  if (expectedMode === "LIVE") {
    check(badge.classList.contains("verified"), "LIVE fallback is classed verified");
    check(session.includes("data/live/markets.json") && feedNote.includes("data/live/markets.json"),
      "LIVE fallback names its actual workflow-feed provenance");
  } else {
    check(badge.classList.contains("simulated"), "SIMULATED fallback is visibly watermarked");
    check(feedNote.includes("synthetic"), "SIMULATED fallback explains that prices are synthetic");
  }
}

if (isRealCapture) {
  const session = textOf("session-note") || "";
  check(session.includes("capture"), `session note states the capture time (got: "${session.slice(0, 80)}")`);

  const select = doc.getElementById("market-select");
  const options = select ? select.querySelectorAll("option").length : 0;
  check(options >= 1, `market selector lists capture markets (got ${options})`);

  const title = textOf("market-title") || "";
  check(title.length > 0, `market title rendered (got: "${title.slice(0, 60)}")`);

  const meta = textOf("market-meta") || "";
  check(meta.includes("KX"), `market meta carries the ticker (got: "${meta.slice(0, 90)}")`);

  const stats = doc.querySelectorAll("#chart-stats .stat").length;
  check(stats >= 4, `chart stats rendered (got ${stats})`);

  const ladderRows = doc.querySelectorAll("#ladder .ladder-row").length;
  check(ladderRows >= 2, `order-book ladder shows resting levels (got ${ladderRows} rows)`);
  const ladderMeta = textOf("ladder-meta") || "";
  check(ladderMeta.includes("real demo book"), `ladder labelled as the real book (got: "${ladderMeta.slice(0, 80)}")`);

  const feedItems = doc.querySelectorAll("#jump-feed .feed-item").length;
  check(feedItems >= 1, `jump feed carries the capture's >= $0.10 moves (got ${feedItems})`);
  const feedText = textOf("jump-feed") || "";
  check(feedText.includes("cause unverified"), "jumps stay cause-unverified");
  check(feedText.includes("market record"), "jumps link the exchange market record");

  const lifecycle = textOf("event-state") || "";
  check(/open|resolved/i.test(lifecycle), `event lifecycle states open/resolved (got: "${lifecycle.slice(0, 90)}")`);

  const note = textOf("chart-note") || "";
  check(note.length > 0 && note.includes("capture"), "chart note explains the capture cadence");

  const feedNote = textOf("feed-note") || "";
  check(feedNote.includes("data/kalshi_sports.json"), "honesty note names the capture file");
}

/* ---- LIVE schema-v2 integrity scenario ---------------------------------
 * The parent renders the repository capture above, then launches this same
 * guard against an isolated synthetic-primary/LIVE-fallback fixture. This
 * exercises the actual page JavaScript rather than duplicating its formulas.
 */
if (process.env.KALSHI_INTEGRITY_CHILD === "1") {
  const statValue = (label) => {
    const card = Array.from(doc.querySelectorAll("#chart-stats .stat")).find(
      (el) => el.querySelector(".label")?.textContent === label);
    return card ? card.querySelector(".value")?.textContent : null;
  };
  check(expectedMode === "LIVE", "integrity fixture selects the LIVE tier");
  check(statValue("Midpoint (derived)") === "$0.460",
    `derived midpoint is labelled and valued from official quotes (got ${statValue("Midpoint (derived)")})`);
  check(statValue("Contracts at best ask") === "—",
    `missing ask depth renders unavailable, not zero (got ${statValue("Contracts at best ask")})`);
  check(statValue("Book liquidity") === "—",
    `incomplete book is not totaled as zero (got ${statValue("Book liquidity")})`);
  check(statValue("Jumps ≥ $0.10") === "0",
    "last-trade -> derived-mid basis change creates no jump marker");
  check((textOf("ladder-meta") || "").includes("unverified fields: yes_bid_size, yes_ask_size"),
    "ladder visibly names unverified depth fields");
  const marketLink = doc.querySelector("#event-state a[href='https://demo-api.kalshi.co/trade-api/v2/markets/KXTEST-MISSING']");
  check(Boolean(marketLink), "LIVE market links its official record for manual review");

  const select = doc.getElementById("market-select");
  check(Boolean(select && select.options.length === 2), "integrity fixture lists both markets");
  if (select && select.options.length === 2) {
    select.value = "1";
    select.dispatchEvent(new dom.window.Event("change"));
    check(statValue("Last price") === "$0.500",
      `official last trade remains distinct (got ${statValue("Last price")})`);
    check(statValue("Contracts at best ask") === "0",
      `observed zero ask depth remains zero (got ${statValue("Contracts at best ask")})`);
    check(statValue("Book liquidity") === "$0",
      `observed zero complete book totals zero (got ${statValue("Book liquidity")})`);
    check((textOf("ladder") || "").includes("observed zero"),
      "zero-depth ladder explains that no positive resting depth is displayed");
  }
  const values = Array.from(doc.querySelectorAll("#chart-stats .value")).map((el) => el.textContent);
  check(!values.includes("100"), "no stat fabricates the legacy 100-contract default");
} else {
  const dir = await mkdtemp(path.join(tmpdir(), "kalshi-live-integrity-"));
  const syntheticPath = path.join(dir, "synthetic.json");
  const livePath = path.join(dir, "live.json");
  const ts0 = "2026-12-17T00:00:00Z";
  const ts1 = "2026-12-17T00:10:00Z";
  const source = "https://demo-api.kalshi.co/trade-api/v2/markets?status=open";
  const point = (ts, price, basis, lastTrade) => ({
    schema_version: 2, ts, yes_price: price, last_trade: lastTrade,
    price_basis: basis, is_derived: basis === "derived_mid",
    yes_bid: 0.45, yes_ask: 0.47, yes_bid_size: null, yes_ask_size: null,
    contracts_available: null, source,
  });
  const integrityLive = {
    schema_version: 2,
    generated_at: ts1,
    data_class: "LIVE",
    source,
    markets: [
      {
        schema_version: 2,
        market_ticker: "KXTEST-MISSING",
        event_ticker: "KXTEST",
        title: "Missing depth and mixed basis fixture",
        category: "test",
        window: { from: ts0, to: ts1, ticks: 2 },
        last: point(ts1, 0.46, "derived_mid", null),
        last_trade: null,
        reference_price: 0.46,
        price_basis: "derived_mid",
        book: {
          levels: [], best_bid: null, best_ask: null,
          best_bid_size: null, best_ask_size: null, spread: 0.02,
          complete: false,
          quotes: { yes_bid: 0.45, yes_ask: 0.47, yes_bid_size: null, yes_ask_size: null },
        },
        prices: [point(ts0, 0.35, "last_trade", 0.35), point(ts1, 0.46, "derived_mid", null)],
        jumps: [],
        source,
        market_url: "https://demo-api.kalshi.co/trade-api/v2/markets/KXTEST-MISSING",
        unverified_fields: ["yes_bid_size", "yes_ask_size"],
        no_quote_fields: [],
      },
      {
        schema_version: 2,
        market_ticker: "KXTEST-ZERO",
        event_ticker: "KXTEST",
        title: "Observed zero depth fixture",
        category: "test",
        window: { from: ts1, to: ts1, ticks: 1 },
        last: { ...point(ts1, 0.50, "last_trade", 0.50),
          yes_bid: 0.49, yes_ask: 0.51, yes_bid_size: 0, yes_ask_size: 0,
          contracts_available: 0 },
        last_trade: 0.50,
        reference_price: 0.50,
        price_basis: "last_trade",
        book: {
          levels: [{ bid_price: 0.49, bid_contracts: 0, ask_price: 0.51, ask_contracts: 0 }],
          best_bid: 0.49, best_ask: 0.51, best_bid_size: 0, best_ask_size: 0,
          spread: 0.02, complete: true,
          quotes: { yes_bid: 0.49, yes_ask: 0.51, yes_bid_size: 0, yes_ask_size: 0 },
        },
        prices: [{ ...point(ts1, 0.50, "last_trade", 0.50),
          yes_bid: 0.49, yes_ask: 0.51, yes_bid_size: 0, yes_ask_size: 0,
          contracts_available: 0 }],
        jumps: [],
        source,
        market_url: "https://demo-api.kalshi.co/trade-api/v2/markets/KXTEST-ZERO",
        unverified_fields: [],
        no_quote_fields: [],
      },
    ],
  };
  await writeFile(syntheticPath, JSON.stringify({ data_class: "SYNTHETIC", markets: [] }));
  await writeFile(livePath, JSON.stringify(integrityLive));
  const child = spawnSync(process.execPath, [fileURLToPath(import.meta.url)], {
    env: { ...process.env,
      KALSHI_SPORTS_FIXTURE: syntheticPath,
      KALSHI_LIVE_FIXTURE: livePath,
      KALSHI_INTEGRITY_CHILD: "1",
    },
    encoding: "utf8",
  });
  if (child.stdout) process.stdout.write(child.stdout);
  if (child.stderr) process.stderr.write(child.stderr);
  check(child.status === 0, "headless LIVE null/zero/derived/basis integrity scenario");
}

console.log(failures ? `\n${failures} assertion(s) failed` : "\nkalshi.html renders the correct feed tier and preserves null/zero/basis integrity");
process.exit(failures ? 1 : 0);
