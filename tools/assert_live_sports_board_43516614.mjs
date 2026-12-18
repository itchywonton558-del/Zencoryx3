/* Offline regression guard for the live sports board (arena-43516614).
 *
 * The pure checks always run, even when jsdom is not installed. The optional
 * browser render uses the real page and a small synthetic capture; that capture
 * is test data only and is never written to docs/data or used as market evidence.
 */
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");
const docs = path.join(root, "docs");
const scriptPath = path.join(docs, "assets", "js", "live_sports.js");
const pagePath = path.join(docs, "live-sports.html");
const source = await readFile(scriptPath, "utf8");

let checks = 0;
const ok = (condition, label) => {
  assert.ok(condition, label);
  checks += 1;
  console.log(`ok   ${label}`);
};

// Install a test-only hook inside the existing IIFE. No production behavior is
// changed by this instrumentation; the callback is never fired in this VM.
const marker = '  document.addEventListener("DOMContentLoaded", () => {';
ok(source.includes(marker), "live_sports.js has the expected DOM-ready boundary");
const hook = "  globalThis.__liveSportsBoardTest = { depthSummary, sourcedCauses, historyPointCount, numberOrNull, size, WINDOWS };\n\n";
const instrumented = source.replace(marker, hook + marker);
const context = {
  console,
  window: {},
  document: { addEventListener() {} },
  Z: {},
  fetch: async () => { throw new Error("network is forbidden in this offline guard"); },
  setInterval: () => 1,
  clearInterval: () => {},
  setTimeout: () => 1,
  clearTimeout: () => {},
};
vm.createContext(context);
vm.runInContext(instrumented, context, { filename: scriptPath });
const api = context.__liveSportsBoardTest;
ok(api && typeof api.depthSummary === "function", "pure depth helper is available to the guard");

ok(api.numberOrNull(null) === null, "null stays null");
ok(api.numberOrNull("0.5") === null, "numeric-looking strings are not silently coerced");
ok(api.numberOrNull(0) === 0, "observed zero remains zero");
ok(api.size(null) === "—", "missing size renders as unavailable");
ok(api.size("bad") === "—", "invalid size renders as unavailable");

const incomplete = api.depthSummary([[0.4, 10], [0.5, null]], true);
ok(incomplete.complete === false && incomplete.total === null && incomplete.invalid === 1,
  "a missing level invalidates the depth total instead of becoming zero");
const missingSide = api.depthSummary([], false);
ok(missingSide.complete === false && missingSide.total === null,
  "a missing side is unavailable, not an observed empty book");
const observedZero = api.depthSummary([[0.4, 0]], true);
ok(observedZero.complete === true && observedZero.total === 0,
  "an explicitly observed zero depth remains zero");
const complete = api.depthSummary([[0.4, 2], [0.5, 3]], true);
ok(complete.complete === true && complete.total === 5, "complete levels sum exactly");
ok(api.historyPointCount({ A: [{}, {}], B: [{}] }) === 3, "history coverage is recomputed from arrays");
ok(api.historyPointCount({ A: null }) === 0, "malformed history is not assigned a fabricated point count");

ok(api.sourcedCauses({ possible_causes: [{ text: "unverified", url: "https://example.com" }] }).length === 0,
  "an unmarked cause is not promoted to verified");
ok(api.sourcedCauses({ possible_causes: [{ text: "bad scheme", url: "http://example.com", verified: true }] }).length === 0,
  "non-HTTPS cause sources are refused");
ok(api.sourcedCauses({ possible_causes: [{ text: "sourced review item", url: "https://example.com", verified: true }] }).length === 1,
  "an explicitly verified HTTPS possible cause is retained");
ok(api.WINDOWS.some((w) => w.label === "30s") && api.WINDOWS.some((w) => w.label === "1m") &&
  api.WINDOWS.some((w) => w.label === "1h"), "seconds, minutes, and hours windows remain available");

