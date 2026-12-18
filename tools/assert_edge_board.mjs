/* Behavioral contract for docs/edge-board.html and docs/data/edge_board.json.
 * Filesystem-only: no network, credentials, orders, or invented market values.
 */
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { webcrypto } from "node:crypto";

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "..");
const docs = path.join(root, "docs");
let JSDOM;
try {
  ({ JSDOM } = await import("jsdom"));
} catch {
  console.error("jsdom is not installed: run `npm install jsdom` first");
  process.exit(2);
}

const doc = JSON.parse(await readFile(path.join(docs, "data", "edge_board.json"), "utf8"));
const signalsSource = await readFile(path.join(root, "edgeboard", "signals.py"), "utf8");
let failures = 0;
const check = (ok, label) => {
  if (ok) console.log(`ok   ${label}`);
  else { console.log(`FAIL ${label}`); failures += 1; }
};

const required = ["nba", "nfl", "ncaaf", "ncaab", "ncaawb"];
const coverage = doc.league_coverage || [];
check(required.every((key) => coverage.some((row) => row.league === key)) && coverage.length === 5,
  "coverage contains exactly the five requested leagues");
for (const row of coverage) {
  const sourced = typeof row.source_url === "string" && row.source_url.startsWith("https://");
  const flagged = row.verified === false && row.status === "UNVERIFIED";
  check(sourced || flagged, `${row.league}: coverage row is sourced or explicitly UNVERIFIED`);
  check(Number.isInteger(row.capture_markets) && Number.isInteger(row.selected_markets),
    `${row.league}: observed-open and selected counts are separate integers`);
  if (row.status === "OBSERVED") {
    check(row.verified === true && row.games > 0 && row.player_props > 0,
      `${row.league}: OBSERVED requires sourced selected games and props`);
  }
  if (row.status === "PARTIAL") {
    check(sourced && row.verified === false && (row.games === 0 || row.player_props === 0),
      `${row.league}: PARTIAL names a missing selected kind`);
  }
}
check((doc.totals || {}).player_props_published === 0,
  "no player prop is published while the exact DK comparison is unavailable");
check(signalsSource.includes('"draftkings_price_unverified"'),
  "prop gate has a named fail-closed blocker in the signal engine");
const propSignals = (doc.rows || []).filter((row) => row.kind === "prop")
  .flatMap((row) => row.signals || []);
for (const signal of propSignals) {
  check(signal.verdict === "blocked" && (signal.blockers || []).some(
    (blocker) => blocker.code === "draftkings_price_unverified"),
  `${signal.spec_id}: prop signal is blocked on the DK gate`);
}
console.log(`ok   evaluated ${propSignals.length} fired prop signal(s) in the committed document`);

const errors = [];
const dom = new JSDOM(await readFile(path.join(docs, "edge-board.html"), "utf8"), {
  url: pathToFileURL(path.join(docs, "edge-board.html")).href,
  runScripts: "dangerously",
  resources: "usable",
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = async (input) => {
      const url = typeof input === "string" ? input : input.url;
      const clean = url.split("?")[0].replace(/^\.\//, "");
      const text = await readFile(path.join(docs, clean), "utf8");
      return {
        ok: true,
        status: 200,
        async json() { return JSON.parse(text); },
        async text() { return text; },
      };
    };
    Object.defineProperty(window, "crypto", { value: webcrypto, configurable: true });
    window.console.error = (...args) => errors.push(args.join(" "));
    window.addEventListener("error", (event) => errors.push(event.message));
    window.addEventListener("unhandledrejection", (event) => errors.push(String(event.reason)));
  },
});
await new Promise((resolve) => {
  if (dom.window.document.readyState === "complete") resolve();
  else {
    dom.window.addEventListener("load", resolve);
    setTimeout(resolve, 1500);
  }
});
await new Promise((resolve) => setTimeout(resolve, 500));
const rendered = dom.window.document;
check(errors.length === 0, `page renders without script errors${errors.length ? `: ${errors.join("; ")}` : ""}`);
check(!(rendered.body.textContent || "").includes("Could not load data"), "page has no data-error banner");
const coverageRows = [...rendered.querySelectorAll("#league-coverage-table tbody tr")];
check(coverageRows.length === 5, `coverage table renders five rows (got ${coverageRows.length})`);

const quoteIndex = (doc.rows || []).findIndex((row) => {
  const quote = row.quote || {};
  return Number.isFinite(quote.yes_bid) && Number.isFinite(quote.yes_ask);
});
check(quoteIndex >= 0, "committed document has a numeric two-sided quote for formatter verification");
if (quoteIndex >= 0) {
  const quote = doc.rows[quoteIndex].quote;
  const expected = `$${Number(quote.yes_bid).toFixed(2)} / $${Number(quote.yes_ask).toFixed(2)}`;
  const rows = [...rendered.querySelectorAll("#market-table tbody tr")];
  const text = rows[quoteIndex] ? rows[quoteIndex].textContent : "";
  check(text.includes(expected), `market row ${quoteIndex} renders dollar quote ${expected} (got: ${text.slice(0, 180)})`);
}

console.log(failures ? `\n${failures} assertion(s) failed` : "\nedge-board.html coverage, units and prop gate verified");
process.exit(failures ? 1 : 0);
