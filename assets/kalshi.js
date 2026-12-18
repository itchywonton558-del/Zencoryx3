// Kalshi dashboard (demo). Data sources, in order of trust:
//  1. data/site/kalshi/state.json  — last snapshot written by the scheduled job (public API, server side)
//  2. data/site/kalshi/ticks.jsonl — every recorded price change (drives the price chart + jump alerts)
//  3. live demo API (browser) — used only for the order book, if CORS allows it
// Prices are in cents (1c = $0.01). Authenticated data never reaches the browser.
const LIVE_API = "https://demo-api.kalshi.co/trade-api/v2";
const STATE = "data/site/kalshi/state.json";
const TICKS = "data/site/kalshi/ticks.jsonl";
const PAPER = "data/site/paper_summary.json";
const JUMP_CENTS = 10;
let state = {}, ticks = [], selected = null, windowSec = 3600, paused = false, snapshotAt = null;

async function getJSON(url) { const r = await fetch(url, { cache: "no-store" }); if (!r.ok) throw new Error(r.status); return r.json(); }
async function getLines(url) {
  const r = await fetch(url, { cache: "no-store" }); if (!r.ok) throw new Error(r.status);
  return (await r.text()).split("\n").filter(l => l.trim()).map(l => JSON.parse(l));
}
function setStatus(msg, cls) { const el = document.getElementById("status"); if (el) { el.textContent = msg; el.className = cls; } }
function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
function fmt(c) { return c == null ? "—" : `$${(c / 100).toFixed(2)}`; }
function topicOf(m) { return m.topic || (m.event_ticker || m.ticker || "").split("-")[0] || "Other"; }

async function loadAll() {
  try {
    const s = await getJSON(STATE);
    state = s; // keyed by ticker
    snapshotAt = Object.values(s).reduce((mx, r) => (r.ts > mx ? r.ts : mx), "");
    setStatus(`Snapshot ${snapshotAt} · ${Object.keys(s).length} quoted markets · refreshed by scheduled job`, "ok");
  } catch (e) {
    setStatus("No market snapshot yet (data/site/kalshi/state.json missing). The scheduled job writes it.", "bad");
  }
  try { ticks = await getLines(TICKS); } catch (e) { ticks = []; }
  renderTopics(); renderTable(); renderPaper(); renderAllJumps(); renderPortfolio();
  if (selected) selectMarket(selected);
}

function markets() { return Object.values(state); }

function renderTopics() {
  const el = document.getElementById("topics"); if (!el) return;
  const counts = {};
  markets().forEach(m => { const t = topicOf(m); counts[t] = (counts[t] || 0) + 1; });
  el.innerHTML = Object.keys(counts).sort().map(t =>
    `<span class="chip" data-t="${esc(t)}">${esc(t)} (${counts[t]})</span>`).join("") || "";
  el.querySelectorAll(".chip").forEach(c => c.onclick = () => {
    el.querySelectorAll(".chip").forEach(x => x.classList.remove("on"));
    c.classList.add("on"); renderTable(c.dataset.t);
  });
}

function jumpsFor(ticker) {
  const rows = ticks.filter(t => t.ticker === ticker && t.last != null);
  const out = [];
  for (let i = 1; i < rows.length; i++) {
    const d = rows[i].last - rows[i - 1].last;
    if (Math.abs(d) >= JUMP_CENTS) out.push({ ts: rows[i].ts, delta: d, title: rows[i].title });
  }
  return out;
}

function renderTable(topic) {
  const el = document.getElementById("markets"); if (!el) return;
  const rows = markets().filter(m => !topic || topicOf(m) === topic)
    .sort((a, b) => (b.volume || 0) - (a.volume || 0)).slice(0, 300)
    .map(m => `<tr data-tk="${esc(m.ticker)}" class="${m.ticker === selected ? "sel" : ""}">
      <td>${esc(m.title || m.ticker)}</td><td>${esc(topicOf(m))}</td>
      <td>${fmt(m.last)}</td><td>${fmt(m.yes_bid)} / ${fmt(m.yes_ask)}</td>
      <td>${m.yes_ask_size ?? "—"} / ${m.no_ask_size ?? "—"}</td>
      <td>${m.volume ?? "—"}</td><td>${esc(m.result || m.status || "—")}</td>
      <td><a href="${LIVE_API}/markets/${encodeURIComponent(m.ticker)}" target="_blank" rel="noopener">demo API market</a> <span class="mut">(snapshot: data/site/kalshi/state.json)</span></td></tr>`).join("");
  el.innerHTML = rows || `<tr><td colspan="8" class="mut">No markets in snapshot.</td></tr>`;
  el.querySelectorAll("tr[data-tk]").forEach(tr => tr.onclick = () => selectMarket(tr.dataset.tk));
}

function selectMarket(ticker) {
  selected = ticker;
  const m = state[ticker] || {};
  document.getElementById("selTitle").textContent = m.title || ticker;
  drawChart(); renderJumps(ticker); loadOrderbook(ticker);
}

