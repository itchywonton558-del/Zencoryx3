/* Live sports board.
 *
 * Reads ONE document — data/kalshi_sports.json, written by scripts/kalshi_sports.py on a GitHub
 * runner — and renders it. The page never invents a price, a headline for a price move, or a
 * resolution: a field that is absent from the document renders as "—" with an unverified badge.
 *
 * If the document is missing (a fresh checkout before the first capture) the page says so in a
 * neutral notice. That is a state, not an error: nothing is broken, there is simply nothing yet.
 */
(function () {
  "use strict";

  const WINDOWS = [
    { label: "30s", ms: 30 * 1000 },
    { label: "1m", ms: 60 * 1000 },
    { label: "5m", ms: 5 * 60 * 1000 },
    { label: "15m", ms: 15 * 60 * 1000 },
    { label: "1h", ms: 60 * 60 * 1000 },
    { label: "6h", ms: 6 * 60 * 60 * 1000 },
    { label: "24h", ms: 24 * 60 * 60 * 1000 },
    { label: "72h", ms: 72 * 60 * 60 * 1000 },
    { label: "All", ms: Infinity },
  ];

  const POLL_MS = 30 * 1000;
  const WS_URL = "wss://external-api-ws.demo.kalshi.co/trade-api/ws/v2";
  const CANVAS_URL = "https://pro.kalshi.com/canvas";

  const state = {
    doc: null,
    league: "all",
    ticker: null,
    windowMs: 24 * 60 * 60 * 1000,
    chart: null,
    paused: false,
    pollTimer: null,
    ageTimer: null,
    lastPollAt: null,
    pollFailures: 0,
    wsStatus: "probing",
  };

  const money = (v) => (v === null || v === undefined || Number.isNaN(v) ? "—" : "$" + Number(v).toFixed(2));
  const cents = (v) => (v === null || v === undefined || Number.isNaN(v) ? "—" : (Number(v) * 100).toFixed(0) + "¢");
  const size = (v) => (v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }));
  const shortHash = (v) => (v ? v.slice(0, 12) + "…" : "—");

  function clock(ms) {
    if (!ms) return "—";
    const d = new Date(ms);
    if (Number.isNaN(d.getTime())) return "—";
    return d.toISOString().replace("T", " ").replace(".000Z", "Z").replace("Z", " UTC");
  }

  /* A player prop is a line, not a ticker: "15+ PRA" arrives as floor_strike 14.5 with
     strike_type "greater". Printed verbatim, never rounded into a claim. */
  function lineOf(row) {
    const floor = row.floor_strike;
    const cap = row.cap_strike;
    if (floor !== null && floor !== undefined) {
      return (row.strike_type === "greater" ? "over " : "") + floor;
    }
    if (cap !== null && cap !== undefined) {
      return (row.strike_type === "less" ? "under " : "") + cap;
    }
    return "—";
  }

  function extLink(url, label) {
    return Z.el("a", { href: url, target: "_blank", rel: "noopener", text: label || url });
  }

  /* A news search is a candidate starting point for a human, never a claim that the
     headline caused the move. Built from the market title + the jump date only. */
  function newsSearchUrl(row) {
    const title = (row.title || row.ticker || "").replace(/\s+/g, " ").trim();
    const when = row.t ? new Date(row.t * 1000).toISOString().slice(0, 10) : "";
    const q = encodeURIComponent((title + " " + when).trim());
    return "https://news.google.com/search?q=" + q;
  }

  function ageLabel(doc) {
    if (!doc || !doc.generated_at) return "";
    const ageMs = Date.now() - Date.parse(doc.generated_at);
    if (ageMs < 0) return " · capture timestamp is in the future (clock skew)";
    const mins = Math.floor(ageMs / 60000);
    if (mins < 1) return " · captured " + Math.max(1, Math.floor(ageMs / 1000)) + "s ago";
    if (mins < 60) return " · captured " + mins + "m ago";
    return " · captured " + Math.floor(mins / 60) + "h " + (mins % 60) + "m ago";
  }

  // ------------------------------------------------------------------ document + empty states

  async function loadDocument(force) {
    // Z.data caches per page load; a forced refresh bypasses the cache with a timestamped URL.
    if (state.doc && !force) return state.doc;
    const url = "data/kalshi_sports.json" + (force ? "?t=" + Date.now() : "");
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) {
      const error = new Error("kalshi_sports.json: HTTP " + response.status);
      error.status = response.status;
      throw error;
    }
    state.doc = await response.json();
    return state.doc;
  }

  function renderNotice(host, title, lines, tone) {
    if (!host) return;
    host.textContent = "";
    const card = Z.el("div", { class: "card" });
    card.appendChild(Z.el("h3", { text: title }));
    const ul = Z.el("ul", { class: "prose" });
    (lines || []).forEach((line) => ul.appendChild(Z.el("li", { text: line })));
    card.appendChild(ul);
    if (tone) card.style.borderColor = "var(--warn)";
    host.appendChild(card);
  }

  // ------------------------------------------------------------------------------- rendering

  function renderBadge(doc) {
    const badge = Z.q("capture-badge");
    const note = Z.q("capture-note");
    if (!badge) return;
    const live = doc && doc.data_class === "LIVE" && doc.generated_at;
    const synthetic = doc && doc.data_class && doc.data_class !== "LIVE" && (doc.markets || []).length;
    badge.className = "badge " + (live ? "verified" : "unverified");
    badge.textContent = live
      ? "LIVE capture · " + doc.environment
      : synthetic
        ? doc.data_class + " fixture · not exchange data"
        : "no capture yet";

    const counts = (doc && doc.counts) || {};
    const exchange = (doc && doc.exchange) || {};
    if (note) {
      note.textContent = synthetic
        ? (doc.note || "synthetic fixture: these rows are not exchange data")
        : live
        ? `captured ${clock(Date.parse(doc.generated_at))}${ageLabel(doc)} · ${counts.markets_published || 0} markets · ` +
          `${counts.resolutions || 0} resolutions · ${counts.requests_ok || 0}/${counts.requests || 0} requests ok · ` +
          `exchange_active=${exchange.exchange_active}` +
          (state.pollFailures ? ` · ${state.pollFailures} failed poll(s) — holding last capture` : "") +
          (state.paused ? " · auto-poll paused" : ` · auto-poll every ${POLL_MS / 1000}s`) +
          (doc.truncation && doc.truncation.markets_seen
            ? ` · ${doc.truncation.markets_seen} open markets seen, top ${doc.truncation.markets_published} published`
            : "")
        : "the capture job has not published a document yet — run the “Kalshi sports capture” workflow";
    }
    const dot = Z.q("live-dot");
    if (dot) {
      const ageMs = doc && doc.generated_at ? Date.now() - Date.parse(doc.generated_at) : Infinity;
      dot.className = "live-dot " + (state.paused ? "paused" : ageMs > 45 * 60 * 1000 ? "stale" : "on");
    }
    renderWsBadge();
  }

  function renderWsBadge() {
    const badge = Z.q("ws-badge");
    if (!badge) return;
    const map = {
      probing: ["neutral", "WS: probing…"],
      open: ["verified", "WS: connected (demo feed)"],
      unavailable: ["unverified", "WS: unavailable — polling capture"],
      unsupported: ["unverified", "WS: unsupported here — polling capture"],
    };
    const [cls, text] = map[state.wsStatus] || map.probing;
    badge.className = "badge " + cls;
    badge.textContent = text;
  }

  /* Fail-soft WebSocket probe. The page never depends on it: if the browser cannot
     open the demo feed (CORS/WS policy, offline, jsdom), the badge says so and the
     30s capture poll carries the page. No price is ever invented from this socket. */
  function probeWs() {
    if (typeof WebSocket === "undefined") {
      state.wsStatus = "unsupported";
      renderWsBadge();
      return;
    }
    let ws;
    try {
      ws = new WebSocket(WS_URL);
    } catch (e) {
      state.wsStatus = "unavailable";
      renderWsBadge();
      return;
    }
    const timer = setTimeout(() => {
      state.wsStatus = "unavailable";
      renderWsBadge();
      try { ws.close(); } catch (e) { /* already closed */ }
    }, 8000);
    ws.onopen = () => {
      clearTimeout(timer);
      state.wsStatus = "open";
      renderWsBadge();
      // The capture remains the source of truth for every number on this page;
      // the socket is a liveness signal only, so close after the handshake.
      try { ws.close(); } catch (e) { /* already closed */ }
    };
    ws.onerror = () => {
      clearTimeout(timer);
      state.wsStatus = "unavailable";
      renderWsBadge();
    };
    ws.onclose = () => {
      clearTimeout(timer);
      if (state.wsStatus === "probing") {
        state.wsStatus = "unavailable";
        renderWsBadge();
      }
    };
  }

  function renderStats(doc) {
    const counts = (doc && doc.counts) || {};
    const jumps = (doc && doc.jumps) || [];
    const resolutions = (doc && doc.resolutions) || [];
    const resolvedYes = resolutions.filter((r) => r.result === "yes").length;
    const resolvedNo = resolutions.filter((r) => r.result === "no").length;
    Z.stats(Z.q("board-stats"), [
      { label: "Markets published", value: counts.markets_published || 0, sub: "highest 24h volume" },
      { label: "Jumps ≥ $0.10", value: jumps.length, sub: "in the captured window", tone: jumps.length ? "warn" : "" },
      { label: "Resolved yes / no", value: resolvedYes + " / " + resolvedNo, sub: resolutions.length + " settled rows" },
      { label: "Series found", value: (counts.series_found || 0) + "/" + (counts.series_checked || 0), sub: "404s recorded, not invented" },
    ]);
  }

  function renderChips(doc) {
    const host = Z.q("league-chips");
    if (!host) return;
    host.textContent = "";
    const leagues = (doc && doc.leagues) || [];
    const make = (key, label, count) => {
      const button = Z.el("button", {
        type: "button",
        class: "badge " + (state.league === key ? "verified" : "neutral"),
        text: label + (count !== undefined ? " · " + count : ""),
        style: "cursor:pointer",
      });
      button.addEventListener("click", () => {
        state.league = key;
        renderChips(state.doc);
        renderMarkets(state.doc, "game", "market-table");
        renderMarkets(state.doc, "prop", "prop-table");
      });
      host.appendChild(button);
    };
    const total = ((doc && doc.markets) || []).length;
    make("all", "All topics", total);
    leagues.forEach((l) => make(l.key, l.label, l.markets || 0));
  }

  function visibleMarkets(doc, kind) {
    const markets = (doc && doc.markets) || [];
    return markets
      .filter((m) => (kind ? (m.kind || "game") === kind : true))
      .filter((m) => state.league === "all" || m.league === state.league);
  }

  function leagueLabel(doc, key) {
    const league = ((doc && doc.leagues) || []).find((l) => l.key === key);
    return league ? league.label : key || "—";
  }

  function renderMarkets(doc, kind, hostId) {
    const rows = visibleMarkets(doc, kind);
    const labelFor = (key) => leagueLabel(doc, key);
    Z.table(Z.q(hostId), {
      empty: kind === "prop"
        ? "No quoted player-prop market in this topic in the current capture."
        : "No quoted game market in this topic in the current capture.",
      rowClass: (row) => (row.ticker === state.ticker ? "is-selected" : ""),
      columns: [
        { label: "Market", render: (row) => {
            const wrap = Z.el("div");
            wrap.appendChild(Z.el("button", {
              type: "button",
              class: "badge neutral",
              text: "chart",
              style: "cursor:pointer;margin-right:6px",
              onclick: () => selectMarket(row.ticker),
            }));
            wrap.appendChild(Z.el("span", { text: row.ticker }));
            return wrap;
          }, sub: (row) => row.title || "" },
        { label: "Topic", render: (row) => labelFor(row.league) },
        { label: "Line", num: true, render: (row) => lineOf(row) },
        { label: "YES bid / ask", num: true, render: (row) => money(row.yes_bid) + " / " + money(row.yes_ask) },
        { label: "Spread", num: true, render: (row) => (row.spread === null || row.spread === undefined ? "—" : cents(row.spread)) },
        { label: "Ask size", num: true, render: (row) => size(row.yes_ask_size) },
        { label: "Bid size", num: true, render: (row) => size(row.yes_bid_size) },
        { label: "Open interest", num: true, render: (row) => size(row.open_interest) },
        { label: "24h volume", num: true, render: (row) => size(row.volume_24h) },
        { label: "Settles", render: (row) => (row.close_time ? row.close_time.slice(0, 16).replace("T", " ") : "—") },
        { label: "Record", render: (row) => (row.api_market_url ? extLink(row.api_market_url, "API") : "—") },
      ],
      rows,
    });
  }

  function selectMarket(ticker) {
    state.ticker = ticker;
    renderMarkets(state.doc, "game", "market-table");
    renderMarkets(state.doc, "prop", "prop-table");
    renderChart();
    renderLadder();
  }

  function renderWindowButtons() {
    const host = Z.q("window-buttons");
    if (!host) return;
    host.textContent = "";
    WINDOWS.forEach((w) => {
      const button = Z.el("button", {
        type: "button",
        class: "badge " + (state.windowMs === w.ms ? "verified" : "neutral"),
        text: w.label,
        style: "cursor:pointer",
      });
      button.addEventListener("click", () => {
        state.windowMs = w.ms;
        renderWindowButtons();
        applyWindow();
      });
      host.appendChild(button);
    });
  }

  function applyWindow() {
    if (!state.chart) return;
    state.chart.setWindow(state.windowMs);
    const visible = state.chart.visible();
    const note = Z.q("chart-note");
    if (note) {
      const first = visible.length ? visible[0].t : null;
      const last = visible.length ? visible[visible.length - 1].t : null;
      note.textContent = visible.length
        ? `${visible.length} points in view` +
          (first && last ? ` · ${clock(first)} → ${clock(last)}` : "") +
          " · window is drawn from captured points only; no point is interpolated"
        : "No captured points in this window yet — widen the window or wait for the next capture.";
    }
  }

  function renderChart() {
    if (!window.PriceChart) return;
    const canvas = Z.q("price-chart");
    if (!canvas) return;
    const doc = state.doc || {};
    const markets = doc.markets || [];
    const ticker = state.ticker || (markets[0] && markets[0].ticker);
    const market = markets.find((m) => m.ticker === ticker) || null;
    const title = Z.q("chart-title");
    const meta = Z.q("chart-meta");
    // The capture stores epoch SECONDS (the exchange's own unit); the chart draws in
    // milliseconds, so the conversion happens here and nowhere else.
    const points = ((doc.history || {})[ticker] || [])
      .filter((p) => p && typeof p.t === "number" && typeof p.px === "number")
      .map((p) => ({ t: p.t * 1000, v: p.px, src: p.px_src }));

    if (title) title.textContent = market ? market.ticker : "Select a market";
    if (meta) {
      meta.textContent = market
        ? `${market.title || ""} · ${market.status || ""} · bid ${money(market.yes_bid)} / ask ${money(market.yes_ask)} · OI ${size(market.open_interest)}`
        : "No market selected in this capture.";
    }

    if (!state.chart) {
      state.chart = new window.PriceChart(canvas, { windowMs: state.windowMs, yMin: 0, yMax: 1 });
    }
    state.chart.setData(points);
    const jumps = (doc.jumps || []).filter((j) => j.ticker === ticker);
    state.chart.setMarkers(jumps.map((j) => ({ t: j.t * 1000, delta: j.delta })));
    applyWindow();
  }

  function renderEventsStrip(doc) {
    const host = Z.q("events-strip");
    if (!host) return;
    host.textContent = "";
    const markets = ((doc && doc.markets) || []).slice().sort((a, b) => {
      const ca = a.close_time ? Date.parse(a.close_time) : Infinity;
      const cb = b.close_time ? Date.parse(b.close_time) : Infinity;
      return ca - cb;
    }).slice(0, 8);
    if (!markets.length) {
      host.appendChild(Z.el("p", { class: "small muted", text: "No open markets in the current capture." }));
      return;
    }
    const now = Date.now();
    markets.forEach((m) => {
      const chip = Z.el("div", { class: "event-chip" });
      chip.appendChild(Z.el("div", { class: "t", text: m.title || m.ticker }));
      chip.appendChild(Z.el("div", { class: "m", text: m.ticker }));
      const closeMs = m.close_time ? Date.parse(m.close_time) : null;
      let countdown = "close time not stated";
      if (closeMs) {
        const diff = closeMs - now;
        if (diff <= 0) countdown = "close time passed — awaiting resolution";
        else {
          const h = Math.floor(diff / 3600000);
          const min = Math.floor((diff % 3600000) / 60000);
          countdown = "closes in " + (h ? h + "h " : "") + min + "m · " + clock(closeMs);
        }
      }
      const c = Z.el("div", { class: "c" });
      c.appendChild(Z.el("span", { text: `${leagueLabel(doc, m.league)} · bid ${money(m.yes_bid)} / ask ${money(m.yes_ask)} · ${countdown}` }));
      chip.appendChild(c);
      const btn = Z.el("button", { type: "button", class: "badge neutral", text: "chart", style: "cursor:pointer;margin-top:6px" });
      btn.addEventListener("click", () => selectMarket(m.ticker));
      chip.appendChild(btn);
      host.appendChild(chip);
    });
  }

  function renderLadder() {
    const host = Z.q("ladder");
    const meta = Z.q("book-meta");
    const badge = Z.q("book-badge");
    if (!host) return;
    const doc = state.doc || {};
    const markets = doc.markets || [];
    const ticker = state.ticker || (markets[0] && markets[0].ticker);
    const book = ((doc.liquidity || {})[ticker]) || null;
    host.textContent = "";

    if (!book || (!book.yes.length && !book.no.length)) {
      if (badge) { badge.className = "badge unverified"; badge.textContent = "no book in capture"; }
      if (meta) meta.textContent = "The capture did not include a book for this market.";
      return;
    }
    if (badge) { badge.className = "badge verified"; badge.textContent = book.source || "orderbook"; }
    if (meta) {
      meta.textContent =
        `best bid ${money(book.best_bid)} · best ask ${money(book.best_ask)} · spread ${cents(book.spread)} · ` +
        `${book.levels ? book.levels.yes + book.levels.no : book.yes.length + book.no.length} levels captured`;
    }

    const max = Math.max(1, ...book.yes.map((r) => r[1]), ...book.no.map((r) => r[1]));
    const row = (price, contracts, side, mirrored) => {
      const wrap = Z.el("div", { class: "ladder-row", style: "display:grid;grid-template-columns:64px 1fr 96px;gap:8px;align-items:center;font-size:12.5px;margin:3px 0" });
      wrap.appendChild(Z.el("span", { class: "mono", text: money(price), style: "color:" + (side === "yes" ? "var(--accent)" : "var(--danger)") }));
      const bar = Z.el("div", { style: "height:9px;border-radius:3px;background:" + (side === "yes" ? "rgba(74,222,128,.25)" : "rgba(248,113,113,.25)") + ";width:" + Math.max(2, (contracts / max) * 100) + "%" });
      wrap.appendChild(bar);
      wrap.appendChild(Z.el("span", { class: "mono", text: size(contracts) + (mirrored ? " NO" : " YES"), style: "text-align:right;color:var(--text-2)" }));
      return wrap;
    };

    host.appendChild(Z.el("div", { class: "small muted", text: "YES bids (best last)" }));
    book.yes.slice().reverse().forEach((r) => host.appendChild(row(r[0], r[1], "yes", false)));
    host.appendChild(Z.el("div", { class: "small muted", text: "NO bids — each is a YES ask at 1 − price", style: "margin-top:8px" }));
    book.no.slice().reverse().forEach((r) => host.appendChild(row(r[0], r[1], "no", true)));

    // Depth totals: how many contracts rest on each side in the captured levels.
    const yesTotal = book.yes.reduce((s, r) => s + (Number(r[1]) || 0), 0);
    const noTotal = book.no.reduce((s, r) => s + (Number(r[1]) || 0), 0);
    const totals = Z.el("div", { class: "depth-totals" });
    const yesBox = Z.el("div", { class: "depth-total" });
    yesBox.appendChild(Z.el("div", { class: "small muted", text: "YES depth (captured levels)" }));
    yesBox.appendChild(Z.el("div", { class: "v", text: size(yesTotal) + " contracts" }));
    const noBox = Z.el("div", { class: "depth-total" });
    noBox.appendChild(Z.el("div", { class: "small muted", text: "NO depth (captured levels)" }));
    noBox.appendChild(Z.el("div", { class: "v", text: size(noTotal) + " contracts" }));
    totals.appendChild(yesBox);
    totals.appendChild(noBox);
    host.appendChild(totals);
  }

  function renderJumps(doc) {
    const jumps = (doc && doc.jumps) || [];
    const titleOf = (ticker) => {
      const m = ((doc && doc.markets) || []).find((x) => x.ticker === ticker);
      return m ? m.title : null;
    };
    Z.table(Z.q("jump-table"), {
      empty: "No move of $0.10 or more in the captured window. That is a real result, not a missing row.",
      columns: [
        { label: "When", mono: true, render: (row) => clock(row.t * 1000) },
        { label: "Market", render: (row) => row.ticker, sub: (row) => titleOf(row.ticker) || "" },
        { label: "Topic", render: (row) => leagueLabel(doc, row.league) },
        { label: "From → to", num: true, render: (row) => money(row.from) + " → " + money(row.to) },
        { label: "Move", num: true, render: (row) => (row.delta > 0 ? "+" : "") + cents(row.delta) },
        { label: "Basis", render: (row) => row.px_src },
        { label: "Cause", render: () => Z.el("span", { class: "badge unverified", text: "unverified" }) },
        { label: "Check", render: (row) => {
            const span = Z.el("span");
            if (row.api_market_url) span.appendChild(extLink(row.api_market_url, "API"));
            span.appendChild(document.createTextNode(" · "));
            span.appendChild(extLink(CANVAS_URL, "Canvas"));
            span.appendChild(document.createTextNode(" · "));
            span.appendChild(extLink(newsSearchUrl({ ...row, title: titleOf(row.ticker) }), "news search"));
            return span;
          } },
      ],
      rows: jumps,
    });
  }

  function renderResolutions(doc) {
    const rows = (doc && doc.resolutions) || [];
    Z.table(Z.q("resolution-table"), {
      empty: "No settled market in the current capture window.",
      columns: [
        { label: "Settled (UTC)", mono: true, render: (row) => (row.settlement_ts || "—").replace("T", " ").slice(0, 19) },
        { label: "Event", render: (row) => row.event_ticker },
        { label: "Market", render: (row) => row.title || row.ticker, sub: (row) => row.ticker },
        { label: "Topic", render: (row) => leagueLabel(doc, row.league) },
        { label: "Line", num: true, render: (row) => lineOf(row) },
        { label: "Resolved", render: (row) => {
            const result = String(row.result || "").toLowerCase();
            const cls = result === "yes" ? "verified" : result === "no" ? "danger" : "unverified";
            return Z.el("span", { class: "badge " + cls, text: result ? result.toUpperCase() : "—" });
          } },
        { label: "YES pays", num: true, render: (row) => money(row.settlement_value_dollars) },
        { label: "Settlement source", render: (row) => {
            const sources = row.settlement_sources || [];
            if (!sources.length) return "—";
            const span = Z.el("span");
            sources.slice(0, 2).forEach((s, i) => {
              if (i) span.appendChild(document.createTextNode(" · "));
              span.appendChild(extLink(s.url, s.name || s.url));
            });
            return span;
          } },
        { label: "Record", render: (row) => (row.api_market_url ? extLink(row.api_market_url, "API") : "—") },
      ],
      rows,
    });
  }

  function renderProvenance(doc) {
    const host = Z.q("provenance-card");
    if (!host) return;
    host.textContent = "";
    const rows = (doc && doc.provenance) || [];
    const errors = (doc && doc.errors) || [];
    const card = Z.el("div", { class: "card" });
    const counts = (doc && doc.counts) || {};
    card.appendChild(Z.el("p", {
      class: "card-sub",
      text:
        `${counts.requests || rows.length} requests · ${counts.requests_ok || 0} answered 200 · ` +
        `${errors.length} recorded errors · document generated ${doc && doc.generated_at ? clock(Date.parse(doc.generated_at)) : "never"}`,
    }));
    host.appendChild(card);
    // Z.table clears its container, so it gets its own host rather than the card's parent.
    const tableHost = Z.el("div");
    host.appendChild(tableHost);
    Z.table(tableHost, {
      empty: "No capture has been made yet, so there is nothing to trace.",
      columns: [
        { label: "URL", render: (row) => extLink(row.url, Z.fmt.short(row.url.replace(/^https?:\/\//, ""), 64)) },
        { label: "Status", num: true, render: (row) => String(row.status) },
        { label: "Retrieved (UTC)", mono: true, render: (row) => row.retrieved_at },
        { label: "Bytes", num: true, render: (row) => size(row.bytes) },
        { label: "SHA-256", mono: true, render: (row) => shortHash(row.sha256) },
      ],
      rows: rows.slice(0, 40),
    });
    if (rows.length > 40) {
      const details = Z.el("details", { style: "margin-top:8px" });
      details.appendChild(Z.el("summary", { class: "small muted", text: `show all ${rows.length} requests` }));
      const all = Z.el("div");
      Z.table(all, {
        columns: [
          { label: "URL", render: (row) => extLink(row.url, Z.fmt.short(row.url.replace(/^https?:\/\//, ""), 64)) },
          { label: "Status", num: true, render: (row) => String(row.status) },
          { label: "Retrieved (UTC)", mono: true, render: (row) => row.retrieved_at },
          { label: "SHA-256", mono: true, render: (row) => row.sha256 },
        ],
        rows,
      });
      details.appendChild(all);
      host.appendChild(details);
    }
    if (errors.length) {
      const details = Z.el("details", { style: "margin-top:8px" });
      details.appendChild(Z.el("summary", { class: "small muted", text: `${errors.length} recorded request errors` }));
      const list = Z.el("ul", { class: "prose" });
      errors.slice(0, 25).forEach((e) => list.appendChild(Z.el("li", { text: `${e.url} — ${e.detail}` })));
      details.appendChild(list);
      host.appendChild(details);
    }
  }

  /* Static, hand-reviewed review items. They are text + links only: no number here is fetched,
     so nothing here can drift out of sync with a source. */
  const FLAGS = [
    {
      id: "K-F1",
      item: "DraftKings price comparison is absent",
      detail: "No sportsbook price has been verified, so the “beats the price” column does not exist. The board shows the exchange's own quote and nothing else.",
      needs: "A reachable, permitted DraftKings feed (or a licensed odds vendor) plus a capture that records its URL and payload hash.",
      source: ["DraftKings NBA", "https://sportsbook.draftkings.com/leagues/basketball/nba"],
    },
    {
      id: "K-F2",
      item: "Only API record links are published, not kalshi.com page links",
      detail: "The human-facing web URL for a market or event was not verified from here, so every “API” link points at the documented Trade API host instead of a guessed page path.",
      needs: "A verified example of the public market-page URL pattern.",
      source: ["Kalshi Trade API (servers)", "https://docs.kalshi.com/openapi.yaml"],
    },
    {
      id: "K-F3",
      item: "A jump has no published cause",
      detail: "Moves of $0.10 or more are measured from the captured series. No news item is attached, because attaching one would be an inference dressed as a fact.",
      needs: "A timestamped news feed with stable URLs that can be matched to a jump by time, then human review per match.",
      source: ["Kalshi Trade API — candlesticks", "https://docs.kalshi.com/openapi.yaml"],
    },
    {
      id: "K-F4",
      item: "Demo liquidity is not real liquidity",
      detail: "Sizes and open interest come from the demo exchange. They show the book's shape, not what a real order would fill at.",
      needs: "Production market data, or a documented statement from the exchange that demo books mirror production.",
      source: ["Exchange status (demo)", "https://external-api.demo.kalshi.co/trade-api/v2/exchange/status"],
    },
    {
      id: "K-F5",
      item: "Five candidate series answered 404 and are shown as absent",
      detail: "On the 2026-12-17T03:41Z capture: KXNBATHREES, KXNFLRUSHYDS, KXNFLRECEPTIONS, KXNCAABPTS and KXNCAAWBPTS did not exist. They are recorded as absent rather than as an empty board.",
      needs: "An authoritative series list from the exchange instead of a candidate list.",
      source: ["Series record (example)", "https://external-api.demo.kalshi.co/trade-api/v2/series/KXNBAPTS"],
    },
    {
      id: "K-F6",
      item: "No player-prop pick is published",
      detail: "The 9-of-10 gate needs per-player game logs and an official line to compare against. Neither is ingested, so prop rows show quotes and resolutions but no pick.",
      needs: "Official box scores (per-game player logs) and a verified sportsbook line, both hash-stamped per capture.",
      source: ["NBA stats", "https://www.nba.com/stats/players/traditional"],
    },
    {
      id: "K-F7",
      item: "Paper P&L on this board is not settled from official finals",
      detail: "Resolutions here are the exchange's own result field. A paper trade booked at a capture price is not the same as a verified settlement against an official box score.",
      needs: "The verified-finals feed already specified in the project plan, matched to each market's settlement source.",
      source: ["NBA official site", "https://www.nba.com"],
    },
  ];

  /* Spot checks are recorded by hand, with what was compared and what came back. They are not
     generated, because a generated "verified" badge is worth nothing. */
  const SPOT_CHECKS = [
    {
      when: "2026-12-17",
      market: "KXNBAPRA-26DEC16GSWIND-INDANEMBHARD2-15",
      compared: "Resolution: result, settlement_ts, settlement_value against GET /markets/{ticker}",
      found: "result=yes, settlement_ts=2026-12-17T03:02:05.752695Z, settlement_value=1.0000 — identical to the capture",
      source: ["API record", "https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPRA-26DEC16GSWIND-INDANEMBHARD2-15"],
    },
    {
      when: "2026-12-17",
      market: "KXNBAPTS-26DEC16MILHOU-MILBBURRIES0-15",
      compared: "Quote recorded at 03:52:41Z (bid 0.23 / ask 0.34) against the exchange's 1-minute candlestick for that minute",
      found: "Candle 1797479520 (03:52Z): yes_bid close 0.23, yes_ask close 0.34 — matches the capture",
      source: ["Candlesticks", "https://external-api.demo.kalshi.co/trade-api/v2/series/KXNBAPTS/markets/KXNBAPTS-26DEC16MILHOU-MILBBURRIES0-15/candlesticks?period_interval=1&start_ts=1797478100&end_ts=1797480000"],
    },
    {
      when: "2026-12-17",
      market: "KXNBAPTS-26DEC16MILHOU-MILBBURRIES0-15",
      compared: "Line, open interest, volume, ask/bid size, close time against GET /markets/{ticker}",
      found: "floor_strike 14.5, strike_type greater, OI 10.00, volume 10.00, sizes 457.80, close 2026-12-19T01:30:00Z — all as published",
      source: ["API record", "https://external-api.demo.kalshi.co/trade-api/v2/markets/KXNBAPTS-26DEC16MILHOU-MILBBURRIES0-15"],
    },
  ];

  function renderSpotChecks() {
    const host = Z.q("spotcheck-table");
    if (!host) return;
    Z.table(host, {
      columns: [
        { label: "Date", mono: true, render: (row) => row.when },
        { label: "Market", render: (row) => row.market },
        { label: "What was compared", render: (row) => row.compared },
        { label: "What came back", render: (row) => row.found },
        { label: "Source", render: (row) => extLink(row.source[1], row.source[0]) },
      ],
      rows: SPOT_CHECKS,
    });
  }

  const QUESTIONS = [
    {
      id: "Q-K1",
      question: "Which prop series does the exchange actually list, and per player?",
      why: "Five candidate tickers 404'd. Without an authoritative list, the board can only show the series it happened to find.",
      resolution: "Enumerate series from the exchange itself, or ask the exchange for the list.",
    },
    {
      id: "Q-K2",
      question: "Is demo liquidity representative enough to test a strategy?",
      why: "If demo sizes are synthetic, a fill assumption built on them is a simulation of a simulation.",
      resolution: "A statement from the exchange, or a side-by-side capture against production data.",
    },
    {
      id: "Q-K3",
      question: "Which source settles a prop when the league and the exchange disagree?",
      why: "The series record names the league and ESPN; a stat correction between those two is a real edge case.",
      resolution: "Adopt the settlement source named in the series record as authoritative and record it per market.",
    },
    {
      id: "Q-K4",
      question: "Do we have permission to read sportsbook prices at all?",
      why: "The whole “beats the price” premise needs a legally usable price feed.",
      resolution: "Written terms-of-use review, or a licensed odds vendor.",
    },
  ];

  function renderFlags() {
    const host = Z.q("flag-table");
    if (!host) return;
    Z.table(host, {
      columns: [
        { label: "ID", mono: true, render: (row) => row.id },
        { label: "Item", render: (row) => row.item },
        { label: "Why it is flagged", render: (row) => row.detail },
        { label: "What would clear it", render: (row) => row.needs },
        { label: "Source", render: (row) => extLink(row.source[1], row.source[0]) },
      ],
      rows: FLAGS,
    });
  }

  function renderQuestions() {
    const host = Z.q("question-table");
    if (!host) return;
    Z.table(host, {
      columns: [
        { label: "ID", mono: true, render: (row) => row.id },
        { label: "Question", render: (row) => row.question },
        { label: "Why it blocks a decision", render: (row) => row.why },
        { label: "What would answer it", render: (row) => row.resolution },
      ],
      rows: QUESTIONS,
    });
  }

  function renderAll(doc) {
    renderBadge(doc);
    renderStats(doc);
    renderEventsStrip(doc);
    renderChips(doc);
    renderMarkets(doc, "game", "market-table");
    renderMarkets(doc, "prop", "prop-table");
    renderWindowButtons();
    renderChart();
    renderLadder();
    renderJumps(doc);
    renderResolutions(doc);
    renderProvenance(doc);
    renderFlags();
    renderSpotChecks();
    renderQuestions();
  }

  async function pollOnce() {
    if (state.paused) return;
    try {
      const doc = await loadDocument(true);
      state.lastPollAt = Date.now();
      state.pollFailures = 0;
      if (doc && (doc.markets || []).length) renderAll(doc);
      else renderBadge(doc);
    } catch (error) {
      state.pollFailures += 1;
      renderBadge(state.doc);
    }
  }

  function startPoll() {
    if (state.pollTimer) clearInterval(state.pollTimer);
    state.pollTimer = setInterval(pollOnce, POLL_MS);
    if (state.ageTimer) clearInterval(state.ageTimer);
    // Keep the age label + countdowns honest between polls.
    state.ageTimer = setInterval(() => {
      if (!state.paused && state.doc) {
        renderBadge(state.doc);
        renderEventsStrip(state.doc);
      }
    }, 30000);
  }

  function renderEmpty(error) {
    renderBadge(null);
    renderStats(null);
    const host = Z.q("market-table");
    renderNotice(host, "No capture document yet", [
      "This page reads data/kalshi_sports.json, which the scheduled “Kalshi sports capture” workflow writes from a GitHub runner.",
      error && error.status === 404
        ? "That file is not present in this checkout, so no market is shown — an empty board, not a broken one."
        : "The document could not be read: " + (error ? error.message : "unknown error"),
      "Nothing is filled in from memory or from a previous page load. Blank means unverified.",
    ], true);
    Z.q("chart-title") && (Z.q("chart-title").textContent = "Select a market");
    Z.q("book-meta") && (Z.q("book-meta").textContent = "No book captured.");
    Z.q("ladder") && (Z.q("ladder").textContent = "");
    renderJumps(null);
    renderResolutions(null);
    renderProvenance(null);
    renderFlags();
    renderSpotChecks();
    renderQuestions();
    renderWindowButtons();
  }

  async function start(force) {
    try {
      const doc = await loadDocument(force);
      // Render whenever the document carries rows; the badge (not the presence of a table)
      // tells the reader whether those rows came from the exchange or from a fixture.
      if (!doc || !(doc.markets || []).length) {
        renderEmpty(null);
        if (doc && doc.note) {
          const note = Z.q("capture-note");
          if (note) note.textContent = doc.note;
        }
        return;
      }
      renderAll(doc);
    } catch (error) {
      // A missing document is a state, not an exception to shout about: render it calmly.
      renderEmpty(error);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const button = Z.q("reload-btn");
    if (button) {
      button.addEventListener("click", () => {
        state.doc = null;
        start(true);
      });
    }
    const pause = Z.q("pause-btn");
    if (pause) {
      pause.addEventListener("click", () => {
        state.paused = !state.paused;
        pause.textContent = state.paused ? "Resume auto-poll" : "Pause auto-poll";
        pause.setAttribute("aria-pressed", state.paused ? "true" : "false");
        if (state.paused) {
          if (state.pollTimer) clearInterval(state.pollTimer);
          state.pollTimer = null;
          if (state.doc) renderBadge(state.doc);
        } else {
          startPoll();
          pollOnce();
        }
      });
    }
    renderWsBadge();
    probeWs();
    startPoll();
    start(false);
  });
})();
