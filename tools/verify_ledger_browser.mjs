/* Independent browser-side ledger verification, run in jsdom.
 *
 * Loads docs/ledger.html exactly as published, clicks "Verify in this browser", and prints the
 * verdict. This is the same code path a human triggers on the live site: WebCrypto SHA-256 over
 * canonical JSON, recomputed entry by entry, compared against the published payload hashes and
 * chain links.
 *
 *   node tools/verify_ledger_browser.mjs      # exit 0 = every entry matched
 */
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { webcrypto } from "node:crypto";

const here = path.dirname(fileURLToPath(import.meta.url));
const docs = path.resolve(here, "..", "docs");

let JSDOM;
try {
  ({ JSDOM } = await import("jsdom"));
} catch {
  console.error("jsdom is not installed: run `npm install jsdom` first");
  process.exit(2);
}

async function fileFetch(input) {
  const clean = String(typeof input === "string" ? input : input.url).split("?")[0].replace(/^\.\//, "");
  try {
    const t = await readFile(path.join(docs, clean), "utf8");
    return { ok: true, status: 200, async json() { return JSON.parse(t); }, async text() { return t; } };
  } catch {
    return { ok: false, status: 404, async json() { throw new Error("404 " + clean); }, async text() { return ""; } };
  }
}

const dom = new JSDOM(await readFile(path.join(docs, "ledger.html"), "utf8"), {
  url: "file://" + path.join(docs, "ledger.html"),
  runScripts: "dangerously",
  resources: "usable",
  pretendToBeVisual: true,
  beforeParse(window) {
    window.fetch = fileFetch;
    Object.defineProperty(window, "crypto", { value: webcrypto, configurable: true });
    const noop = () => {};
    const ctx = new Proxy(
      { measureText: () => ({ width: 8 }), setLineDash: noop, roundRect: noop },
      { get: (t, k) => (k in t ? t[k] : noop), set: (t, k, v) => ((t[k] = v), true) },
    );
    window.HTMLCanvasElement.prototype.getContext = () => ctx;
    if (!window.ResizeObserver) window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
  },
});

await new Promise((r) => setTimeout(r, 900));
const btn = dom.window.document.getElementById("verify-btn");
if (!btn) {
  console.error("verify button not found — the page did not finish rendering");
  process.exit(1);
}
btn.click();
await new Promise((r) => setTimeout(r, 1500));

const verdict = (dom.window.document.getElementById("verify-result").textContent || "").trim();
console.log(verdict || "(no verdict rendered)");
const ok = /recomputed in your browser and matched/.test(verdict);
console.log(ok ? "\nPASS: browser recomputation matches the published chain" : "\nFAIL: browser recomputation disagrees");
process.exit(ok ? 0 : 1);