function drawChart() {
  const cv = document.getElementById("chart"); if (!cv || !selected) return;
  const ctx = cv.getContext("2d");
  const W = cv.width = cv.clientWidth * 2, H = cv.height = 560;
  ctx.clearRect(0, 0, W, H);
  const rows = ticks.filter(t => t.ticker === selected && t.last != null);
  const nowSec = rows.length ? Date.parse(rows[rows.length - 1].ts) / 1000 : Date.now() / 1000;
  const pts = rows.map(r => ({ t: Date.parse(r.ts) / 1000, p: r.last })).filter(p => p.t >= nowSec - windowSec);
  ctx.fillStyle = "#8b949e"; ctx.font = "20px sans-serif";
  if (pts.length < 2) { ctx.fillText("Not enough recorded price changes in this window yet.", 40, 60); return; }
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
  const ys = pts.map(p => p.p), y0 = Math.max(0, Math.min(...ys) - 2), y1 = Math.min(100, Math.max(...ys) + 2);
  const X = t => 60 + (t - t0) / Math.max(t1 - t0, 1) * (W - 90);
  const Y = p => H - 40 - (p - y0) / Math.max(y1 - y0, 1) * (H - 80);
  ctx.strokeStyle = "#30363d"; ctx.beginPath();
  for (let i = 0; i <= 4; i++) { const y = 40 + i * (H - 80) / 4; ctx.moveTo(60, y); ctx.lineTo(W - 20, y); }
  ctx.stroke();
  ctx.strokeStyle = "#58a6ff"; ctx.lineWidth = 3; ctx.beginPath();
  pts.forEach((p, i) => i ? ctx.lineTo(X(p.t), Y(p.p)) : ctx.moveTo(X(p.t), Y(p.p)));
  ctx.stroke();
  ctx.fillStyle = "#8b949e";
  ctx.fillText(`${Math.round(y1)}¢`, 2, 44); ctx.fillText(`${Math.round(y0)}¢`, 2, H - 40);
  ctx.fillText(new Date(t0 * 1000).toLocaleString(), 60, H - 8);
  ctx.fillText(new Date(t1 * 1000).toLocaleString(), W - 330, H - 8);
  ctx.fillText("x: time (recorded changes) · y: last traded price (¢)", 60, 24);
}

function renderJumps(ticker) {
  const el = document.getElementById("jumps"); if (!el) return;
  const j = jumpsFor(ticker);
  el.innerHTML = j.length ? j.map(x => {
    const q = encodeURIComponent((x.title || ticker) + " news");
    return `<div>⚠️ ${esc(new Date(x.ts).toLocaleString())} — move ${x.delta > 0 ? "+" : ""}${x.delta.toFixed(0)}¢ ·
      <a href="https://www.google.com/search?q=${q}" target="_blank" rel="noopener">search news (not verified)</a></div>`;
  }).join("") : `<span class="mut">No ≥ ${JUMP_CENTS}¢ recorded moves for this market.</span>`;
}

async function loadOrderbook(ticker) {
  const el = document.getElementById("book"); if (!el) return;
  try {
    const j = await getJSON(`${LIVE_API}/markets/${ticker}/orderbook?depth=10`);
    const ob = j.orderbook || j.orderbook_fp || {};
    const row = (side, arr) => (arr || []).map(([p, q]) => `<tr><td>${side}</td><td>${p}</td><td>${q}</td><td><a href="${LIVE_API}/markets/${encodeURIComponent(ticker)}/orderbook" target="_blank" rel="noopener">demo API orderbook</a></td></tr>`).join("");
    el.innerHTML = (row("yes bid", ob.yes || ob.yes_dollars) + row("no bid", ob.no || ob.no_dollars)) ||
      `<tr><td colspan="4" class="mut">Empty book.</td></tr>`;
  } catch (e) {
    const m = state[ticker] || {};
    el.innerHTML = `<tr><td>top of book (snapshot)</td><td>YES ${fmt(m.yes_ask)} ask</td><td>${m.yes_ask_size ?? "—"} YES · ${m.no_ask_size ?? "—"} NO</td><td>data/site/kalshi/state.json</td></tr>
      <tr><td colspan="4" class="mut">Full depth needs the live API from the browser (blocked here). Showing top-of-book from the snapshot.</td></tr>`;
  }
}

