/* Demo trades page — reads data/demo/* written by scripts/demo_trade_run.py.
   The ledger chain is re-hashed here with WebCrypto: every entry's stored
   `body` must hash to `hash`, and each `prev` must equal the previous hash.
   No credentials, no trading calls — display and verification only. */
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmtUsd = (v) => (v === null || v === undefined) ? '—' : (v >= 0 ? '$' : '-$') + Math.abs(v).toFixed(2);
const $ = (s) => document.querySelector(s);

async function getJSON(url) { const r = await fetch(url, { cache: 'no-store' }); return r.ok ? r.json() : null; }
async function getLines(url) {
  const r = await fetch(url, { cache: 'no-store' });
  if (!r.ok) return [];
  const text = await r.text();
  return text.split('\n').filter(Boolean).map(l => { try { return JSON.parse(l); } catch { return null; } }).filter(Boolean);
}

async function verifyLedger(rows) {
  if (!rows.length) return { entries: 0, legacy: 0, ok: true, head: '0'.repeat(64) };
  const enc = new TextEncoder();
  let prev = '0'.repeat(64);
  let legacy = 0;
  for (const row of rows) {
    if (row.body) {
      // v2 entry: re-hash the stored canonical body in your browser
      const digest = await crypto.subtle.digest('SHA-256', enc.encode(row.body));
      const hex = [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2, '0')).join('');
      if (hex !== row.hash) return { entries: rows.length, legacy, ok: false, head: `break at seq ${row.seq} (hash)` };
    } else {
      // v1 entry (pre-body format, never rewritten): linkage is checked here;
      // its hash is recomputed server-side in Python on every pass.
      legacy += 1;
    }
    if (row.prev !== prev) return { entries: rows.length, legacy, ok: false, head: `break at seq ${row.seq} (prev)` };
    prev = row.hash;
  }
  return { entries: rows.length, legacy, ok: true, head: prev };
}

function statusPill(status) {
  const good = ['filled', 'settled', 'partial'];
  const bad = ['rejected', 'error'];
  const cls = good.includes(status) ? 'ok' : bad.includes(status) ? 'bad' : 'warn';
  return `<span class="pill ${cls}">${esc(status)}</span>`;
}

