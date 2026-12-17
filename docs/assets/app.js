// Zencoryx3 dashboard: live price chart (time x price), liquidity, jumps >= $0.10
// Polls /api/* when served by dashboard_server.py; falls back to data/*.json note.
let chartWindow = 'minutes'; // seconds | minutes | hours
let chartData = [];

function detectJumps(series, threshold = 0.10) {
  const jumps = [];
  for (let i = 1; i < series.length; i++) {
    const delta = series[i].price - series[i-1].price;
    if (Math.abs(delta) >= threshold) {
      jumps.push({ ts: series[i].ts, prev: series[i-1].price, price: series[i].price,
        delta: delta.toFixed(4), direction: delta > 0 ? 'up' : 'down',
        context: 'https://www.google.com/search?q=Kalshi+price+move+' + encodeURIComponent(series[i].ts) });
    }
  }
  return jumps;
}

function drawChart(canvas, series, window) {
  const ctx = canvas.getContext('2d');
  const W = canvas.width = canvas.offsetWidth * 2, H = canvas.height = 440;
  ctx.clearRect(0,0,W,H);
  if (!series.length) { ctx.fillStyle='#8b98a9'; ctx.font='28px sans-serif'; ctx.fillText('No data', 40, 220); return; }
  const prices = series.map(s=>s.price);
  const min = Math.min(...prices), max = Math.max(...prices);
  const pad = (max-min)*0.1 || 0.05;
  const lo = min-pad, hi = max+pad;
  // axes
  ctx.strokeStyle='#30363d'; ctx.beginPath();
  ctx.moveTo(80,20); ctx.lineTo(80,H-60); ctx.lineTo(W-20,H-60); ctx.stroke();
  ctx.fillStyle='#8b98a9'; ctx.font='22px sans-serif';
  ctx.fillText('price', 10, 30); ctx.fillText('time ('+window+')', W-220, H-15);
  ctx.fillText(hi.toFixed(2), 10, 40); ctx.fillText(lo.toFixed(2), 10, H-70);
  // line
  ctx.strokeStyle='#2ea043'; ctx.lineWidth=3; ctx.beginPath();
  series.forEach((s,i)=>{
    const x = 80 + (i/(series.length-1||1))*(W-100);
    const y = 20 + (1-(s.price-lo)/(hi-lo))*(H-80);
    i===0 ? ctx.moveTo(x,y) : ctx.lineTo(x,y);
  });
  ctx.stroke();
  // jump markers
  detectJumps(series).forEach(j=>{
    const idx = series.findIndex(s=>s.ts===j.ts);
    if (idx>=0){ const x=80+(idx/(series.length-1||1))*(W-100);
      const y=20+(1-(j.price-lo)/(hi-lo))*(H-80);
      ctx.fillStyle='#d29922'; ctx.beginPath(); ctx.arc(x,y,8,0,7); ctx.fill(); }
  });
}

async function loadJSON(url, fallback) {
  try { const r = await fetch(url); if (r.ok) return await r.json(); } catch(e) {}
  return fallback;
}

async function initKalshi() {
  const canvas = document.getElementById('priceChart');
  const tickerSel = document.getElementById('tickerSelect');
  const windowSel = document.getElementById('windowSelect');
  const depthEl = document.getElementById('depth');
  const jumpsEl = document.getElementById('jumps');
  const marketsEl = document.getElementById('markets');
  const portfolioEl = document.getElementById('portfolio');
  if (!canvas) return;
  const markets = await loadJSON('/api/markets', {mode:'SIMULATED', markets:[]});
  if (marketsEl) marketsEl.innerHTML = '<p class="muted">Mode: '+markets.mode+' · '+markets.markets.length+' markets</p>';
  (markets.markets||[]).forEach(m=>{
    const o=document.createElement('option'); o.value=m.ticker; o.textContent=m.ticker+' ('+(m.topic||'')+')'; tickerSel.appendChild(o);
  });
  async function refresh() {
    const ticker = tickerSel.value;
    const hist = await loadJSON('/api/history?ticker='+encodeURIComponent(ticker), {series:[]});
    chartData = hist.series || [];
    drawChart(canvas, chartData, chartWindow);
    const book = await loadJSON('/api/orderbook?ticker='+encodeURIComponent(ticker), {bids:[],asks:[]});
    if (depthEl) depthEl.innerHTML = '<h3>Liquidity (contracts available)</h3><p class="muted">Bids: '+JSON.stringify(book.bids||[])+'</p><p class="muted">Asks: '+JSON.stringify(book.asks||[])+'</p>';
    const jumps = detectJumps(chartData);
    if (jumpsEl) jumpsEl.innerHTML = '<h3>Jump alerts (≥ $0.10)</h3>' + (jumps.length ? jumps.map(j=>'<p>'+j.ts+': '+j.prev+' → '+j.price+' ('+j.delta+') <a href="'+j.context+'" target="_blank" rel="noopener">context ↗</a></p>').join('') : '<p class="muted">No jumps ≥ $0.10 in window.</p>');
    const pf = await loadJSON('/api/portfolio', {});
    if (portfolioEl) portfolioEl.innerHTML = '<h3>Portfolio (demo)</h3><p>Open: '+(pf.open||0)+' · Closed: '+(pf.closed||0)+' · Realized: '+(pf.realized_pnl_cents||0)+'¢ · Mode: '+(pf.mode||'—')+'</p>';
  }
  tickerSel.addEventListener('change', refresh);
  windowSel.addEventListener('change', ()=>{ chartWindow = windowSel.value; refresh(); });
  await refresh();
  setInterval(refresh, 15000); // live polling
}

document.addEventListener('DOMContentLoaded', initKalshi);