function renderAllJumps() {
  const el = document.getElementById("allJumps"); if (!el) return;
  const cutoff = Date.now() / 1000 - 86400;
  const byTicker = {};
  ticks.forEach(t => { if (t.ticker && t.last != null) (byTicker[t.ticker] = byTicker[t.ticker] || []).push(t); });
  const out = [];
  Object.entries(byTicker).forEach(([tk, rows]) => {
    rows.sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
    for (let i = 1; i < rows.length; i++) {
      const t = Date.parse(rows[i].ts) / 1000;
      if (!(t >= cutoff)) continue;
      const d = rows[i].last - rows[i - 1].last;
      if (Math.abs(d) >= JUMP_CENTS) out.push({ tk, ts: rows[i].ts, t, delta: d, title: rows[i].title });
    }
  });
  out.sort((a, b) => b.t - a.t);
  el.innerHTML = out.length ? out.slice(0, 25).map(x => {
    const q = encodeURIComponent((x.title || x.tk) + " news");
    return `<div>⚠️ ${esc(new Date(x.ts).toLocaleString())} · <b>${esc(x.title || x.tk)}</b> · move ${x.delta > 0 ? "+" : ""}${x.delta.toFixed(0)}¢ ·
      <a href="${LIVE_API}/markets/${encodeURIComponent(x.tk)}" target="_blank" rel="noopener">market</a> ·
      <a href="https://www.google.com/search?q=${q}" target="_blank" rel="noopener">search news (not verified)</a></div>`;
  }).join("") : `<span class="mut">No ≥ ${JUMP_CENTS}¢ moves recorded in the last 24 h.</span>`;
}

const DEMO_SUMMARY = "data/demo/summary.json";
async function renderPortfolio() {
  const el = document.getElementById("portfolio"); if (!el) return;
  try {
    const s = await getJSON(DEMO_SUMMARY);
    const won = s.won ?? "—", total = s.trades_total ?? "—";
    const gate = s.gate_status || (s.gates && s.gates.status) || "—";
    const pf = (s.portfolio && !s.portfolio.error) ? s.portfolio : null;
    const pfLine = pf
      ? `balance <b>$${((pf.balance_dollars ?? (pf.balance_cents ?? 0) / 100)).toFixed(2)}</b>` +
        (pf.portfolio_value_cents != null ? ` · open value $${(pf.portfolio_value_cents / 100).toFixed(2)}` : "") +
        (Array.isArray(pf.positions) ? ` · positions ${pf.positions.length}` : "")
      : `balance — <span class="mut">(latest pass was keyless; a signed cycle refreshes the snapshot)</span>`;
    el.innerHTML = `<p>Strategy <b>${esc(s.strategy_id || "—")}</b> · generated ${esc(s.generated_at || "—")} ·
      orders ${total} · settled <b>${s.settled_total ?? 0}</b> (won ${won}) ·
      settled net P&amp;L <b>$${(s.net_pnl_usd_settled ?? 0).toFixed(2)}</b> · open ${s.open_total ?? 0} ·
      gate: <b>${esc(gate)}</b></p>
      <p>${pfLine}</p>
      <p class="mut">Ledger ${s.ledger?.entries ?? "—"} entries, head <code>${esc(String(s.ledger?.head || "").slice(0, 12))}…</code>,
      verifies ${s.ledger?.verifies ? "✓" : "—"}. <a href="demo-trades.html">Per-order ledger →</a></p>
      <p class="mut">${esc(s.disclaimer || "")}</p>`;
  } catch (e) {
    el.innerHTML = `<span class="mut">No demo summary yet (<code>data/demo/summary.json</code> is written by the demo cycle).</span>`;
  }
}

async function renderPaper() {
  const el = document.getElementById("paper"); if (!el) return;
  try {
    const s = await getJSON(PAPER);
    const topics = Object.entries(s.by_topic || {}).map(([t, b]) =>
      `<tr><td>${esc(t)}</td><td>${b.entries}</td><td>${b.settled}</td><td>${b.open}</td><td>${(b.net_pnl_cents / 100).toFixed(2)}</td></tr>`).join("");
    el.innerHTML = `<p>Strategy <b>${esc(s.strategy_id)}</b> · updated ${esc(s.generated_at)} · gate: <b>${esc(s.gates.status)}</b> (needs ${s.gates.min_settled_bets} settled)</p>
      <p>Entries ${s.entries_total} · settled ${s.settled_total} · open ${s.open_total} · settled net P&amp;L $${(s.net_pnl_cents_settled / 100).toFixed(2)} · open MTM vs bid $${(s.open_mtm_cents_vs_bid / 100).toFixed(2)}</p>
      <table><thead><tr><th>Topic</th><th>Entries</th><th>Settled</th><th>Open</th><th>Net P&amp;L ($)</th></tr></thead><tbody>${topics || '<tr><td colspan="5" class="mut">No paper entries yet — a fade needs a ≥10¢ recorded move between two snapshots.</td></tr>'}</tbody></table>
      <p class="mut">${esc(s.disclaimer)}</p>`;
  } catch (e) { el.innerHTML = `<span class="mut">Paper summary not available yet.</span>`; }
}

document.addEventListener("DOMContentLoaded", () => {
  const win = document.getElementById("window");
  if (win) win.onchange = () => { windowSec = +win.value; drawChart(); };
  const pause = document.getElementById("pause");
  if (pause) pause.onclick = () => { paused = !paused; pause.textContent = paused ? "Resume" : "Pause"; };
  loadAll();
  setInterval(() => { if (!paused) loadAll(); }, 60000);
});
