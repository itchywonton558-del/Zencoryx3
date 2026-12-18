/* Render guard for docs/live-sports.html.
 *
 * tools/smoke_pages.mjs only fails on a thrown error or the "Could not load data" banner. That
 * misses the failure mode this page actually had: a render path that quietly fell back to the
 * empty state while every table still existed. This script requires ROWS.
 *
 * It renders the page against the synthetic fixture written by tools/fixture_kalshi_sports.py and
 * asserts that the game table, the prop table, the jump table and the resolution table each carry
 * at least one data row, and that the prop row shows its line.
 *
 *   python3 tools/fixture_kalshi_sports.py --out /tmp/kalshi-fixture.json
 *   KALSHI_SPORTS_FIXTURE=/tmp/kalshi-fixture.json node tools/assert_live_sports.mjs
 *
 * The environment override redirects only data/kalshi_sports.json reads. It does not
 * overwrite the committed capture.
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

let JSDOM;
try {
  ({ JSDOM } = await import("jsdom"));
} catch {
  console.error("jsdom is not installed: run `npm install jsdom` first");
  process.exit(2);
}

const page = path.join(docs, "live-sports.html");
const document_ = JSON.parse(await readFile(capturePath, "utf8"));
if ((document_.markets || []).length === 0) {
  console.error(
    `${capturePath} has no markets — run tools/fixture_kalshi_sports.py --out <path> first ` +
      "(or, if you intended to test the committed placeholder, this guard has nothing to assert)",
  );
  process.exit(2);
}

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
const dom_ = dom.window.document;

function rowsOf(id) {
  const host = dom_.getElementById(id);
  if (!host) return { host: null, rows: [] };
  return {
    host,
    rows: [...host.querySelectorAll("tbody tr")].filter((tr) => !tr.classList.contains("empty-row")),
  };
}

const checks = [
  ["market-table", 1, "game markets"],
  ["prop-table", 1, "player props"],
  ["jump-table", 1, "jumps"],
  ["resolution-table", 1, "resolutions"],
  ["flag-table", 1, "flagged items"],
  ["question-table", 1, "open questions"],
];

let failures = 0;
for (const [id, minimum, label] of checks) {
  const { host, rows } = rowsOf(id);
  if (!host) {
    console.log(`FAIL ${label}: #${id} is missing from the page`);
    failures += 1;
    continue;
  }
  if (rows.length < minimum) {
    console.log(`FAIL ${label}: #${id} rendered ${rows.length} row(s), expected at least ${minimum}`);
    failures += 1;
    continue;
  }
  console.log(`ok   ${label}: ${rows.length} row(s)`);
}

// The prop row must show the line, not just the ticker: that is the whole point of a prop.
const propTable = dom_.getElementById("prop-table");
if (propTable) {
  const text = propTable.textContent || "";
  if (!text.includes("over ") && !text.includes("under ")) {
    console.log('FAIL player props: no row shows a line ("over"/"under")');
    failures += 1;
  } else {
    console.log("ok   player props show their line");
  }
}

// A resolved row must state YES or NO, and never a blank.
const resolutionTable = dom_.getElementById("resolution-table");
if (resolutionTable) {
  const text = resolutionTable.textContent || "";
  if (!text.includes("YES") || !text.includes("NO")) {
    console.log("FAIL resolutions: expected at least one YES and one NO row in the fixture");
    failures += 1;
  } else {
    console.log("ok   resolutions state yes and no");
  }
}

console.log(failures ? `\n${failures} assertion(s) failed` : "\nlive-sports.html renders populated tables");
process.exit(failures ? 1 : 0);
