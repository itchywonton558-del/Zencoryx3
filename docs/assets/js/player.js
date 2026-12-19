/* Player receipts (suggestion S14) — renders data/players.json exactly as published.
 *
 * This page never computes a number the document does not carry: a missing cell renders
 * as "—" with its flag. Every game-log row links the official box score it came from,
 * every injury-timeline entry links the official NBA injury-report PDF revision, and
 * every prop market links the Kalshi demo exchange record. No DraftKings price exists in
 * this document (F-02 stays open) and no pick or bet is published here.
 */
(function () {
  "use strict";

  const state = { doc: null, selected: null, league: "all", slateOnly: false, query: "", marketIdx: 0, windowMs: 6 * 60 * 60 * 1000 };

  const LEAGUE_NAME = {
    nba: "NBA", nfl: "NFL", ncaaf: "NCAAF", ncaab_m: "NCAAB-M", ncaab_w: "NCAAB-W",
  };

  const WINDOWS = [
    ["15m", 15 * 60 * 1000],
    ["1h", 60 * 60 * 1000],
    ["6h", 6 * 60 * 60 * 1000],
    ["24h", 24 * 60 * 60 * 1000],
    ["all", Infinity],
  ];

  const q = (id) => document.getElementById(id);

  const num = (v, d) => (v === null || v === undefined || Number.isNaN(Number(v))
    ? "—" : Number(v).toFixed(d === undefined ? 1 : d));
  const int = (v) => (v === null || v === undefined ? "—" : String(Math.round(Number(v))));
  const cents = (v) => (v === null || v === undefined ? "—" : "$" + Number(v).toFixed(2));
  const when = (tSec) => {
    if (tSec === null || tSec === undefined) return "—";
    const d = new Date(Number(tSec) * 1000);
    return Number.isNaN(d.getTime()) ? "—" : d.toISOString().replace("T", " ").replace(/\\.\\d+Z$/, "Z").replace("Z", " UTC");
  };

  function badge(status, label) {
    return Z.badge(status, label);
  }

  function ext(url, label) {
    return Z.link(url, label || Z.fmt.short(url, 48));
  }

  /* ---- player list ------------------------------------------------------- */

  function visiblePlayers() {
    const all = (state.doc && state.doc.players) || [];
    const ql = state.query.trim().toLowerCase();
    return all.filter((p) => {
      if (state.league !== "all" && p.league !== state.league) return false;
      if (state.slateOnly && !p.on_slate) return false;
      if (ql && !(p.name || "").toLowerCase().includes(ql) && !(p.team || "").toLowerCase().includes(ql)) return false;
      return true;
    });
  }

  function renderChips(doc) {
    const host = q("league-chips");
    if (!host) return;
    host.textContent = "";
    const leagues = ["all"];
    ((doc.players || []).forEach((p) => { if (!leagues.includes(p.league)) leagues.push(p.league); }));
    leagues.forEach((lg) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "badge " + (state.league === lg ? "verified" : "neutral");
      b.style.cursor = "pointer";
      b.textContent = lg === "all" ? "All leagues" : (LEAGUE_NAME[lg] || lg);
      b.setAttribute("aria-pressed", state.league === lg ? "true" : "false");
      b.addEventListener("click", () => {
        state.league = lg;
        renderChips(doc);
        renderDirectory();
      });
      host.appendChild(b);
    });
    const slate = document.createElement("button");
    slate.type = "button";
    slate.className = "badge " + (state.slateOnly ? "verified" : "neutral");
    slate.style.cursor = "pointer";
    slate.textContent = "On the prop slate only";
    slate.setAttribute("aria-pressed", state.slateOnly ? "true" : "false");
    slate.addEventListener("click", () => {
      state.slateOnly = !state.slateOnly;
      renderChips(doc);
      renderDirectory();
    });
    host.appendChild(slate);
  }

  function renderDirectory() {
    const host = q("player-list");
    if (!host) return;
    host.textContent = "";
    const rows = visiblePlayers();
    if (!rows.length) {
      host.appendChild(Z.el("p", { class: "small muted", text: "No player matches this filter." }));
      return;
    }
    const wrap = Z.el("div", { class: "pill-row" });
    rows.slice(0, 300).forEach((p) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "badge " + (state.selected === p.id ? "verified" : "neutral");
      b.style.cursor = "pointer";
      b.textContent = p.name + " · " + (LEAGUE_NAME[p.league] || p.league) +
        (p.on_slate ? " · slate" : "") + (p.prop_markets ? " · " + p.prop_markets : "");
      b.addEventListener("click", () => select(p.id, true));
      wrap.appendChild(b);
    });
    host.appendChild(wrap);
    if (rows.length > 300) {
      host.appendChild(Z.el("p", { class: "small muted", text: "Showing the first 300 of " + rows.length + " players — narrow the search to see the rest." }));
    }
  }

  /* ---- selected player --------------------------------------------------- */

  function select(id, fromClick) {
    state.selected = id;
    state.marketIdx = 0;
    renderDirectory();
    renderPlayer();
  }

  function renderHeader(p) {
    const host = q("player-head");
    if (!host) return;
    host.textContent = "";
    const title = Z.el("h2", { text: p.name });
    host.appendChild(title);
    const sub = Z.el("p", { class: "small muted" });
    sub.appendChild(document.createTextNode(
      (LEAGUE_NAME[p.league] || p.league) + (p.team ? " · " + p.team : "") +
      " · IDs: " + p.id + " · "));
    sub.appendChild(badge(p.on_slate ? "LIVE" : "NEUTRAL", p.on_slate ? "on today's prop slate" : "no live prop market"));
    sub.appendChild(document.createTextNode(" "));
    sub.appendChild(badge(p.on_injury_report ? "FLAGGED" : "NEUTRAL",
      p.on_injury_report ? "on the latest NBA injury report" : "not on the latest NBA injury report"));
    host.appendChild(sub);
    if (!p.resolved) {
      const b = Z.el("div", { class: "banner blocked" });
      b.appendChild(Z.el("p", { text: "Game log withheld: " + (p.unresolved_reason || "identity is ambiguous") }));
      host.appendChild(b);
    }
  }

  function renderMinutes(p) {
    const host = q("minutes-card");
    if (!host) return;
    host.textContent = "";
    const m = p.minutes || {};
    if (!m.supported) {
      host.appendChild(Z.el("p", { class: "small muted", text: m.reason || "minutes are not recorded for this league" }));
      return;
    }
    Z.stats(host, [
      { label: "Last 5 mean min", value: num(m.last5), sub: m.last5 === null ? "needs 5 played games" : "played games only" },
      { label: "Previous 5 mean min", value: num(m.prev5), sub: m.prev5 === null ? "needs 6 played games" : "played games only" },
      { label: "Change", value: m.delta === null ? "—" : (m.delta >= 0 ? "+" : "") + num(m.delta),
        tone: m.delta === null ? "" : (m.delta >= 0 ? "ok" : "warn") },
      { label: "Recent 10 mean min", value: num(m.recent10), sub: "n = " + int(m.n) },
      { label: "Games logged", value: int(p.games_logged), sub: p.games_played + " played · " + p.dnp_rows + " DNP" },
    ]);
    host.appendChild(Z.el("p", { class: "small muted", text: m.definition || "" }));
    const canvas = q("minutes-chart");
    if (canvas) drawMinutes(canvas, p);
  }

  /* Draw observed minutes game by game (played games only; DNP has no minutes). */
  function drawMinutes(canvas, p) {
    try {
      const played = (p.game_log || []).filter((g) => g.played && g.minutes !== null && g.minutes !== undefined);
      const ctx = canvas.getContext("2d");
      if (!ctx || played.length === 0) return;
      const dpr = window.devicePixelRatio || 1;
      const w = canvas.clientWidth || 600;
      const h = Number(canvas.dataset.height || 200);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.height = h + "px";
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const padL = 40, padR = 12, padT = 10, padB = 22;
      const plotW = Math.max(10, w - padL - padR);
      const plotH = Math.max(10, h - padT - padB);
      const maxMin = Math.max(36, ...played.map((g) => Number(g.minutes)));
      const xOf = (i) => padL + (played.length === 1 ? plotW / 2 : (i / (played.length - 1)) * plotW);
      const yOf = (v) => padT + (1 - v / maxMin) * plotH;
      ctx.clearRect(0, 0, w, h);
      ctx.font = "11px ui-monospace, monospace";
      ctx.fillStyle = "#6b7f92";
      ctx.textAlign = "right";
      ctx.textBaseline = "middle";
      [0, maxMin / 2, maxMin].forEach((v) => {
        ctx.fillText(v.toFixed(0) + "m", padL - 6, yOf(v));
        ctx.strokeStyle = "rgba(36,49,63,0.9)";
        ctx.beginPath(); ctx.moveTo(padL, yOf(v)); ctx.lineTo(padL + plotW, yOf(v)); ctx.stroke();
      });
      ctx.beginPath();
      played.forEach((g, i) => {
        const x = xOf(i), y = yOf(Number(g.minutes));
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.6;
      ctx.stroke();
      played.forEach((g, i) => {
        ctx.beginPath();
        ctx.arc(xOf(i), yOf(Number(g.minutes)), 2.6, 0, Math.PI * 2);
        ctx.fillStyle = "#38bdf8";
        ctx.fill();
      });
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      ctx.fillStyle = "#6b7f92";
      if (played[0]) ctx.fillText(played[0].date || "", padL, padT + plotH + 6);
      if (played.length > 1) {
        ctx.textAlign = "right";
        ctx.fillText(played[played.length - 1].date || "", padL + plotW, padT + plotH + 6);
      }
    } catch (e) {
      /* the table below still carries every observed minutes value */
    }
  }

  function renderTimeline(p) {
    const host = q("injury-timeline");
    if (!host) return;
    host.textContent = "";
    const entries = p.injury_timeline || [];
    if (!entries.length) {
      host.appendChild(Z.el("p", { class: "small muted",
        text: p.league === "nba"
          ? "No entry for this player on any stored official NBA injury-report revision."
          : "Only the NBA has a parsed official injury report in this repository — no status is recorded or borrowed for " + (LEAGUE_NAME[p.league] || p.league) + "." }));
      return;
    }
    Z.table(host, {
      columns: [
        { label: "Status", render: (r) => badge(
          /out/i.test(r.status || "") ? "FLAGGED" : (r.status || "").toLowerCase() === "available" ? "VERIFIED" : "NEUTRAL",
          r.status || "—") },
        { label: "Team", key: "team" },
        { label: "Matchup", key: "matchup" },
        { label: "Reason", key: "reason" },
        { label: "First revision", key: "first_revision" },
        { label: "Last revision", key: "last_revision" },
        { label: "Revisions", num: true, key: "revisions" },
        { label: "Source (first → last)", render: (r) => {
          const wrap = Z.el("span");
          wrap.appendChild(ext(r.first_source_url, "first PDF"));
          wrap.appendChild(document.createTextNode(" · "));
          wrap.appendChild(ext(r.last_source_url, "last PDF"));
          return wrap;
        } },
      ],
      rows: entries,
      empty: "no injury-report entries",
    });
  }

  function renderGameLog(p) {
    const host = q("game-log");
    if (!host) return;
    host.textContent = "";
    const rows = (p.game_log || []).slice().reverse();
    if (!rows.length) {
      host.appendChild(Z.el("p", { class: "small muted", text: p.unresolved_reason || "no verified game-log rows for this player" }));
      return;
    }
    const isBasketball = ["nba", "ncaab_m", "ncaab_w"].includes(p.league);
    const cols = [
      { label: "Date", key: "date" },
      { label: "Opponent", key: "opponent" },
      { label: "Team", key: "team" },
    ];
    if (isBasketball) {
      cols.push(
        { label: "Min", num: true, render: (r) => (r.played ? num(r.minutes, 1) : "DNP") },
        { label: "Pts", num: true, key: "points" },
        { label: "Reb", num: true, key: "rebounds" },
        { label: "Ast", num: true, key: "assists" },
        { label: "Stl", num: true, key: "steals" },
        { label: "Blk", num: true, key: "blocks" },
        { label: "3PM", num: true, key: "fg3_made" },
      );
    } else {
      cols.push(
        { label: "Category", render: (r) => r.stat_category || "—" },
        { label: "Rec", num: true, render: (r) => r.rec !== undefined ? r.rec : r.receptions },
        { label: "Rec yds", num: true, render: (r) => r.rec_yds !== undefined ? r.rec_yds : r.receiving_yards },
        { label: "Rush yds", num: true, render: (r) => r.rush_yds !== undefined ? r.rush_yds : r.rushing_yards },
        { label: "Pass yds", num: true, render: (r) => r.pass_yds !== undefined ? r.pass_yds : r.passing_yards },
      );
    }
    cols.push({ label: "Source", render: (r) => {
      const g = (state.doc.games || {})[r.game_id];
      return g && g.source_url ? ext(g.source_url, "box score") : "—";
    } });
    Z.table(host, { columns: cols, rows, empty: "no game-log rows" });
  }

  function renderMarketTable(p) {
    const host = q("market-table");
    if (!host) return;
    host.textContent = "";
    const markets = p.prop_markets || [];
    if (!markets.length) {
      host.appendChild(Z.el("p", { class: "small muted",
        text: "No live player-prop market for this player on the current capture — the projection surface covers only players with a market on the slate." }));
      return;
    }
    Z.table(host, {
      columns: [
        { label: "Market", render: (m) => ext(m.source_url || m.strike_source_url, m.title || m.ticker) },
        { label: "Line", render: (m) => (m.threshold === null || m.threshold === undefined ? "—" : m.threshold + "+ " + (m.stat_phrase || m.stat)) },
        { label: "YES bid", num: true, render: (m) => cents(m.yes_bid) },
        { label: "YES ask", num: true, render: (m) => cents(m.yes_ask) },
        { label: "Ask size", num: true, render: (m) => int(m.yes_ask_size) },
        { label: "Volume", num: true, render: (m) => int(m.volume) },
        { label: "OI", num: true, render: (m) => int(m.open_interest) },
        { label: "Clear rate (last 10)", num: true, render: (m) => (m.clear_rate_last10 === null || m.clear_rate_last10 === undefined ? "—" : (m.clear_rate_last10 * 100).toFixed(0) + "%") },
        { label: "Verdict", render: (m) => badge("PROJECTION", m.verdict === "projection-publishable" ? "projection-publishable" : "blank") },
        { label: "Price history", render: (m) => {
          const h = m.history;
          if (!h) return Z.el("span", { class: "small muted", text: "no LIVE capture" });
          return Z.el("span", { class: "small", text: (h.points || []).length + " points · " + (h.jumps || []).length + " jumps" });
        } },
      ],
      rows: markets,
      empty: "no prop markets",
    });
    markets.forEach((m, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "badge " + (state.marketIdx === i ? "verified" : "neutral");
      b.style.cursor = "pointer";
      b.textContent = m.title || m.ticker;
      b.addEventListener("click", () => { state.marketIdx = i; renderMarketTable(p); renderMarketChart(p); });
      host.appendChild(b);
    });
  }

  function renderMarketChart(p) {
    const markets = p.prop_markets || [];
    const m = markets[state.marketIdx];
    const info = q("market-chart-info");
    const canvas = q("price-chart");
    const jumpsHost = q("jump-list");
    if (jumpsHost) jumpsHost.textContent = "";
    if (!m || !m.history) {
      if (info) info.textContent = "No recorded price history for this player yet.";
      return;
    }
    const h = m.history;
    const pts = h.points || [];
    if (info) {
      const srcs = {};
      pts.forEach((pt) => { const s = pt[2] || "unknown"; srcs[s] = (srcs[s] || 0) + 1; });
      info.textContent = (m.title || m.ticker) + " · " + pts.length + " recorded points (" +
        Object.keys(srcs).map((k) => k + ": " + srcs[k]).join(", ") + ") · capture " + (h.capture_generated_at || "—") +
        " · px_src is the recorded basis of each point (trade close, derived mid, or snapshot ask)";
    }
    if (canvas && window.PriceChart) {
      try {
        const data = pts.map((pt) => ({ t: Number(pt[0]) * 1000, v: Number(pt[1]) }))
          .filter((pt) => Number.isFinite(pt.t) && Number.isFinite(pt.v));
        const markers = (h.jumps || []).map((j) => ({ t: Number(j.t) * 1000, delta: Number(j.delta) }));
        if (!state.chart) {
          state.chart = new window.PriceChart(canvas, { windowMs: state.windowMs, yMin: 0, yMax: 1 });
        }
        state.chart.setWindow(state.windowMs);
        state.chart.setMarkers(markers);
        state.chart.setData(data);
      } catch (e) { /* the table and jump list still carry every recorded value */ }
    }
    const tf = q("tf-buttons");
    if (tf) {
      tf.textContent = "";
      WINDOWS.forEach(([label, ms]) => {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = label;
        b.setAttribute("aria-pressed", ms === state.windowMs ? "true" : "false");
        b.addEventListener("click", () => {
          state.windowMs = ms;
          if (state.chart) state.chart.setWindow(ms);
          tf.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", "false"));
          b.setAttribute("aria-pressed", "true");
        });
        tf.appendChild(b);
      });
    }
    if (jumpsHost) {
      const rows = (h.jumps || []).slice().sort((a, b) => Number(b.t) - Number(a.t));
      if (!rows.length) {
        jumpsHost.appendChild(Z.el("p", { class: "small muted", text: "No recorded move of >= $0.10 on this market." }));
      } else {
        Z.table(jumpsHost, {
          columns: [
            { label: "Recorded (UTC)", render: (j) => when(j.t) },
            { label: "From", num: true, render: (j) => cents(j.from) },
            { label: "To", num: true, render: (j) => cents(j.to) },
            { label: "Move", num: true, render: (j) => (j.delta >= 0 ? "+" : "") + Number(j.delta).toFixed(3) },
            { label: "Basis", key: "px_src" },
            { label: "Cause", render: (j) => badge("UNVERIFIED", "cause unverified") },
            { label: "Exchange record", render: (j) => ext(j.api_market_url, "market") },
          ],
          rows,
          empty: "no jumps",
        });
      }
    }
  }

  function renderProvenanceFields(p) {
    const host = q("market-fields");
    if (!host) return;
    host.textContent = "";
    const m = (p.prop_markets || [])[state.marketIdx];
    if (!m) return;
    const fields = [
      ["ticker", m.ticker], ["close_time", m.close_time],
      ["games_logged (last 10)", m.games_logged], ["games_season", m.games_season],
      ["clears_last_n", m.clears_last_n],
      ["model_e1", m.model_e1 === null || m.model_e1 === undefined ? null : m.model_e1],
      ["model_e1_wilson_low", m.model_e1_wilson_low],
      ["model_e2", m.model_e2], ["conservative_p", m.conservative_p],
      ["edge_vs_ask", m.edge_vs_ask], ["breakeven_p_with_fee", m.breakeven_p_with_fee],
      ["price_context", m.price_context],
    ];
    Z.table(host, {
      columns: [
        { label: "Published column", key: "field", mono: true },
        { label: "Value", render: (r) => (r.value === null || r.value === undefined ? "— (blank, unverified)" : String(r.value)) },
      ],
      rows: fields.map(([field, value]) => ({ field, value })),
      empty: "no market selected",
    });
    const reasonsHost = q("market-reasons");
    if (reasonsHost) {
      reasonsHost.textContent = "";
      (m.reasons || []).forEach((r) => reasonsHost.appendChild(Z.el("li", { text: r })));
      if (!reasonsHost.children.length) {
        reasonsHost.appendChild(Z.el("li", { text: "no gate refused this row" }));
      }
    }
  }

  function renderPlayer() {
    const p = (state.doc.players || []).find((x) => x.id === state.selected);
    if (!p) return;
    renderHeader(p);
    renderMinutes(p);
    renderTimeline(p);
    renderGameLog(p);
    renderMarketTable(p);
    renderMarketChart(p);
    renderProvenanceFields(p);
  }

  /* ---- boot -------------------------------------------------------------- */

  async function start() {
    try {
      const doc = await Z.data("players.json");
      state.doc = doc;
      const c = doc.counts || {};
      Z.stats(q("player-stats"), [
        { label: "Players", value: int(c.players) },
        { label: "On the prop slate", value: int(c.players_on_slate), tone: "ok" },
        { label: "On the latest injury report", value: int(c.players_on_injury_report) },
        { label: "Game-log rows", value: int(c.game_rows), sub: int(c.game_rows_played) + " played · " + int(c.dnp_rows) + " DNP" },
        { label: "Prop markets", value: int(c.prop_markets), sub: int(c.prop_price_points) + " price points · " + int(c.prop_jumps) + " jumps" },
        { label: "Injury revisions read", value: int(c.nba_injury_report_revisions), small: true },
      ]);
      const banner = q("player-banner");
      if (banner) {
        Z.banner(banner, {
          tone: "sim",
          title: "Reference receipts · mixed data classes · no pick, no bet",
          items: [
            "Game log: " + ((doc.block_data_classes || {}).game_log || "OBSERVED"),
            "Injury timeline: " + ((doc.block_data_classes || {}).injury_timeline || "OBSERVED"),
            "Prop markets: " + ((doc.block_data_classes || {}).prop_markets || "LIVE + PROJECTION"),
            "Price history: " + ((doc.block_data_classes || {}).price_history || "LIVE"),
            "Built " + Z.fmt.ts(doc.generated_at) + " · capture " + Z.fmt.ts((doc.capture || {}).generated_at),
          ],
        });
      }
      const notes = q("player-notes");
      if (notes) {
        notes.textContent = "";
        (doc.notes || []).forEach((n) => notes.appendChild(Z.el("li", { text: n })));
      }
      const rule = q("universe-rule");
      if (rule) rule.textContent = doc.universe_rule || "";
      renderChips(doc);
      renderDirectory();
      const params = new URLSearchParams(window.location.search || "");
      const wanted = params.get("player");
      const first = (wanted && (doc.players || []).find((x) => x.id === wanted)) ||
        (doc.players || [])[0];
      if (first) select(first.id, false);
    } catch (e) {
      Z.fail(q("player-banner"), e);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const search = q("player-search");
    if (search) {
      search.addEventListener("input", () => {
        state.query = search.value || "";
        renderDirectory();
      });
    }
    start();
  });
})();
