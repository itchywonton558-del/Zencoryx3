/* Live market tracker for kalshi.html.

   Three feed tiers, and the page always says which one it is showing:
     REAL      -> data/kalshi_sports.json   written only by scripts/kalshi_sports.py
                  from Kalshi demo-exchange HTTP responses: markets, per-ticker
                  price history, order-book liquidity, >= $0.10 jumps, resolutions
                  and one provenance row per request. Accepted only when
                  data_class === "LIVE" (a SYNTHETIC fixture is never charted here).
     LIVE      -> data/live/markets.json    written by the refresh workflow; accepted only
                  when data_class === "LIVE" (synthetic input falls through).
     SIMULATED -> data/markets.json         synthetic paths from pipeline/sim/market_sim.py.

   Neither REAL nor LIVE invents a point, a size or a cause: the chart only plots
   what the capture recorded, the ladder only shows resting contracts, and a move
   of >= $0.10 is labelled "cause unverified" until someone attaches a source. */
(function () {
  "use strict";

  const WINDOWS = [
    ["30s", 30 * 1000], ["1m", 60 * 1000], ["5m", 5 * 60 * 1000],
    ["15m", 15 * 60 * 1000], ["1h", 60 * 60 * 1000], ["6h", 6 * 60 * 60 * 1000],
    ["24h", 24 * 60 * 60 * 1000], ["all", Infinity],
  ];

  const REAL_URL = "data/kalshi_sports.json";
  const LIVE_URL = "data/live/markets.json";
  const REAL_POLL_MS = 60 * 1000;
  const LIVE_POLL_MS = 30 * 1000;

  const S = {
    markets: [], current: null, chart: null, history: [], feed: [],
    windowMs: 5 * 60 * 1000, paused: false, mode: "SIMULATED", rng: null,
    x: 0, last: null, lastBasis: null, book: null, events: [], jumps: 0,
    liveFailures: 0, lastLiveTs: null, pollTick: 0,
    cap: null, pollUrl: null,
  };

  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function gauss(rng) {
    let u = 0, v = 0;
    while (u === 0) u = rng();
    while (v === 0) v = rng();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  const logit = (p) => Math.log(p / (1 - p));
  const expit = (x) => 1 / (1 + Math.exp(-x));
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  /* ---- feed tiers ------------------------------------------------------- */

  // REAL capture -> tracker schema. Every field is copied from the document;
  // nothing is derived except the YES-ask side of the ladder (1 - NO bid) and
  // the millisecond conversion of the capture's second timestamps.
  function fromSports(cap) {
    const hist = cap.history || {};
    const liq = cap.liquidity || {};
    const jumps = (cap.jumps || []).slice().sort((a, b) => b.t - a.t);
    const resBy = new Map((cap.resolutions || []).map((r) => [r.ticker, r]));
    return (cap.markets || []).map((m) => {
      const points = (hist[m.ticker] || [])
        .filter((p) => Number.isFinite(p.t) && Number.isFinite(p.px))
        .map((p) => ({ t: Math.round(p.t * 1000), v: p.px, basis: p.px_src || null }));
      const res = resBy.get(m.ticker) || null;
      return {
        market_ticker: m.ticker,
        title: m.title,
        category: (m.league || "sports").toUpperCase(),
        status: m.status || null,
        close_time: m.close_time || null,
        occurrence: m.occurrence_datetime || null,
        result: m.result || (res && res.result) || null,
        settlement_ts: m.settlement_ts || (res && res.settlement_ts) || null,
        settlement_value: m.settlement_value_dollars != null
          ? m.settlement_value_dollars : (res && res.settlement_value_dollars),
        api_market_url: m.api_market_url || null,
        api_event_url: m.api_event_url || null,
        quote: {
          bid: m.yes_bid, ask: m.yes_ask, last: m.last_price, prev: m.previous_price,
          bid_size: m.yes_bid_size, ask_size: m.yes_ask_size,
          volume: m.volume, volume_24h: m.volume_24h, open_interest: m.open_interest,
        },
        points,
        book: bookFromLiquidity(liq[m.ticker] || null),
        jumps: jumps.filter((j) => j.ticker === m.ticker).map(jumpFromCapture),
      };
    });
  }

  function jumpFromCapture(j) {
    return {
      t: Math.round(j.t * 1000), from: j.from, to: j.to, delta: j.delta,
      ticker: j.ticker, league: j.league || null,
      link: j.api_market_url || null, linkLabel: "market record",
      cause: "cause unverified — no public source attached",
    };
  }

  // Order book -> ladder rows. `yes` holds resting YES bids; `no` holds resting
  // NO bids, so the YES-ask side is their mirror at 1 - p (binary identity,
  // same derivation scripts/kalshi_sports.py uses for best_ask).
  function bookFromLiquidity(liq) {
    if (!liq || !Array.isArray(liq.yes)) return null;
    const levels = new Map();
    const put = (price, side, size) => {
      if (typeof price !== "number" || typeof size !== "number") return;
      const key = price.toFixed(2);
      const l = levels.get(key) ||
        { bid_price: null, bid_contracts: null, ask_price: null, ask_contracts: null };
      l[side + "_price"] = price;
      l[side + "_contracts"] = size;
      levels.set(key, l);
    };
    liq.yes.forEach((row) => put(row[0], "bid", row[1]));
    (liq.no || []).forEach((row) => put(Number((1 - row[0]).toFixed(2)), "ask", row[1]));
    const sorted = Array.from(levels.values()).sort((a, b) =>
      (a.bid_price != null ? a.bid_price : a.ask_price) -
      (b.bid_price != null ? b.bid_price : b.ask_price));
    const sizeAt = (side, price) => {
      if (typeof price !== "number") return null;
      const l = sorted.find((x) => x[side + "_price"] === price);
      return l && typeof l[side + "_contracts"] === "number"
        ? l[side + "_contracts"] : null;
    };
    return {
      levels: sorted,
      best_bid: liq.best_bid, best_ask: liq.best_ask, spread: liq.spread,
      best_bid_size: sizeAt("bid", liq.best_bid),
      best_ask_size: sizeAt("ask", liq.best_ask),
      depth_yes: liq.depth_yes, depth_no: liq.depth_no,
      source: liq.source || "orderbook",
      ask_derivation: "YES ask sizes are resting NO bids at 1 − p.",
    };
  }

  function mapPointSeries(markets) {
    return markets.map((m) => ({
      ...m,
      points: (m.prices || []).map((p) => ({
        t: new Date(p.ts).getTime(), v: p.yes_price, basis: p.price_basis || null,
      })).filter((p) => Number.isFinite(p.t) && Number.isFinite(p.v)),
    }));
  }

  async function load() {
    // 1) REAL: the provenance-stamped capture of the Kalshi demo exchange.
    try {
      const r = await fetch(REAL_URL, { cache: "no-store" });
      if (r.ok) {
        const cap = await r.json();
        if (cap && cap.data_class === "LIVE" && Array.isArray(cap.markets) && cap.markets.length) {
          S.mode = "REAL";
          S.cap = cap;
          S.markets = fromSports(cap);
          S.pollUrl = REAL_URL;
        }
      }
    } catch (e) { /* capture absent: fall through to the next tier */ }

    // 2) LIVE: the refresh workflow's snapshot.
    if (S.mode !== "REAL") {
      try {
        const r = await fetch(LIVE_URL, { cache: "no-store" });
        if (r.ok) {
          const live = await r.json();
          if (live && live.data_class === "LIVE" && Array.isArray(live.markets) && live.markets.length) {
            S.mode = "LIVE";
            S.markets = mapPointSeries(live.markets);
            S.pollUrl = LIVE_URL;
          }
        }
      } catch (e) { /* no workflow snapshot: fall through */ }
    }

    // 3) SIMULATED: synthetic paths, labelled as such everywhere.
    if (S.mode !== "REAL" && S.mode !== "LIVE") {
      const sim = await Z.data("markets.json");
      S.mode = "SIMULATED";
      S.markets = mapPointSeries(sim.markets || []);
    }

    try {
      const ev = await Z.data("events.json");
      S.events = ev.events || [];
    } catch (e) { S.events = []; }

    buildControls();
    select(0);
  }

  /* ---- controls & chrome ------------------------------------------------ */

  function buildControls() {
    const sel = Z.q("market-select");
    if (sel) {
      sel.textContent = "";
      S.markets.forEach((m, i) => {
        const o = document.createElement("option");
        o.value = String(i);
        o.textContent = m.title + "  ·  " + m.market_ticker;
        sel.appendChild(o);
      });
      sel.addEventListener("change", () => select(Number(sel.value)));
    }

    const tf = Z.q("tf-buttons");
    if (tf) {
      tf.textContent = "";
      WINDOWS.forEach(([label, ms]) => {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = label;
        b.setAttribute("aria-pressed", ms === S.windowMs ? "true" : "false");
        b.addEventListener("click", () => {
          S.windowMs = ms;
          tf.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", "false"));
          b.setAttribute("aria-pressed", "true");
          if (S.chart) S.chart.setWindow(ms);
          renderViewStats();
        });
        tf.appendChild(b);
      });
    }

    const pause = Z.q("pause-btn");
    if (pause) {
      pause.addEventListener("click", () => {
        S.paused = !S.paused;
        pause.textContent = S.paused ? "Resume feed" : "Pause feed";
        pause.setAttribute("aria-pressed", S.paused ? "true" : "false");
      });
    }

    const badge = Z.q("feed-badge");
    const session = Z.q("session-note");
    const note = Z.q("feed-note");
    if (S.mode === "REAL") {
      const cap = S.cap || {};
      const counts = cap.counts || {};
      if (badge) {
        badge.textContent = "REAL · Kalshi demo capture";
        badge.className = "badge verified";
      }
      if (session) {
        session.textContent = "capture " + Z.fmt.ts(cap.generated_at) +
          " · " + (counts.history_points || S.markets.reduce((a, m) => a + m.points.length, 0)) +
          " price points · " + (counts.resolutions || (cap.resolutions || []).length) +
          " resolutions · " + (cap.provenance || []).length + " provenance URLs";
      }
      if (note) {
        note.textContent = "Prices, depth and jumps come from data/kalshi_sports.json — a " +
          "scheduled capture of the Kalshi demo exchange's public API (no credentials). The page " +
          "re-reads the file every 60s; between captures the chart holds the last recorded points. " +
          "If the capture is absent or not data_class LIVE, the page falls back to " +
          "data/live/markets.json and then to the synthetic simulator, and the badge says so.";
      }
    } else if (S.mode === "LIVE") {
      if (badge) {
        badge.textContent = "LIVE demo feed";
        badge.className = "badge verified";
      }
      if (session) {
        session.textContent = "Prices come from data/live/markets.json, written by the refresh " +
          "workflow against the Kalshi demo API.";
      }
      if (note) {
        note.textContent = "The refresh workflow wrote data/live/markets.json from the Kalshi " +
          "demo API. The page re-reads it every 30s; between polls the chart holds. No point is " +
          "interpolated.";
      }
    } else {
      if (badge) {
        badge.textContent = "SIMULATED feed";
        badge.className = "badge simulated";
      }
      if (session) {
        session.textContent = "No capture found; running the simulator so the UI can be reviewed.";
      }
      if (note) {
        note.textContent = "Prices are synthetic (pipeline/sim/market_sim.py). No demo order has " +
          "been placed from this page: the demo API host is unreachable from the build " +
          "environment. The chart, ladder and jump detector are the production code path — only " +
          "the feed is simulated.";
      }
    }
  }

  function select(i) {
    const m = S.markets[i];
    if (!m) return;
    S.current = m;
    S.history = m.points.slice(-1500);
    const lastPoint = S.history.length ? S.history[S.history.length - 1] : null;
    S.last = lastPoint ? lastPoint.v : null;
    S.lastBasis = lastPoint ? (lastPoint.basis || null) : null;
    S.x = Number.isFinite(S.last) ? logit(clamp(S.last, 0.02, 0.98)) : 0;
    S.rng = mulberry32(1000 + i * 7);
    S.book = m.book ? JSON.parse(JSON.stringify(m.book)) : { levels: [] };
    S.feed = [];
    S.jumps = 0;

    if (S.mode === "REAL" && S.cap && Array.isArray(S.cap.jumps)) {
      // The capture's own jump list spans every published market, so a move on
      // a neighbouring ticker stays visible while you chart this one.
      S.cap.jumps.slice().sort((a, b) => b.t - a.t).forEach((j) => addFeed(jumpFromCapture(j), false));
    } else {
      (m.jumps || []).slice(-8).forEach((j) => addFeed({
        t: new Date(j.to_ts || j.t).getTime(),
        from: j.from_price != null ? j.from_price : j.from,
        to: j.to_price != null ? j.to_price : j.to,
        delta: j.delta, cause: j.cause_note || "no attributable source",
        ticker: m.market_ticker,
      }, false));
    }

    const canvas = Z.q("price-chart");
    if (canvas) {
      if (!S.chart) {
        S.chart = new PriceChart(canvas, { windowMs: S.windowMs, yMin: 0, yMax: 1 });
      }
      S.chart.setMarkers(S.history.filter((p, idx) => {
        if (idx === 0) return false;
        const prev = S.history[idx - 1];
        return p.basis && prev.basis && p.basis === prev.basis &&
          Number.isFinite(p.v) && Number.isFinite(prev.v) && Math.abs(p.v - prev.v) >= 0.1;
      }).map((p) => ({ t: p.t, delta: p.v })));
      S.chart.setWindow(S.windowMs);
      S.chart.setData(S.history);
    }
    renderHeader(m);
    renderBook();
    renderViewStats();
    renderEventState(m);
    renderFeed();
  }

  function renderHeader(m) {
    const h = Z.q("market-title");
    if (h) h.textContent = m.title;
    const meta = Z.q("market-meta");
    if (meta) {
      if (S.mode === "REAL") {
        const bits = [m.category + " · " + m.market_ticker];
        if (m.close_time) bits.push("closes " + Z.fmt.ts(m.close_time));
        if (m.quote && typeof m.quote.bid === "number" && typeof m.quote.ask === "number") {
          bits.push("bid/ask $" + m.quote.bid.toFixed(2) + "/$" + m.quote.ask.toFixed(2));
        }
        if (m.quote && typeof m.quote.last === "number") bits.push("last $" + m.quote.last.toFixed(2));
        if (m.quote && typeof m.quote.open_interest === "number") {
          bits.push("OI " + Z.fmt.int(m.quote.open_interest));
        }
        meta.textContent = bits.join(" · ");
      } else {
        meta.textContent = m.category.toUpperCase() + " · " + m.market_ticker +
          " · window " + (m.window ? m.window.from + " → " + m.window.to : "n/a");
      }
    }
    const note = Z.q("chart-note");
    if (note) {
      note.textContent = S.mode === "REAL"
        ? "Points are recorded capture snapshots from the demo exchange (roughly every 10 minutes, " +
          "plus trade ticks). A 30s window may legitimately hold a single point — widen the " +
          "window. No point is interpolated."
        : S.mode === "LIVE"
          ? "Points come from the refresh-workflow snapshot; the chart holds between polls. " +
            "Official trades and derived midpoints are labelled; missing values are not interpolated."
          : "Synthetic session: the simulator ticks once a second so the UI can be reviewed.";
    }
  }

  function renderEventState(m) {
    const host = Z.q("event-state");
    if (!host) return;
    host.textContent = "";

    if (S.mode === "REAL") {
      if (m.result) {
        host.appendChild(Z.badge("VERIFIED",
          "resolved " + String(m.result).toUpperCase() + " (exchange record)"));
        const d = document.createElement("span");
        d.className = "small muted";
        d.textContent = "  settled " + Z.fmt.ts(m.settlement_ts) + " · ";
        host.appendChild(d);
      } else {
        host.appendChild(Z.badge("OPEN", "open · not resolved"));
        const d = document.createElement("span");
        d.className = "small muted";
        d.textContent = "  " + (m.close_time ? "closes " + Z.fmt.ts(m.close_time) : "close time not in capture") + " · ";
        host.appendChild(d);
      }
      if (m.api_market_url) {
        const a = document.createElement("a");
        a.href = m.api_market_url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = "exchange market record";
        host.appendChild(a);
      }
      const resCount = (S.cap && S.cap.resolutions || []).length;
      if (resCount) {
        const s = document.createElement("span");
        s.className = "small muted";
        s.textContent = "  · this capture also recorded " + resCount +
          " finalized markets — see the live sports board";
        host.appendChild(s);
        const a2 = document.createElement("a");
        a2.href = "live-sports.html";
        a2.textContent = " ";
        // keep the link inside the note for one-click review
        s.appendChild(a2);
        a2.textContent = "→";
      }
      return;
    }

    const ev = S.events.find((e) => e.market_ticker === m.market_ticker);
    if (!ev) {
      host.appendChild(Z.badge("UNVERIFIED", "no tracked event"));
    } else {
      const stateBadge = Z.badge(ev.state === "settled" ? "VERIFIED" : "SIMULATED", ev.state);
      const res = ev.resolution ? Z.badge(ev.resolution === "YES" ? "VERIFIED" : "BLOCKED", "resolution " + ev.resolution)
        : Z.badge("UNVERIFIED", "unresolved");
      host.appendChild(stateBadge);
      host.appendChild(document.createTextNode(" "));
      host.appendChild(res);
      const d = document.createElement("span");
      d.className = "small muted";
      d.textContent = "  " + (ev.resolved_at ? "resolved " + Z.fmt.ts(ev.resolved_at) : "still open") +
        (ev.settled_at ? " · settled " + Z.fmt.ts(ev.settled_at) : " · not settled");
      host.appendChild(d);
    }
    if (S.mode === "LIVE" && m.market_url) {
      const link = document.createElement("a");
      link.href = m.market_url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "official market record (manual review)";
      host.appendChild(document.createTextNode(" · "));
      host.appendChild(link);
    }
  }

  /* ---- ticking ---------------------------------------------------------- */

  function tick() {
    if (S.paused || !S.current) return;
    if (S.mode === "REAL" || S.mode === "LIVE") {
      // Real feeds: poll the snapshot file, never invent points. The file is
      // rewritten by the capture/refresh job; between polls the chart holds.
      S.pollTick += 1;
      const period = S.mode === "REAL" ? REAL_POLL_MS : LIVE_POLL_MS;
      if (S.pollTick * 1000 >= period) {
        S.pollTick = 0;
        if (S.mode === "REAL") pollReal();
        else pollLive();
      }
      renderFeedAge();
      return;
    }
    const rng = S.rng;
    S.x += gauss(rng) * 0.0075;
    if (rng() < 0.0018) S.x += (rng() < 0.5 ? -1 : 1) * (0.3 + rng() * 0.7);
    const v = Number(clamp(expit(S.x), 0.02, 0.98).toFixed(3));
    const prev = S.last;
    const t = Date.now();
    S.history.push({ t, v });
    if (S.history.length > 5000) S.history.shift();
    S.last = v;
    if (S.chart) {
      S.chart.push({ t, v });
      if (Math.abs(v - prev) >= 0.1) {
        S.chart.setMarkers(S.chart.markers.concat([{ t, delta: v - prev }]));
        S.chart.draw();
        S.jumps += 1;
        addFeed({ t, from: prev, to: v, delta: v - prev, cause: "cause unverified — no public source attached" }, true);
      }
    }
    jitterBook();
    renderViewStats();
    renderBook();
  }

  function jitterBook() {
    if (!S.book || !S.book.levels) return;
    S.book.levels.forEach((l) => {
      l.bid_contracts = Math.max(1, Math.round(l.bid_contracts * (0.95 + Math.random() * 0.1)));
      l.ask_contracts = Math.max(1, Math.round(l.ask_contracts * (0.95 + Math.random() * 0.1)));
    });
    const best = S.book.levels[0];
    if (best) {
      S.book.best_bid = best.bid_price;
      S.book.best_ask = best.ask_price;
      S.book.best_bid_size = best.bid_contracts;
      S.book.best_ask_size = best.ask_contracts;
      S.book.spread = Number((best.ask_price - best.bid_price).toFixed(3));
    }
  }

  /* ---- stats, ladder, feed --------------------------------------------- */

  function renderViewStats() {
    const host = Z.q("chart-stats");
    if (!host) return;
    const numeric = (v) => typeof v === "number" && Number.isFinite(v);
    const vis = S.chart ? S.chart.visible() : S.history;
    const first = vis.length ? vis[0].v : S.last;
    const last = S.last;
    const chg = numeric(first) && numeric(last) ? last - first : null;
    const b = S.book || {};
    const levels = Array.isArray(b.levels) ? b.levels : [];
    const completePair = (price, size) =>
      (price == null && size == null) || (numeric(price) && numeric(size));
    const liquidityComplete = levels.length > 0 && levels.every((l) =>
      completePair(l.bid_price, l.bid_contracts) && completePair(l.ask_price, l.ask_contracts));
    const liq = liquidityComplete ? levels.reduce((a, l) =>
      a + (numeric(l.bid_price) ? l.bid_contracts * l.bid_price : 0) +
          (numeric(l.ask_price) ? l.ask_contracts * l.ask_price : 0), 0) : null;
    const jumpsInView = (S.chart ? S.chart.markers : []).filter((m) => vis.length && m.t >= vis[0].t).length;
    const basisLabels = {
      last_trade: ["Last price", "official last trade"],
      trade: ["Last price", "official last trade"],
      derived_mid: ["Midpoint (derived)", "mean of official bid/ask · not a trade"],
      mid: ["Midpoint (derived)", "mean of official bid/ask · not a trade"],
      snapshot_ask: ["Snapshot ask", "official ask · not a trade"],
    };
    const priceLabel = S.mode === "SIMULATED" ? ["Simulated price", "synthetic path"] :
      (basisLabels[S.lastBasis] || ["Reference price", "price basis not supplied"]);
    const hasAskDepth = numeric(b.best_ask) && numeric(b.best_ask_size);

    const items = [
      { label: priceLabel[0], value: numeric(last) ? "$" + last.toFixed(3) : "—",
        sub: priceLabel[1], tone: "" },
      { label: "Change in window", value: chg !== null ? (chg >= 0 ? "+" : "") + "$" + chg.toFixed(3) : "—",
        sub: chg !== null ? WINDOWS.find((w) => w[1] === S.windowMs)[0] + " view" : "price unavailable",
        tone: chg === null ? "" : (chg >= 0 ? "ok" : "bad") },
      { label: "Best bid / ask",
        value: (numeric(b.best_bid) ? "$" + b.best_bid.toFixed(2) : "—") + " / " +
               (numeric(b.best_ask) ? "$" + b.best_ask.toFixed(2) : "—"),
        sub: numeric(b.spread) ? "spread $" + b.spread.toFixed(2) + " (derived)" : "spread unavailable" },
      { label: "Contracts at best ask",
        value: hasAskDepth ? String(b.best_ask_size) : "—",
        sub: hasAskDepth ? (b.best_ask_size === 0 ? "observed zero resting contracts" : "size you can lift") : "depth unavailable" },
      { label: "Book liquidity", value: liq !== null ? "$" + liq.toFixed(0) : "—",
        sub: liq !== null ? (liq === 0 ? "observed zero displayed notional" : "sum of displayed resting notional") : "incomplete depth; not totaled" },
      { label: "Jumps ≥ $0.10", value: String(jumpsInView), sub: "same-basis moves in the visible window", tone: jumpsInView ? "warn" : "" },
    ];
    const q = S.current && S.current.quote;
    if (S.mode === "REAL" && q) {
      if (typeof q.volume_24h === "number") {
        items.push({ label: "24h volume", value: Z.fmt.int(q.volume_24h), sub: "contracts" });
      }
      if (typeof q.open_interest === "number") {
        items.push({ label: "Open interest", value: Z.fmt.int(q.open_interest), sub: "contracts open" });
      }
    }
    Z.stats(host, items);
  }

  function renderBook() {
    const host = Z.q("ladder");
    if (!host) return;
    host.textContent = "";
    const meta = Z.q("ladder-meta");
    const bookLabel = S.mode === "REAL" ? "real demo book (capture)" :
      S.mode === "LIVE" ? "live demo book" : "simulated book";
    const unverified = S.current && Array.isArray(S.current.unverified_fields)
      ? S.current.unverified_fields : [];
    const qualityNote = (S.book && S.book.complete === false
      ? " · incomplete depth; price-only quotes retained, not totaled" : "") +
      (unverified.length ? " · unverified fields: " + unverified.join(", ") : "");
    if (!S.book || !Array.isArray(S.book.levels) || !S.book.levels.length) {
      const p = document.createElement("div");
      p.className = "muted small";
      p.textContent = "No complete price+size depth for this market; unavailable values are not replaced.";
      host.appendChild(p);
      if (meta) meta.textContent = bookLabel + qualityNote;
      return;
    }
    const askRows = [];
    const bidRows = [];
    S.book.levels.forEach((l) => {
      if (l.ask_price != null && l.ask_contracts > 0) {
        askRows.push({ side: "ask", price: l.ask_price, size: l.ask_contracts });
      }
      if (l.bid_price != null && l.bid_contracts > 0) {
        bidRows.push({ side: "bid", price: l.bid_price, size: l.bid_contracts });
      }
    });
    if (!askRows.length && !bidRows.length) {
      const p = document.createElement("div");
      p.className = "muted small";
      p.textContent = "No positive resting depth to display; observed zero and unavailable sizes are not replaced.";
      host.appendChild(p);
    } else {
      askRows.reverse().forEach((r) => host.appendChild(ladderRow(r, maxSize(S.book), true)));
      bidRows.forEach((r) => host.appendChild(ladderRow(r, maxSize(S.book), false)));
    }

    if (meta) {
      meta.textContent = "price in $ per contract · size = resting contracts · " + bookLabel +
        (S.mode === "REAL" && S.book.ask_derivation ? " · " + S.book.ask_derivation : "") + qualityNote;
    }
  }

  function maxSize(book) {
    const sizes = (book.levels || []).flatMap((l) =>
      [Number.isFinite(l.bid_contracts) ? l.bid_contracts : 0,
        Number.isFinite(l.ask_contracts) ? l.ask_contracts : 0]);
    return Math.max(1, ...sizes);
  }

  function ladderRow(r, sizeMax, isAsk) {
    const row = document.createElement("div");
    row.className = "ladder-row";
    const p = document.createElement("span");
    p.className = "ladder-price";
    p.textContent = "$" + r.price.toFixed(2);
    const bar = document.createElement("div");
    bar.className = "ladder-bar " + (isAsk ? "ask" : "bid");
    const fill = document.createElement("span");
    fill.style.width = Math.round((r.size / Math.max(1, sizeMax)) * 100) + "%";
    bar.appendChild(fill);
    const s = document.createElement("span");
    s.className = "ladder-size";
    s.textContent = String(r.size);
    row.appendChild(p); row.appendChild(bar); row.appendChild(s);
    return row;
  }

  function addFeed(item, prepend) {
    S.feed.unshift(item);
    if (S.feed.length > 40) S.feed.pop();
    renderFeed(prepend);
  }

  function renderFeed() {
    const host = Z.q("jump-feed");
    if (!host) return;
    host.textContent = "";
    if (!S.feed.length) {
      const p = document.createElement("div");
      p.className = "muted small";
      p.textContent = S.mode === "REAL"
        ? "No jump ≥ $0.10 recorded in this capture."
        : "No jump ≥ $0.10 yet in this session. Moves are detected on every tick.";
      host.appendChild(p);
      return;
    }
    S.feed.slice(0, 20).forEach((f) => {
      const d = document.createElement("div");
      d.className = "feed-item " + (f.delta < 0 ? "down" : "");
      const head = document.createElement("div");
      head.textContent = (f.ticker ? f.ticker + "  " : "") +
        (f.delta >= 0 ? "▲ +$" : "▼ −$") + Math.abs(f.delta).toFixed(3) +
        "  $" + f.from.toFixed(3) + " → $" + f.to.toFixed(3);
      const meta = document.createElement("div");
      meta.className = "meta";
      meta.textContent = new Date(f.t).toISOString().replace("T", " ").replace("Z", " UTC");
      const cause = document.createElement("div");
      cause.className = "cause";
      cause.textContent = "Cause: " + (f.cause || "unverified") + " · ";
      if (f.link) {
        const a0 = document.createElement("a");
        a0.href = f.link;
        a0.target = "_blank";
        a0.rel = "noopener noreferrer";
        a0.textContent = f.linkLabel || "market record";
        cause.appendChild(a0);
        cause.appendChild(document.createTextNode(" · "));
      }
      const a = document.createElement("a");
      a.href = "sources.html";
      a.textContent = "source registry";
      cause.appendChild(a);
      d.appendChild(head); d.appendChild(meta); d.appendChild(cause);
      host.appendChild(d);
    });
  }

  /* ---- polling ---------------------------------------------------------- */

  function pushFreshPoints(fresh) {
    fresh.forEach((pp) => {
      const prev = S.last;
      const prevBasis = S.lastBasis;
      const comparable = Number.isFinite(prev) && Number.isFinite(pp.v) &&
        pp.basis && prevBasis && pp.basis === prevBasis;
      S.history.push(pp);
      if (S.history.length > 5000) S.history.shift();
      S.last = pp.v;
      S.lastBasis = pp.basis || null;
      if (S.chart) {
        S.chart.push(pp);
        if (comparable && Math.abs(pp.v - prev) >= 0.1) {
          S.chart.setMarkers(S.chart.markers.concat([{ t: pp.t, delta: pp.v - prev }]));
          S.chart.draw();
          S.jumps += 1;
          addFeed({ t: pp.t, from: prev, to: pp.v, delta: pp.v - prev,
            cause: "cause unverified — no public source attached",
            ticker: S.current ? S.current.market_ticker : null }, true);
        }
      }
    });
  }

  async function pollReal() {
    if (!S.current) return;
    try {
      const r = await fetch(REAL_URL, { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const cap = await r.json();
      if (!cap || cap.data_class !== "LIVE" || !Array.isArray(cap.markets) || !cap.markets.length) {
        throw new Error("capture missing or not LIVE");
      }
      S.cap = cap;
      S.liveFailures = 0;
      const ticker = S.current.market_ticker;
      const src = cap.markets.find((x) => x.ticker === ticker);
      const view = S.markets.find((x) => x.market_ticker === ticker);
      if (src && view) {
        view.quote = {
          bid: src.yes_bid, ask: src.yes_ask, last: src.last_price, prev: src.previous_price,
          bid_size: src.yes_bid_size, ask_size: src.yes_ask_size,
          volume: src.volume, volume_24h: src.volume_24h, open_interest: src.open_interest,
        };
        view.result = src.result || view.result;
        view.settlement_ts = src.settlement_ts || view.settlement_ts;
        const pts = ((cap.history || {})[ticker] || [])
          .filter((p) => Number.isFinite(p.t) && Number.isFinite(p.px))
          .map((p) => ({ t: Math.round(p.t * 1000), v: p.px, basis: p.px_src || null }));
        if (pts.length) {
          const lastT = S.history.length ? S.history[S.history.length - 1].t : -Infinity;
          const fresh = pts.filter((p) => p.t > lastT);
          pushFreshPoints(fresh);
          S.lastLiveTs = pts[pts.length - 1].t;
        }
        const bk = bookFromLiquidity((cap.liquidity || {})[ticker] || null);
        S.book = bk;
        view.book = bk;
        renderBook();
        renderHeader(view);
        renderEventState(view);
      }
      renderViewStats();
      renderFeedAge();
    } catch (e) {
      S.liveFailures += 1;
      renderFeedAge();
    }
  }

  async function pollLive() {
    if (!S.current) return;
    try {
      const r = await fetch(LIVE_URL, { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const live = await r.json();
      if (!live || live.data_class !== "LIVE" || !Array.isArray(live.markets) || !live.markets.length) {
        throw new Error("workflow feed missing or not LIVE");
      }
      const m = live.markets.find(
        (x) => x.market_ticker === S.current.market_ticker);
      if (!m) return;
      S.liveFailures = 0;
      const pts = (m.prices || []).map((pp) => ({
        t: new Date(pp.ts).getTime(), v: pp.yes_price, basis: pp.price_basis || null,
      })).filter((pp) => Number.isFinite(pp.t) && Number.isFinite(pp.v));
      const lastT = S.history.length ? S.history[S.history.length - 1].t : -Infinity;
      const fresh = pts.filter((pp) => pp.t > lastT);
      if (fresh.length) pushFreshPoints(fresh);
      if (pts.length) S.lastLiveTs = pts[pts.length - 1].t;
      S.book = m.book || null;
      Object.assign(S.current, {
        last: m.last || null,
        price_basis: m.price_basis || (m.last && m.last.price_basis) || null,
        book: m.book || null,
        source: m.source || null,
        market_url: m.market_url || null,
        unverified_fields: Array.isArray(m.unverified_fields) ? m.unverified_fields : [],
        no_quote_fields: Array.isArray(m.no_quote_fields) ? m.no_quote_fields : [],
      });
      renderViewStats();
      renderBook();
      renderEventState(S.current);
      renderFeedAge();
    } catch (e) {
      S.liveFailures += 1;
      renderFeedAge();
    }
  }

  function renderFeedAge() {
    const host = Z.q("session-note");
    if (!host) return;
    if (S.mode === "REAL") {
      const cap = S.cap || {};
      host.textContent = "REAL capture " + Z.fmt.ts(cap.generated_at) +
        " · re-read " + (S.pollUrl || REAL_URL) + " every 60s" +
        (S.liveFailures ? " · " + S.liveFailures + " failed poll(s) — holding last data" : "");
    } else if (S.mode === "LIVE") {
      const age = S.lastLiveTs
        ? Math.max(0, Math.round((Date.now() - S.lastLiveTs) / 1000)) + "s ago"
        : "no live points yet";
      host.textContent = "Live demo feed connected · last point " + age +
        (S.liveFailures ? " · " + S.liveFailures + " failed poll(s) — holding last data" : "") +
        " · polls " + LIVE_URL + " every 30s";
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    load().then(() => setInterval(tick, 1000)).catch((e) => {
      const host = Z.q("chart-stats");
      if (host) Z.fail(host, e);
    });
  });
})();
