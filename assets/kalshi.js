// Live Kalshi dashboard logic. Tries the demo API directly (public market
// data); falls back to data/site/kalshi_snapshot.json produced by
// python/run_daily.py. Authenticated calls never run in the browser.
const API = "https://demo-api.kalshi.co/trade-api/v2";
const SNAPSHOT = "data/site/kalshi_snapshot.json";
let markets = [], history = {}, selected = null, windowSec = 3600, paused = false;

// API responses are external input. Escape all values before interpolating them
// into HTML; never allow a market title/topic/ticker to become executable markup.
function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[ch]);
}

async function loadMarkets() {
  try {
    const r = await fetch(`${API}/markets?status=open&limit=100`);
    if (!r.ok) throw new Error("api " + r.status);
    const j = await r.json();
    markets = j.markets || [];
    setStatus("Live from Kalshi demo API", "ok");
  } catch (e) {
    try {
      const r = await fetch(SNAPSHOT);
      const j = await r.json();
      markets = j.markets || [];
      setStatus("Snapshot from " + (j.generated_at || "unknown") + " (API unreachable from browser)", "warn");
    } catch (e2) {
      setStatus("No data: API unreachable and no snapshot. Run python/run_daily.py with network access.", "bad");
      markets = [];
    }
  }
  renderTopics(); renderTable();
}

function setStatus(msg, cls) {
  const el = document.getElementById("status");
  if (el) { el.textContent = msg; el.className = cls; }
}

function topicOf(m) { return m.category || m.series_ticker || "Other"; }

function renderTopics() {
  const topics = [...new Set(markets.map(topicOf))].sort();
  const el = document.getElementById("topics");
  if (!el) return;
  el.innerHTML = topics.map(t =>
    `<span class="chip" data-t="${escapeHTML(t)}">${escapeHTML(t)} (${markets.filter(m => topicOf(m) === t).length})</span>`).join("");
  el.querySelectorAll(".chip").forEach(c => c.onclick = () => {
    el.querySelectorAll(".chip").forEach(x => x.classList.remove("on"));
    c.classList.add("on");
    renderTable(c.dataset.t);
  });
}

function renderTable(topic) {
  const el = document.getElementById("markets");
  if (!el) return;
  const rows = markets.filter(m => !topic || topicOf(m) === topic)
    .map(m => `<tr data-tk="${escapeHTML(m.ticker)}">
      <td>${escapeHTML(m.title || m.ticker)}</td><td>${escapeHTML(topicOf(m))}</td>
      <td>${escapeHTML(m.last_price ?? "—")}</td><td>${escapeHTML(m.yes_bid ?? "—")} / ${escapeHTML(m.yes_ask ?? "—")}</td>
      <td>${escapeHTML(m.volume ?? "—")}</td><td>${escapeHTML(m.result || m.status || "—")}</td></tr>`).join("");
  el.innerHTML = rows || `<tr><td colspan="6" class="mut">No markets.</td></tr>`;
  el.querySelectorAll("tr[data-tk]").forEach(tr => tr.onclick = () => selectMarket(tr.dataset.tk));
}

async function selectMarket(ticker) {
  selected = ticker;
  document.getElementById("selTitle").textContent = ticker;
  await loadHistory(ticker); drawChart(); loadOrderbook(ticker);
}

async function loadHistory(ticker) {
  try {
    const r = await fetch(`${API}/markets/${encodeURIComponent(ticker)}/history?limit=1000`);
    const j = await r.json();
    history[ticker] = (j.market_history || []).map(h => ({
      t: new Date(h.event_time || h.created_time).getTime() / 1000,
      p: (h.yes_price ?? h.last_price ?? 0) / 100
    })).filter(h => h.t && h.p);
  } catch (e) {
    history[ticker] = history[ticker] || [];
  }
  detectJumps(ticker);
}

