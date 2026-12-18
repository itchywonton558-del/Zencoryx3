/* Live Console (session fa067b5e) — charts docs/data/live_console.json,
   built by scripts/build_live_console.py from committed evidence only:
   the LIVE Kalshi demo capture (kalshi_sports.json), the demo-account
   evidence (data/demo/*) and the props-board gate counts.
   Every number is copied verbatim; null renders as an em dash, never as
   an estimate. Jump causes are never asserted: links are the market
   record, the exchange-named settlement sources, and a labelled search. */
(function () {
  "use strict";
  var DATA_URL = "data/live_console.json";
  var WINDOWS = [
    ["60s", 60], ["5m", 300], ["15m", 900], ["1h", 3600],
    ["6h", 21600], ["24h", 86400], ["All", Infinity],
  ];
  var state = { data: null, league: null, eventTicker: null, ticker: null, windowSec: 21600 };

  function el(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function num(v, digits) {
    if (v == null || v === "") return "—";
    var n = Number(v);
    return isFinite(n) ? n.toFixed(digits == null ? 2 : digits) : "—";
  }
  function money(v) { return v == null ? "—" : "$" + num(v, 2); }
  function link(url, text) {
    if (!url) return "—";
    return '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + esc(text) + "</a>";
  }
  function fmtTs(iso) { return iso ? String(iso).replace("T", " ").replace(/Z$/, "") + " UTC" : "—"; }

  function marketsOf(leagueObj) {
    var out = [];
    (leagueObj.events || []).forEach(function (ev) {
      (ev.markets || []).forEach(function (m) { out.push({ event: ev.event_ticker, market: m }); });
    });
    return out;
  }
  function findMarket() {
    var topics = (state.data && state.data.topics) || [];
    for (var i = 0; i < topics.length; i++) {
      if (topics[i].league !== state.league) continue;
      var ms = marketsOf(topics[i]);
      for (var j = 0; j < ms.length; j++) {
        if (ms[j].market.ticker === state.ticker) return ms[j].market;
      }
    }
    return null;
  }
  function jumpsFor(ticker) {
    return ((state.data && state.data.jumps) || []).filter(function (j) { return j.ticker === ticker; });
  }

  function drawChart(market) {
    var canvas = el("lc-chart");
    var status = el("lc-chart-status");
    if (!canvas || !canvas.getContext) return;
    var points = (market.history || []).filter(function (p) { return p.t != null && p.px != null; });
    points.sort(function (a, b) { return a.t - b.t; });
    if (state.windowSec !== Infinity && points.length) {
      var last = points[points.length - 1].t;
      points = points.filter(function (p) { return last - p.t <= state.windowSec; });
    }
    var jumps = jumpsFor(market.ticker).filter(function (j) {
      return points.length && j.ts_epoch >= points[0].t && j.ts_epoch <= points[points.length - 1].t;
    });
    var dpr = window.devicePixelRatio || 1;
    var W = canvas.clientWidth || 900, H = 320;
    canvas.width = W * dpr; canvas.height = H * dpr;
    canvas.style.height = H + "px";
    var ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, W, H);
    var padL = 52, padR = 14, padT = 14, padB = 30;
    var iw = W - padL - padR, ih = H - padT - padB;
    function X(t) { return padL + (iw * (t - t0)) / Math.max(1, t1 - t0); }
    function Y(p) { return padT + ih * (1 - p); }
    ctx.font = "11px system-ui, sans-serif";
    ctx.strokeStyle = "#8883"; ctx.fillStyle = "#767";
    [0, 0.25, 0.5, 0.75, 1].forEach(function (g) {
      ctx.beginPath(); ctx.moveTo(padL, Y(g)); ctx.lineTo(padL + iw, Y(g)); ctx.stroke();
      ctx.fillText("$" + g.toFixed(2), 6, Y(g) + 4);
    });
    if (points.length < 2) {
      ctx.fillStyle = "#a33";
      ctx.fillText(
        points.length === 0 ? "No recorded points for this market in the capture."
          : "Only 1 point in this window — widen the window (capture cadence is sparse).",
        padL + 8, padT + 20);
      if (status) status.textContent = "Points in window: " + points.length + " · jumps in window: " + jumps.length;
      return;
    }
    var t0 = points[0].t, t1 = points[points.length - 1].t;
    if (t1 === t0) t1 = t0 + 1;
    var spanH = (t1 - t0) / 3600;
    ctx.fillStyle = "#767";
    for (var i = 0; i <= 4; i++) {
      var tt = t0 + ((t1 - t0) * i) / 4;
      var lab = new Date(tt * 1000).toISOString().slice(5, 16).replace("T", " ");
      ctx.fillText(lab, padL + (iw * i) / 4 - 28, H - 8);
    }
    ctx.strokeStyle = "#2563eb"; ctx.lineWidth = 1.8; ctx.beginPath();
    points.forEach(function (p, idx) {
      if (idx === 0) ctx.moveTo(X(p.t), Y(p.px)); else ctx.lineTo(X(p.t), Y(p.px));
    });
    ctx.stroke();
    ctx.fillStyle = "#2563eb";
    points.forEach(function (p) { ctx.beginPath(); ctx.arc(X(p.t), Y(p.px), 2, 0, 7); ctx.fill(); });
    jumps.forEach(function (j) {
      var x = X(j.ts_epoch), y = Y(j.to);
      ctx.strokeStyle = "#dc2626"; ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, padT + ih); ctx.stroke();
      ctx.fillStyle = "#dc2626"; ctx.beginPath();
      ctx.moveTo(x, y - 7); ctx.lineTo(x + 6, y); ctx.lineTo(x, y + 7); ctx.lineTo(x - 6, y);
      ctx.closePath(); ctx.fill();
    });
    if (status) {
      status.textContent = "Points in window: " + points.length +
        " · span " + spanH.toFixed(1) + "h · jumps (≥$0.10) in window: " + jumps.length +
        " · last $" + num(points[points.length - 1].px, 2) + " at " + points[points.length - 1].ts;
    }
  }

  function renderBook(market) {
    var host = el("lc-book");
    var liq = market.liquidity;
    if (!liq) { host.innerHTML = "<p class=\"muted\">No order-book snapshot recorded for this market.</p>"; return; }
    function rows(side) {
      return (liq[side] || []).map(function (lv) {
        return "<tr><td class=\"mono\">$" + num(lv[0], 2) + "</td><td class=\"mono\">" + num(lv[1]) + "</td></tr>";
      }).join("");
    }
    host.innerHTML =
      "<p class=\"small muted\">Best bid " + money(liq.best_bid) + " · best ask " + money(liq.best_ask) +
      " · spread " + money(liq.spread) + " · depth YES " + num(liq.depth_yes) + " / NO " + num(liq.depth_no) +
      " contracts (source: " + esc(liq.source || "—") + ")</p>" +
      '<div class="grid cols-2"><div><h4>YES resting orders</h4><div class="table-wrap"><table><thead><tr><th>Price</th><th>Contracts</th></tr></thead><tbody>' +
      (rows("yes") || '<tr><td colspan="2">—</td></tr>') + "</tbody></table></div></div>" +
      '<div><h4>NO resting orders</h4><div class="table-wrap"><table><thead><tr><th>Price</th><th>Contracts</th></tr></thead><tbody>' +
      (rows("no") || '<tr><td colspan="2">—</td></tr>') + "</tbody></table></div></div></div>";
  }

  function renderMarketHead(market) {
    el("lc-market-title").textContent = market.title || market.ticker;
    el("lc-market-meta").innerHTML =
      "Ticker <span class=\"mono\">" + esc(market.ticker) + "</span> · status " + esc(market.status || "—") +
      " · YES bid/ask " + money(market.yes_bid) + " / " + money(market.yes_ask) +
      " · last " + money(market.last_price) + " · spread " + money(market.spread) +
      " · volume " + num(market.volume) + " · OI " + num(market.open_interest) +
      "<br>Occurrence " + fmtTs(market.occurrence_datetime) + " · close " + fmtTs(market.close_time) +
      " · result " + (market.result ? esc(market.result) : "<em>not resolved in capture</em>") +
      "<br>" + link(market.api_market_url, "Market record (demo API)") + " · " +
      link(market.api_event_url, "Event record (demo API)");
    el("lc-rules").textContent = market.rules_primary || "No rules text in capture.";
    var js = jumpsFor(market.ticker);
    el("lc-market-jumps").innerHTML = js.length
      ? "<strong>" + js.length + " jump(s) ≥ $0.10</strong> on this market in the capture — see the jump feed below."
      : "<span class=\"muted\">No ≥$0.10 jump recorded for this market in the capture.</span>";
  }

  function renderJumps() {
    var host = el("lc-jumps");
    var rows = ((state.data || {}).jumps || []).map(function (j) {
      var srcs = (j.settlement_sources || []).map(function (s) {
        return s.url ? link(s.url, s.name) : esc(s.name);
      }).join(", ") || "—";
      var cross = j.history_crosscheck === "match"
        ? '<span class="badge ok">history ✓</span>'
        : '<span class="badge unverified">' + esc(j.history_crosscheck) + "</span>";
      return "<tr><td class=\"mono\">" + esc(j.ts || "—") + "</td><td>" + esc(j.league || "—") + "</td>" +
        "<td>" + esc(j.title || j.ticker) + "<br><span class=\"mono small muted\">" + esc(j.ticker || "") + "</span></td>" +
        "<td class=\"mono\">$" + num(j.from) + " → $" + num(j.to) + "</td>" +
        "<td class=\"mono\">" + (j.delta == null ? "—" : (j.delta > 0 ? "+" : "") + num(j.delta)) + " " + esc(j.direction || "") + "</td>" +
        "<td>" + cross + "</td>" +
        "<td>" + link(j.api_market_url, "market") + "<br>" + srcs + "<br>" +
        (j.news_search_url ? link(j.news_search_url, "news search (labelled, not a cause)") : "—") + "</td></tr>";
    }).join("");
    host.innerHTML = rows
      ? '<div class="table-wrap"><table><thead><tr><th>Jump time (UTC)</th><th>League</th><th>Market</th><th>From → to</th><th>Δ</th><th>History check</th><th>Investigate</th></tr></thead><tbody>' + rows + "</tbody></table></div>" +
        '<p class="small muted">Cause unverified for every row. “History ✓” means both the landing price (at the jump timestamp) and the departure price (some earlier point) reproduce in the capture’s own published history — see builder notes.</p>'
      : '<p class="muted">No ≥$0.10 jumps in the current capture.</p>';
  }

  function renderResolutions() {
    var host = el("lc-resolutions");
    var groups = (state.data || {}).resolutions || [];
    if (!groups.length) { host.innerHTML = '<p class="muted">No resolutions in the current capture.</p>'; return; }
    host.innerHTML = groups.map(function (g) {
      return "<h3>" + esc(g.league.toUpperCase()) + "</h3>" + (g.events || []).map(function (ev) {
        var rows = (ev.markets || []).map(function (r) {
          var badge = r.result === "yes" ? '<span class="badge ok">YES</span>'
            : r.result === "no" ? '<span class="badge blocked">NO</span>'
            : '<span class="badge unverified">' + esc(r.result || "—") + "</span>";
          return "<tr><td>" + esc(r.title || r.ticker) + "</td><td>" + badge + "</td><td class=\"mono\">" +
            esc(r.settlement_ts || "—") + "</td><td>" + link(r.api_market_url, "market") + "</td></tr>";
        }).join("");
        return '<h4 class="mono small">' + esc(ev.event_ticker) + '</h4><div class="table-wrap"><table><thead><tr><th>Market</th><th>Resolved</th><th>Settlement time</th><th>Record</th></tr></thead><tbody>' + rows + "</tbody></table></div>";
      }).join("");
    }).join("");
  }

  function renderDemo() {
    var d = (state.data || {}).demo || {};
    var host = el("lc-demo");
    var stratRows = (d.strategies || []).map(function (s) {
      return "<tr><td class=\"mono\">" + esc(s.strategy_id) + "</td><td>" + s.trade_rows +
        "</td><td>" + s.settled_rows_with_pnl + "</td><td class=\"mono\">" + money(s.pnl_usd_sum_nonnull) +
        "</td><td class=\"small\">" + esc(Object.keys(s.status_counts || {}).map(function (k) { return k + ":" + s.status_counts[k]; }).join(" · ")) + "</td></tr>";
    }).join("");
    var topicRows = Object.keys(d.by_topic || {}).map(function (t) {
      var b = d.by_topic[t] || {};
      return "<tr><td class=\"mono\">" + esc(t) + "</td><td>" + num(b.n, 0) + "</td><td class=\"mono\">" + money(b.pnl_usd) + "</td><td>" + num(b.won, 0) + "</td></tr>";
    }).join("");
    host.innerHTML =
      "<p>Settled demo PnL <strong>" + money(d.net_pnl_usd_settled) + "</strong> · fees " + money(d.fees_usd) +
      " · settled " + num(d.settled_total, 0) + " · gate: <strong>" + esc(d.gate_status || "—") + "</strong></p>" +
      '<div class="grid cols-2"><div><h4>By strategy (trade-row evidence)</h4><div class="table-wrap"><table><thead><tr><th>Strategy</th><th>Rows</th><th>With PnL</th><th>Σ PnL (non-null rows)</th><th>Status</th></tr></thead><tbody>' +
      (stratRows || '<tr><td colspan="5">—</td></tr>') + "</tbody></table></div></div>" +
      '<div><h4>Settled by topic (demo summary, verbatim)</h4><div class="table-wrap"><table><thead><tr><th>Topic</th><th>n</th><th>PnL</th><th>Won</th></tr></thead><tbody>' +
      (topicRows || '<tr><td colspan="4">—</td></tr>') + "</tbody></table></div></div></div>" +
      '<p class="small muted">' + esc(d.disclaimer || "") + " Ledger: " +
      (d.ledger ? d.ledger.entries + " entries, head <span class=\"mono\">" + esc(String(d.ledger.head || "").slice(0, 12)) + "…</span>, verifies=" + esc(d.ledger.verifies) : "—") + "</p>";
  }

  function renderPropsGate() {
    var p = (state.data || {}).props_gate;
    var host = el("lc-props-gate");
    if (!p) { host.innerHTML = '<p class="muted">Props board data unavailable.</p>'; return; }
    var c = p.counts || {};
    host.innerHTML = "<p>Morning props board (" + esc(p.prereg_strategy_id || "—") + "): publishable as bet = <strong>" +
      esc(String(p.publishable_as_bet)) + "</strong> · candidate rows: " + num(c.rows, 0) +
      " · 9-of-10 candidates: " + num(c.candidates_9of10, 0) + " · parlay cards: " + num(c.parlay_cards, 0) +
      '. <a href="props.html">Open the props board →</a></p><p class="small muted">' + esc(p.note || "") + "</p>";
  }

  function fillSelectors() {
    var topics = (state.data || {}).topics || [];
    el("lc-league").innerHTML = topics.map(function (t) {
      return '<option value="' + esc(t.league) + '">' + esc(t.league.toUpperCase()) + "</option>";
    }).join("");
    if (topics.length) { state.league = topics[0].league; }
    fillEvents();
  }
  function currentLeagueObj() {
    return ((state.data || {}).topics || []).filter(function (t) { return t.league === state.league; })[0];
  }
  function fillEvents() {
    var lo = currentLeagueObj(); if (!lo) return;
    el("lc-event").innerHTML = (lo.events || []).map(function (ev) {
      return '<option value="' + esc(ev.event_ticker) + '">' + esc(ev.event_ticker) + "</option>";
    }).join("");
    state.eventTicker = (lo.events && lo.events[0] && lo.events[0].event_ticker) || null;
    fillMarkets();
  }
  function fillMarkets() {
    var lo = currentLeagueObj(); if (!lo) return;
    var ms = marketsOf(lo).filter(function (x) { return x.event === state.eventTicker; });
    el("lc-market").innerHTML = ms.map(function (x) {
      return '<option value="' + esc(x.market.ticker) + '">' + esc(x.market.title || x.market.ticker) + "</option>";
    }).join("");
    state.ticker = ms.length ? ms[0].market.ticker : null;
    refresh();
  }
  function refresh() {
    var m = findMarket();
    if (!m) { el("lc-market-title").textContent = "—"; return; }
    renderMarketHead(m);
    renderBook(m);
    drawChart(m);
  }

  function renderHeader() {
    var d = state.data || {}, c = d.counts || {};
    el("lc-capture-meta").textContent =
      "Capture " + (d.capture_data_class || "—") + " · generated " + (d.capture_generated_at || "—") +
      " · console built " + (d.generated_at || "—");
    el("lc-stats").innerHTML = [
      ["Markets charted", c.markets], ["History points", c.history_points],
      ["Jumps ≥ $0.10", c.jumps], ["Resolutions", c.resolutions],
    ].map(function (s) {
      return '<div class="card"><p class="card-sub">' + esc(s[0]) + '</p><p style="font-size:24px;margin:4px 0">' + num(s[1], 0) + "</p></div>";
    }).join("");
    var src = el("lc-sources");
    src.innerHTML = "<h3>Provenance</h3><ul>" + (d.sources || []).map(function (s) {
      return "<li><span class=\"mono\">" + esc(s.file) + "</span> — present: " + esc(s.present) +
        (s.sha256 ? ' · sha256 <span class="mono">' + esc(s.sha256.slice(0, 16)) + "…</span>" : "") + "</li>";
    }).join("") + "</ul>";
    el("lc-notes").innerHTML = (d.notes || []).map(function (n) { return "<li>" + esc(n) + "</li>"; }).join("");
  }

  function load() {
    fetch(DATA_URL + "?v=" + Date.now(), { cache: "no-store" })
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (data) {
        state.data = data;
        renderHeader(); renderJumps(); renderResolutions(); renderDemo(); renderPropsGate();
        fillSelectors();
      })
      .catch(function (err) {
        el("lc-capture-meta").textContent = "Failed to load live_console.json: " + err.message;
      });
  }

  function bind() {
    el("lc-league").addEventListener("change", function (e) { state.league = e.target.value; fillEvents(); });
    el("lc-event").addEventListener("change", function (e) { state.eventTicker = e.target.value; fillMarkets(); });
    el("lc-market").addEventListener("change", function (e) { state.ticker = e.target.value; refresh(); });
    el("lc-refresh").addEventListener("click", load);
    var holder = el("lc-windows");
    holder.innerHTML = WINDOWS.map(function (w) {
      return '<button type="button" class="seg" data-sec="' + w[1] + '" aria-pressed="' + (w[1] === state.windowSec) + '">' + esc(w[0]) + "</button>";
    }).join(" ");
    holder.addEventListener("click", function (e) {
      var b = e.target.closest("button[data-sec]"); if (!b) return;
      state.windowSec = b.dataset.sec === "Infinity" ? Infinity : Number(b.dataset.sec);
      holder.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-pressed", String(x === b)); });
      var m = findMarket(); if (m) drawChart(m);
    });
    window.addEventListener("resize", function () { var m = findMarket(); if (m) drawChart(m); });
  }

  document.addEventListener("DOMContentLoaded", function () { bind(); load(); });
})();