async function main() {
  const [summary, probe, trades, portfolio, ledgerRows] = await Promise.all([
    getJSON('data/demo/summary.json'),
    getJSON('data/demo/probe.json'),
    getLines('data/demo/trades.jsonl'),
    getJSON('data/demo/portfolio.json'),
    getLines('data/demo/ledger.jsonl'),
  ]);

  if (!summary) {
    $('#status').innerHTML = '<span class="warn">No summary yet — the scheduled job has not run. '
      + 'Data appears after the first <code>demo_trades</code> workflow pass on main.</span>';
    return;
  }

  const p = probe || summary.probe || {};
  $('#status').innerHTML =
    `Strategy <b>${esc(summary.strategy_id)}</b> · data class <b>${esc(summary.data_class)}</b> · `
    + `generated ${esc(summary.generated_at)} · gate: <b>${esc(summary.gate_status)}</b>`;

  $('#stats').innerHTML = [
    ['Net PnL (settled)', fmtUsd(summary.net_pnl_usd_settled), `${summary.won}/${summary.settled_total} won · fees ${fmtUsd(summary.fees_usd)}`, '↗'],
    ['Settled', String(summary.settled_total), `open ${summary.open_total} · rejected ${summary.rejected}`, '✓'],
    ['Orders placed', String(summary.filled_or_open), `total rows ${summary.trades_total}`, '◎'],
    ['Balance', portfolio && portfolio.balance_dollars ? '$' + portfolio.balance_dollars : '—',
      portfolio && portfolio.portfolio_value_cents != null ? `portfolio value ${portfolio.portfolio_value_cents}¢` : 'no portfolio snapshot yet', '▤'],
  ].map(([l, v, n, s]) => `<div class="card"><b>${l}</b><div style="font-size:26px">${v}</div><span class="mut">${n}</span> <span class="mut">${s}</span></div>`).join('');

  $('#probe').innerHTML = `<table><thead><tr><th>Check</th><th>Result</th><th>Detail</th></tr></thead><tbody>
    <tr><td>Demo API reachable</td><td>${p.reachable ? '<span class="ok">yes</span>' : '<span class="bad">no</span>'}</td>
      <td>${esc(p.base || '')} · HTTP ${esc(p.http_status ?? '—')} · ${esc(p.ts || '')}</td></tr>
    <tr><td>Signed auth (balance)</td><td>${p.auth_ok ? '<span class="ok">ok</span>' : '<span class="warn">not checked this pass</span>'}</td>
      <td>${esc(p.auth_error || p.error || '')}</td></tr>
    </tbody></table>`;

  if (!trades.length) {
    $('#trades').innerHTML = '<span class="mut">No orders yet. Signals require a ≥10¢ last-price jump between two consecutive observed snapshots (≤35 min apart) — see the frozen spec.</span>';
  } else {
    $('#trades').innerHTML = `<table><thead><tr><th>#</th><th>Placed (UTC)</th><th>Topic</th><th>Ticker</th><th>Jump</th>
      <th>Side</th><th>Price</th><th>Order</th><th>Status</th><th>Result</th><th>PnL</th><th>Source</th></tr></thead><tbody>`
      + trades.map((t, i) => {
        const src = t.settlement_source || t.source || 'https://external-api.demo.kalshi.co/trade-api/v2';
        return `<tr><td>${i + 1}</td><td>${esc(t.ts)}</td><td>${esc(t.topic)}</td><td><code>${esc(t.ticker)}</code></td>
          <td>${esc(t.jump_delta_c)}¢ / ${esc(t.gap_min)}min</td><td>${esc(t.side)}</td><td>${esc(t.price_cents)}¢</td>
          <td>${esc((t.order || {}).order_id || '—')}</td><td>${statusPill(t.status)}</td>
          <td>${esc(t.result || '—')}</td><td>${t.pnl_usd != null ? fmtUsd(t.pnl_usd) : '—'}</td>
          <td><a href="${esc(src)}" target="_blank" rel="noopener">market ↗</a></td></tr>`;
      }).join('') + '</tbody></table>';
  }

  const topics = summary.by_topic || {};
  if (Object.keys(topics).length) {
    $('#bytopic').innerHTML = `<h4>By topic <span class="mut">(topics kept separate)</span></h4>
      <table><thead><tr><th>Topic</th><th>Settled</th><th>Won</th><th>PnL</th></tr></thead><tbody>`
      + Object.entries(topics).map(([k, b]) =>
        `<tr><td>${esc(k)}</td><td>${b.n}</td><td>${b.won}</td><td>${fmtUsd(b.pnl_usd)}</td></tr>`).join('')
      + '</tbody></table>';
  }

  if (portfolio && portfolio.balance_cents != null) {
    const pos = portfolio.positions || [];
    $('#portfolio').innerHTML = `<table><thead><tr><th>Balance</th><th>Portfolio value</th><th>Snapshot (UTC)</th><th>Positions</th></tr></thead><tbody>
      <tr><td>${esc(portfolio.balance_dollars)} (${esc(portfolio.balance_cents)}¢)</td>
      <td>${esc(portfolio.portfolio_value_cents)}¢</td><td>${esc(portfolio.ts)}</td>
      <td>${pos.length ? pos.map(x => `<div><code>${esc(x.ticker)}</code> ${esc(x.position_fp)} · realized ${esc(x.realized_pnl_dollars ?? '—')}</div>`).join('') : 'none open'}</td></tr>
      </tbody></table>`;
  } else {
    $('#portfolio').innerHTML = `<span class="mut">${esc((portfolio && portfolio.error) || 'No authenticated portfolio snapshot yet.')}</span>`;
  }

  const v = await verifyLedger(ledgerRows);
  const legacyNote = v.legacy
    ? `${v.legacy} legacy v1 entries (linkage-checked here, hash re-hashed server-side each pass)`
    : 'all entries re-hashed in your browser';
  $('#ledger').innerHTML = `<p>${v.ok ? '<span class="ok">✓ Chain verified in your browser</span>' : '<span class="bad">✗ ' + esc(v.head) + '</span>'}
     — ${v.entries} entries · head <code>${esc(v.ok ? v.head : '')}</code><br>
     <span class="mut">${legacyNote}. Entries are append-only and never rewritten; the head is anchored by the
     git commit that publishes this file. Pick published before order, settlement stamped after result.</span></p>`;

  $('#sources').innerHTML = Object.entries(summary.sources || {}).map(([k, url]) =>
    `<li>${esc(k)}: ${url.startsWith('http') ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(url)}</a>` : `<code>${esc(url)}</code>`}</li>`).join('')
    + `<li>disclaimer: ${esc(summary.disclaimer)}</li>`;
}

main().catch(e => { $('#status').innerHTML = `<span class="bad">Failed to load: ${esc(e.message)}</span>`; });
