// Live Kalshi dashboard logic. Tries the demo API directly (public market
// data); falls back to data/site/kalshi_snapshot.json produced by
// python/run_daily.py. Authenticated calls never run in the browser.
const API = "https://demo-api.kalshi.co/trade-api/v2";
const SNAPSHOT = "data/site/kalshi_snapshot.json";
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function cents(m, key) {
  const raw = m[key + "_dollars"];
  if (raw != null && raw !== "") {
    const n = Number(raw);
    return Number.isFinite(n) ? (n * 100).toFixed(2) : "—";
  }
  return m[key] ?? "—";
}
let snapshot = null;
let markets = [], history = {}, selected = null, windowSec = 3600, paused = false;

async function loadMarkets() {
  try {
    const r = await fetch(`${API}/markets?status=open&limit=100`);
    if (!r.ok) throw new Error("api " + r.status);
    const j = await r.json();
    snapshot = null;
    markets = j.markets || [];
    setStatus("Live from Kalshi demo API", "ok");
  } catch (e) {
    try {
      const r = await fetch(SNAPSHOT);
      if (!r.ok) throw new Error("snapshot unavailable");
      const j = await r.json();
      snapshot = j;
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
    `<span class="chip" data-t="${esc(t)}">${esc(t)} (${markets.filter(m => topicOf(m) === t).length})</span>`).join("");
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
    .map(m => `<tr data-tk="${esc(m.ticker)}">
      <td>${esc(m.title || m.ticker)}</td><td>${esc(topicOf(m))}</td>
      <td>${esc(cents(m, "last_price"))}</td><td>${esc(cents(m, "yes_bid"))} / ${esc(cents(m, "yes_ask"))}</td>
      <td>${esc(m.volume_fp ?? m.volume ?? "—")}</td><td>${esc(m.result || m.status || "—")}</td>
      <td><a href="${esc(API + "/markets?status=open&limit=100")}" target="_blank" rel="noopener noreferrer">API candidate ↗</a></td></tr>`).join("");
  el.innerHTML = rows || `<tr><td colspan="7" class="mut">No markets.</td></tr>`;
  el.querySelectorAll("tr[data-tk]").forEach(tr => tr.onclick = () => selectMarket(tr.dataset.tk));
}

async function selectMarket(ticker) {
  selected = ticker;
  document.getElementById("selTitle").textContent = ticker;
  await loadHistory(ticker); drawChart(); loadOrderbook(ticker);
}

async function loadHistory(ticker) {
  // Record observed samples, not an undocumented history endpoint.
  // Snapshot timestamps are preserved: stale snapshots never create new ticks.
  try {
    let market, observed;
    if (snapshot) {
      market = snapshot.markets.find(m => m.ticker === ticker);
      observed = Date.parse(snapshot.generated_at) / 1000;
    } else {
      const r = await fetch(`${API}/markets/${encodeURIComponent(ticker)}`);
      if (!r.ok) throw new Error("market unavailable");
      market = (await r.json()).market;
      observed = Date.now() / 1000;
    }
    if (selected !== ticker || !market) return;
    const raw = market.last_price_dollars != null ? Number(market.last_price_dollars) :
      (market.last_price == null ? NaN : Number(market.last_price) / 100);
    const points = history[ticker] || (history[ticker] = []);
    if (Number.isFinite(raw) && raw >= 0 && raw <= 1 && Number.isFinite(observed) &&
        (!points.length || observed > points[points.length - 1].t)) {
      points.push({ t: observed, p: raw });
      history[ticker] = points.filter(p => p.t >= observed - 86400);
    }
    document.getElementById("selTitle").textContent = `${ticker} · ${market.status || "unverified"} · resolution: ${market.result || "pending"}`;
  } catch (_) {
    document.getElementById("selTitle").textContent = `${ticker} · update unavailable; chart is historical`;
  }
  detectJumps(ticker);
}

function detectJumps(ticker) {
  const h = history[ticker] || [];
  const jumps = [];
  for (let i = 1; i < h.length; i++) {
    const d = h[i].p - h[i - 1].p;
    if (h[i].t >= Date.now() / 1000 - windowSec && Math.abs(d) >= 0.10 - 1e-9) jumps.push({ t: h[i].t, delta: d.toFixed(2) });
  }
  const el = document.getElementById("jumps");
  if (el) el.innerHTML = jumps.length
    ? jumps.map(j => `<div>⚠️ ${esc(new Date(j.t * 1000).toLocaleTimeString())} — move ${esc(j.delta)} · no verified related source link available</div>`).join("")
    : `<span class="mut">No ≥ $0.10 jumps in window.</span>`;
}

function drawChart() {
  const cv = document.getElementById("chart");
  if (!cv || !selected) return;
  const ctx = cv.getContext("2d");
  const W = cv.width = cv.clientWidth * 2, H = cv.height = 560;
  ctx.clearRect(0, 0, W, H);
  const now = Date.now() / 1000;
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
    let j;
    if (snapshot) j = {orderbook: snapshot.orderbooks[ticker] || {}};
    else {
      const r = await fetch(`${API}/markets/${encodeURIComponent(ticker)}/orderbook?depth=10`);
      if (!r.ok) throw new Error("orderbook unavailable");
      j = await r.json();
    }
    if (selected !== ticker) return;
    const ob = j.orderbook || {};
    const bookSource = `${API}/markets/${encodeURIComponent(ticker)}/orderbook?depth=10`;
    const row = (side, arr) => (arr || []).map(([price, qty]) =>
      `<tr><td>${esc(side)}</td><td>${esc(price)}</td><td>${esc(qty)}</td><td><a href="${esc(bookSource)}" target="_blank" rel="noopener noreferrer">API candidate ↗</a></td></tr>`).join("");
    el.innerHTML = row("YES bids", ob.yes) + row("NO bids", ob.no) || `<tr><td colspan="4" class="mut">No book.</td></tr>`;
  } catch (e) { el.innerHTML = `<tr><td colspan="4" class="mut">Orderbook unavailable.</td></tr>`; }
}

document.addEventListener("DOMContentLoaded", () => {
  const win = document.getElementById("window");
  if (win) win.onchange = () => { windowSec = +win.value; drawChart(); };
  const pause = document.getElementById("pause");
  if (pause) pause.onclick = () => { paused = !paused; pause.textContent = paused ? "Resume" : "Pause"; };
  loadMarkets();
  let updating = false;
  setInterval(async () => {
    if (paused || updating) return;
    updating = true;
    try {
      await loadMarkets();
      if (selected) { await loadHistory(selected); drawChart(); await loadOrderbook(selected); }
    } finally { updating = false; }
  }, 15000);
});
