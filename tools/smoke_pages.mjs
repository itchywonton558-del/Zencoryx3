/* Headless smoke test for the published pages.
 *
 * Renders every docs/*.html page in jsdom with a filesystem-backed fetch, then fails if a page
 * shows the "Could not load data" banner, throws, or logs an error. This catches the class of bug
 * that a link checker cannot see: a table renderer that throws on the first row and blanks a page.
 *
 *   node tools/smoke_pages.mjs            # all pages
 *   node tools/smoke_pages.mjs ledger.html
 *
 * Requires jsdom (npm i jsdom), which is a dev-only dependency and is not committed.
 */
import { readFile, readdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { webcrypto } from "node:crypto";

const here = path.dirname(fileURLToPath(import.meta.url));
const docs = path.resolve(here, "..", "docs");
// Optional non-destructive fixture channel used by the scheduled capture job.
// Only the sports-capture request is redirected; every other page asset and data
// file still comes from docs/. The committed capture is never overwritten.
const captureFixture = process.env.KALSHI_SPORTS_FIXTURE
  ? path.resolve(process.env.KALSHI_SPORTS_FIXTURE)
  : null;

let JSDOM;
try {
  ({ JSDOM } = await import("jsdom"));
} catch {
  console.error("jsdom is not installed: run `npm install jsdom` first");
  process.exit(2);
}

const only = process.argv.slice(2);
const pages = (await readdir(docs))
  .filter((f) => f.endsWith(".html"))
  .filter((f) => (only.length ? only.includes(f) : true))
  .sort();

async function fileFetch(input) {
  const url = typeof input === "string" ? input : input.url;
  const clean = url.split("?")[0].replace(/^\.\//, "");
  const target = captureFixture && clean === "data/kalshi_sports.json"
    ? captureFixture
    : path.join(docs, clean);
  if (!existsSync(target)) {
    return { ok: false, status: 404, async json() { throw new Error("404 " + clean); } };
  }
  const text = await readFile(target, "utf8");
  return {
    ok: true,
    status: 200,
    async json() { return JSON.parse(text); },
    async text() { return text; },
  };
}


/* jsdom has no canvas; give PriceChart a no-op 2D context so the page's own logic still runs. */
function installCanvasStub(window) {
  const noop = () => {};
  const gradient = { addColorStop: noop };
  const ctx = new Proxy(
    { canvas: null, measureText: () => ({ width: 8 }), createLinearGradient: () => gradient,
      createRadialGradient: () => gradient, getImageData: () => ({ data: [] }),
      setLineDash: noop, roundRect: noop },
    { get: (t, k) => (k in t ? t[k] : noop), set: (t, k, v) => ((t[k] = v), true) },
  );
  window.HTMLCanvasElement.prototype.getContext = function () { return ctx; };
  if (!window.ResizeObserver) {
    window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  }
}

let failures = 0;
for (const page of pages) {
  const errors = [];
  const dom = new JSDOM(await readFile(path.join(docs, page), "utf8"), {
    url: pathToFileURL(path.join(docs, page)).href,
    runScripts: "dangerously",
    resources: "usable",   // load assets/js/*.js from disk
    pretendToBeVisual: true,
    beforeParse(window) {
      window.fetch = fileFetch;
      try {
        Object.defineProperty(window, "crypto", { value: webcrypto, configurable: true });
      } catch {
        if (!window.crypto || !window.crypto.subtle) {
          Object.defineProperty(window.crypto, "subtle", { value: webcrypto.subtle, configurable: true });
        }
      }
      installCanvasStub(window);
      window.console.error = (...a) => errors.push("console.error: " + a.join(" "));
      window.addEventListener("error", (e) => errors.push("error: " + (e.message || e.error)));
      window.addEventListener("unhandledrejection", (e) => errors.push("rejection: " + (e.reason && e.reason.message || e.reason)));
    },
  });

  // wait for the external scripts, then let the fetch→render chain settle
  await new Promise((r) => {
    if (dom.window.document.readyState === "complete") return r();
    dom.window.addEventListener("load", r);
    setTimeout(r, 1200);
  });
  await new Promise((r) => setTimeout(r, 450));

  const body = dom.window.document.body.textContent || "";
  const banner = body.includes("Could not load data");
  const emptyTables = [...dom.window.document.querySelectorAll("table")].filter(
    (t) => !t.querySelector("tbody tr"),
  ).length;

  const problems = [...errors];
  if (banner) problems.push('shows the "Could not load data" banner');
  if (problems.length) {
    failures += 1;
    console.log(`FAIL ${page}`);
    for (const p of problems.slice(0, 6)) console.log("   - " + p);
  } else {
    const tables = dom.window.document.querySelectorAll("table").length;
    const rows = dom.window.document.querySelectorAll("tbody tr").length;
    console.log(`ok   ${page}  tables=${tables} rows=${rows}${emptyTables ? " (empty tables: " + emptyTables + ")" : ""}`);
  }
  dom.window.close();
}

console.log(failures ? `\n${failures} page(s) failed` : `\nall ${pages.length} pages rendered cleanly`);
process.exit(failures ? 1 : 0);