function detectJumps(ticker) {
  const h = history[ticker] || [];
  const jumps = [];
  for (let i = 1; i < h.length; i++) {
    const d = h[i].p - h[i - 1].p;
    if (Math.abs(d) >= 0.10) jumps.push({ t: h[i].t, delta: d.toFixed(2) });
  }
  const el = document.getElementById("jumps");
  if (el) el.innerHTML = jumps.length
    ? jumps.map(j => `<div>⚠️ ${new Date(j.t * 1000).toLocaleTimeString()} — move ${j.delta} · <a href="https://www.google.com/search?q=${encodeURIComponent(ticker + " news")}" target="_blank" rel="noopener">check news</a></div>`).join("")
    : `<span class="mut">No ≥ $0.10 jumps in window.</span>`;
}

function drawChart() {
  const cv = document.getElementById("chart");
  if (!cv || !selected) return;
  const ctx = cv.getContext("2d");
  const W = cv.width = cv.clientWidth * 2, H = cv.height = 560;
  ctx.clearRect(0, 0, W, H);
  const now = Math.max(...(history[selected] || [{ t: Date.now() / 1000 }]).map(h => h.t));
  const pts = (history[selected] || []).filter(h => h.t >= now - windowSec);
  if (pts.length < 2) { ctx.fillStyle = "#8b949e"; ctx.fillText("Not enough history in window.", 20, 40); return; }
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
  const ys = pts.map(p => p.p), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const X = t => 40 + (t - t0) / Math.max(t1 - t0, 1) * (W - 60);
  const Y = p => H - 30 - (p - y0) / Math.max(y1 - y0, 0.01) * (H - 60);
  ctx.strokeStyle = "#30363d"; ctx.beginPath();
  for (let i = 0; i <= 4; i++) { const y = 30 + i * (H - 60) / 4; ctx.moveTo(40, y); ctx.lineTo(W - 20, y); }
  ctx.stroke();
  ctx.strokeStyle = "#58a6ff"; ctx.lineWidth = 2; ctx.beginPath();
  pts.forEach((p, i) => i ? ctx.lineTo(X(p.t), Y(p.p)) : ctx.moveTo(X(p.t), Y(p.p)));
  ctx.stroke();
  ctx.fillStyle = "#8b949e"; ctx.font = "20px sans-serif";
  ctx.fillText("$" + y1.toFixed(2), 2, 30); ctx.fillText("$" + y0.toFixed(2), 2, H - 30);
  ctx.fillText(new Date(t0 * 1000).toLocaleTimeString(), 40, H - 8);
  ctx.fillText(new Date(t1 * 1000).toLocaleTimeString(), W - 160, H - 8);
  ctx.fillText("x: time · y: contract price", 40, 24);
}

async function loadOrderbook(ticker) {
  const el = document.getElementById("book");
  if (!el) return;
  try {
    const r = await fetch(`${API}/markets/${encodeURIComponent(ticker)}/orderbook?depth=10`);
    const j = await r.json();
    const ob = j.orderbook || {};
    const row = (side, arr) => (arr || []).map(([price, qty]) =>
      `<tr><td>${escapeHTML(side)}</td><td>${escapeHTML(price)}</td><td>${escapeHTML(qty)}</td></tr>`).join("");
    el.innerHTML = row("yes", ob.yes) + row("no", ob.no) || `<tr><td colspan="3" class="mut">No book.</td></tr>`;
  } catch (e) { el.innerHTML = `<tr><td colspan="3" class="mut">Orderbook unavailable.</td></tr>`; }
}

document.addEventListener("DOMContentLoaded", () => {
  const win = document.getElementById("window");
  if (win) win.onchange = () => { windowSec = +win.value; drawChart(); };
  const pause = document.getElementById("pause");
  if (pause) pause.onclick = () => { paused = !paused; pause.textContent = paused ? "Resume" : "Pause"; };
  loadMarkets();
  setInterval(() => { if (!paused) { loadMarkets(); if (selected) { loadHistory(selected); drawChart(); loadOrderbook(selected); } } }, 15000);
});