const html = await readFile(pagePath, "utf8");
ok(!html.includes("game logs that are not ingested"), "stale no-game-logs copy is removed");
ok(html.includes("Historical spot checks"), "old spot checks are explicitly historical");
ok(!source.includes("Number(r[1]) || 0"), "depth reduction no longer coerces missing sizes to zero");
ok(!source.includes("Five candidate series answered 404"), "stale hard-coded 404 narrative is removed");

// Optional real-page render. The pure checks above are the CI-safe baseline;
// this adds DOM-level assertions when the development jsdom dependency exists.
let JSDOM;
try {
  ({ JSDOM } = await import("jsdom"));
} catch {
  console.log("skip  jsdom render (pure offline checks passed)");
  console.log(`\n${checks} offline checks passed`);
  process.exit(0);
}

const noop = () => {};
const gradient = { addColorStop: noop };
const ctx = new Proxy(
  { measureText: () => ({ width: 8 }), createLinearGradient: () => gradient, setLineDash: noop, roundRect: noop },
  { get: (target, key) => (key in target ? target[key] : noop), set: (target, key, value) => ((target[key] = value), true) },
);
const ticker = "KXTEST-LIVE-SPORTS";
const capture = {
  generated_at: "2026-12-18T23:00:00Z",
  data_class: "LIVE",
  environment: "demo-test-fixture",
  counts: { markets_published: 1, resolutions: 0, requests: 1, requests_ok: 1, series_found: 1, series_checked: 1, history_points: 999 },
  leagues: [],
  markets: [{ ticker, title: "Test fixture", league: "nba", kind: "game", status: "active", yes_bid: 0.4, yes_ask: 0.5 }],
  history: { [ticker]: [{ t: 1797560000, px: 0.4, px_src: "trade" }, { t: 1797560060, px: 0.5, px_src: "mid" }] },
  liquidity: { [ticker]: { source: "orderbook", best_bid: 0.4, best_ask: 0.5, spread: 0.1, yes: [[0.4, 10], [0.5, null]], no: [[0.6, null]] } },
  jumps: [
    { ticker, league: "nba", t: 1797560060, from: 0.4, to: 0.5, delta: 0.1, px_src: "mid", api_market_url: "https://external-api.demo.kalshi.co/trade-api/v2/markets/KXTEST" },
    { ticker, league: "nba", t: 1797560120, from: 0.5, to: 0.4, delta: -0.1, px_src: "mid", api_market_url: "https://external-api.demo.kalshi.co/trade-api/v2/markets/KXTEST", possible_causes: [{ text: "test possible cause", url: "https://example.com/review", verified: true }] },
  ],
  resolutions: [], provenance: [], errors: [],
};
const dom = new JSDOM(html, {
  url: pathToFileURL(pagePath).href,
  runScripts: "dangerously",
  resources: "usable",
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = async (input) => {
      const name = String(input).split("?")[0].replace(/^\.\//, "");
      if (name === "data/kalshi_sports.json") {
        return { ok: true, status: 200, async json() { return capture; } };
      }
      const target = path.join(docs, name);
      const text = await readFile(target, "utf8");
      return { ok: true, status: 200, async json() { return JSON.parse(text); }, async text() { return text; } };
    };
    window.HTMLCanvasElement.prototype.getContext = () => ctx;
    window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
    // Do not attempt a real WebSocket connection in the test.
    window.WebSocket = undefined;
  },
});
await new Promise((resolve) => setTimeout(resolve, 700));
const document = dom.window.document;
const text = (id) => (document.getElementById(id)?.textContent || "");
ok(text("book-badge").includes("unverified"), "incomplete book is visibly marked unverified");
ok(text("ladder").includes("unavailable"), "incomplete book renders unavailable depth");
ok(!text("ladder").includes("0 contracts"), "incomplete book does not display a fabricated zero total");
ok(text("jump-table").includes("unverified"), "jump without a sourced cause stays unverified");
ok(text("jump-table").includes("test possible cause"), "explicitly verified possible cause is rendered");
ok(text("chart-note").includes("price basis"), "chart note exposes captured price-basis coverage");
ok(text("flag-table").includes("history count does not reconcile"), "capture count drift is visibly flagged");
dom.window.close();
console.log(`\n${checks} checks passed (including jsdom render)`);
