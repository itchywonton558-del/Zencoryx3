/* Render each namespaced Signal Desk page in jsdom without external network access.
 *
 * Requires jsdom (installed by the repository CI workflow). Static JSON requests are
 * served from the checkout; no Kalshi endpoint or third-party source is contacted.
 */
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const pages = [
  "signal-desk.html", "signal-events.html", "signal-projection.html", "signal-betting.html",
  "signal-strategies.html", "signal-portfolio.html", "signal-injuries.html",
  "signal-research.html", "signal-sources.html", "signal-suggestions.html", "signal-review.html",
];

let JSDOM;
try {
  ({ JSDOM } = await import("jsdom"));
} catch {
  console.error("jsdom is not installed: run `npm install --no-save jsdom` first");
  process.exit(2);
}

const script = await readFile(path.join(root, "assets/site.js"), "utf8");

function createLocalFetch(deniedRequests) {
  return async function localFetch(input) {
    const url = new URL(typeof input === "string" ? input : input.url, "https://signal-desk.test/");
    if (url.origin !== "https://signal-desk.test") {
      deniedRequests.push(url.href);
      return { ok: false, status: 451, async json() { throw new Error("external request blocked by smoke harness"); } };
    }
    const target = path.resolve(root, `.${decodeURIComponent(url.pathname)}`);
    if (!target.startsWith(root + path.sep)) {
      return { ok: false, status: 403, async json() { throw new Error("unsafe local path"); } };
    }
    try {
      const text = await readFile(target, "utf8");
      return { ok: true, status: 200, async json() { return JSON.parse(text); }, async text() { return text; } };
    } catch {
      return { ok: false, status: 404, async json() { throw new Error(`404 ${url.pathname}`); } };
    }
  };
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let failures = 0;
for (const page of pages) {
  const errors = [];
  const deniedRequests = [];
  const dom = new JSDOM(await readFile(path.join(root, page), "utf8"), {
    url: `https://signal-desk.test/${page}`,
    runScripts: "outside-only",
    pretendToBeVisual: true,
    beforeParse(window) {
      window.fetch = createLocalFetch(deniedRequests);
      window.console.error = (...args) => errors.push(`console.error: ${args.join(" ")}`);
      window.addEventListener("error", (event) => errors.push(`error: ${event.message || event.error}`));
      window.addEventListener("unhandledrejection", (event) => errors.push(`rejection: ${event.reason?.message || event.reason}`));
      const noop = () => {};
      const context = new Proxy({}, { get: (_target, key) => key === "measureText" ? () => ({ width: 8 }) : noop, set: () => true });
      window.HTMLCanvasElement.prototype.getContext = () => context;
    },
  });

  dom.window.eval(script);
  // If DOMContentLoaded has not fired yet, the page script is waiting for it.
  dom.window.document.dispatchEvent(new dom.window.Event("DOMContentLoaded", { bubbles: true }));
  const deadline = Date.now() + 5000;
  while (!dom.window.document.querySelector("#app h1") && Date.now() < deadline) await wait(20);
  await wait(50);

  if (!dom.window.document.querySelector("#app h1")) errors.push("page heading did not render");
  if (deniedRequests.length) errors.push(`external fetch attempts were blocked: ${deniedRequests.join(", ")}`);
  if (!dom.window.document.querySelector("#site-header .main-nav")) errors.push("main navigation did not render");
  if (!dom.window.document.querySelector("#site-footer .footer")) errors.push("footer did not render");
  if (page === "signal-review.html") {
    const reviewText = dom.window.document.querySelector("#app")?.textContent || "";
    if (!reviewText.includes("Open flags: 10")) errors.push("review page open-flag count is not current");
    if (!reviewText.includes("Legacy synthetic runner refuses live mode") || !reviewText.includes("GUARDED")) {
      errors.push("resolved legacy-runner safety control is missing from the review page");
    }
  }

  if (errors.length) {
    failures += 1;
    console.log(`FAIL ${page}`);
    for (const error of errors.slice(0, 8)) console.log(`  - ${error}`);
  } else {
    const tables = dom.window.document.querySelectorAll("#app table").length;
    console.log(`ok   ${page}  tables=${tables}`);
  }
  dom.window.close();
}

console.log(failures ? `\n${failures} Signal Desk page(s) failed` : `\nall ${pages.length} Signal Desk pages rendered cleanly`);
process.exit(failures ? 1 : 0);
