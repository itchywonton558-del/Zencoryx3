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
import { readFile } from "node:fs/promises";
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

console.log(failures ? `\n${failures} assertion(s) failed` : "\nkalshi.html renders the correct feed tier");
process.exit(failures ? 1 : 0);
