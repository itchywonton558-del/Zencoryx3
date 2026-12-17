/* Session arena-83f3916d — live market dashboard.
 *
 * Reads the current site captures at runtime (never caches them):
 *   data/kalshi_sports.json  — LIVE demo-exchange capture (history, books, jumps, resolutions)
 *   data/events.json         — SIMULATED event tracker (resolution states, jumps, books)
 *   data/markets.json        — SIMULATED market feed (tick series, jumps, books)
 * All labels carry the capture's own data_class. Links are shown exactly as captured;
 * no URL is ever constructed or inferred.
 */
(function () {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const fmtP = (p) => (p == null ? "—" : "$" + Number(p).toFixed(3));
  const fmtT = (t) => {
    if (t == null) return "—";
    const d = typeof t === "number" ? new Date(t * 1000) : new Date(t);
    return isNaN(d) ? String(t) : d.toISOString().replace("T", " ").slice(0, 19) + "Z";
  };
  const badge = (kind, text) => `<span class="badge ${kind}">${text}</span>`;

  // ---- tab switching -------------------------------------------------------
  document.querySelectorAll(".sess-tabs button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".sess-tabs button").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".sess-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      const panel = document.getElementById("tab-" + btn.dataset.tab);
      if (panel) panel.classList.add("active");
    });
  });

  // ---- state ---------------------------------------------------------------
  const state = {
    live: null,      // kalshi_sports.json
    events: null,    // events.json
    sim: null,       // markets.json
    series: [],      // merged chartable series: {id,label,cls,points:[{t,px}],jumps:[]}
    ladder: [],      // merged ladderable books
  };

  function jget(url) {
    return fetch(url, { cache: "no-store" }).then((r) => {
      if (!r.ok) throw new Error(url + " -> HTTP " + r.status);
      return r.json();
    });
  }

  // ---- series + book merging ----------------------------------------------
  function buildSeries() {
    const out = [];
    const ladders = [];
    const live = state.live;
    if (live && live.history) {
      Object.keys(live.history).forEach((ticker) => {
        const pts = (live.history[ticker] || []).map((h) => ({ t: h.t, px: h.px }));
        const m = (live.markets || []).find((x) => x.ticker === ticker) || {};
        out.push({
          id: ticker,
          label: (m.title || ticker) + " (" + ticker + ")",
          cls: "LIVE",
          league: m.league || "",
          points: pts,
          jumps: (live.jumps || []).filter((j) => j.ticker === ticker),
        });
        const liq = (live.liquidity || {})[ticker];
        if (liq) {
          ladders.push({
            id: ticker,
            label: (m.title || ticker) + " (" + ticker + ")",
            cls: "LIVE",
            kind: "dollars",
            summary: { best_bid: liq.best_bid, best_ask: liq.best_ask, spread: liq.spread,
                       depth_yes: liq.depth_yes, depth_no: liq.depth_no, source: liq.source },
            yes: liq.yes || [],
            no: liq.no || [],
          });
        }
      });
    }
    const ev = state.events;
    if (ev && ev.events) {
      ev.events.forEach((e) => {
        const pts = (e.prices || []).map((p) => ({ t: Date.parse(p.ts) / 1000, px: p.yes_price }));
        const feed = ((ev.market_feed || {}).markets || []).find((x) => x.market_ticker === e.market_ticker) || {};
        out.push({
          id: e.market_ticker,
          label: e.title + " (" + e.market_ticker + ")",
          cls: "SIMULATED",
          league: e.category || "",
          points: pts,
          jumps: (feed.jumps || []).map((j) => ({
            t: Date.parse(j.to_ts) / 1000, from: j.from_price, to: j.to_price,
            delta: j.delta, direction: j.direction,
            cause: j.cause, cause_status: j.cause_status, cause_note: j.cause_note,
          })),
        });
        if (feed.book && feed.book.levels) {
          ladders.push({
            id: e.market_ticker,
            label: e.title + " (" + e.market_ticker + ")",
            cls: "SIMULATED",
            kind: "contracts",
            summary: { state: e.state, resolution: e.resolution },
            levels: feed.book.levels,
          });
        }
      });
    }
    const sim = state.sim;
    if (sim && sim.markets) {
      sim.markets.forEach((m) => {
        const pts = (m.prices || []).map((p) => ({ t: Date.parse(p.ts) / 1000, px: p.yes_price }));
        out.push({
          id: m.market_ticker,
          label: m.title + " (" + m.market_ticker + ")",
          cls: "SIMULATED",
          league: m.category || "",
          points: pts,
          jumps: (m.jumps || []).map((j) => ({
            t: Date.parse(j.to_ts) / 1000, from: j.from_price, to: j.to_price,
            delta: j.delta, direction: j.direction,
            cause: j.cause, cause_status: j.cause_status, cause_note: j.cause_note,
          })),
        });
        if (m.book && m.book.levels) {
          ladders.push({
            id: m.market_ticker,
            label: m.title + " (" + m.market_ticker + ")",
            cls: "SIMULATED",
            kind: "contracts",
            summary: {},
            levels: m.book.levels,
          });
        }
      });
    }
    state.series = out.filter((s) => s.points.length > 0);
    state.ladder = ladders;
  }

  // ---- LIVE events panel (grouped by topic) --------------------------------
  function renderLive() {
    const root = $("#live-root");
    if (!root) return;
    const sections = [];
    const live = state.live;
    if (live) {
      const resByEvent = {};
      (live.resolutions || []).forEach((r) => {
        (resByEvent[r.event_ticker] = resByEvent[r.event_ticker] || []).push(r);
      });
      const leagues = live.leagues || [];
      const leagueLinks = {};
      leagues.forEach((l) => {
        const links = [];
        (l.series || []).forEach((s) => (s.settlement_sources || []).forEach((src) => {
          if (src.url) links.push({ name: src.name, url: src.url });
        }));
        leagueLinks[l.key] = { label: l.label || l.key, links };
      });
      const byLeague = {};
      (live.markets || []).forEach((m) => {
        (byLeague[m.league || "other"] = byLeague[m.league || "other"] || []).push(m);
      });
      Object.keys(byLeague).forEach((league) => {
        const meta = leagueLinks[league] || { label: league, links: [] };
        const byEvent = {};
        byLeague[league].forEach((m) => {
          (byEvent[m.event_ticker] = byEvent[m.event_ticker] || []).push(m);
        });
        let html = `<div class="topic-group"><h3>${meta.label} ${badge("live", "LIVE demo capture")} ` +
          `<span class="sess-note">generated ${fmtT(live.generated_at)}</span></h3>`;
        html += `<p class="sess-note">Official settlement sources (as captured): ` +
          (meta.links.length
            ? meta.links.map((x) => `<a href="${x.url}" target="_blank" rel="noopener">${x.name}</a>`).join(" · ")
            : "none recorded") + `</p>`;
        Object.keys(byEvent).forEach((evT) => {
          const ms = byEvent[evT];
          const first = ms[0];
          const res = (resByEvent[evT] || []).map((r) =>
            `<li>${r.ticker}: resolved <strong>${String(r.result || "?").toUpperCase()}</strong> ` +
            `(${r.status}) at ${fmtT(r.settlement_ts)}</li>`).join("");
          html += `<h4>${evT} — ${first.title || ""} ` +
            `<a href="${first.api_event_url || first.api_market_url || ""}" target="_blank" rel="noopener">event link</a></h4>`;
          html += `<table class="sess"><tr><th>Market</th><th>Side</th><th>Last</th><th>Bid/Ask</th>` +
            `<th>Status</th><th>Result</th><th>Closes</th><th>Links</th></tr>`;
          ms.forEach((m) => {
            const statusKind = m.status === "active" ? "res-open" : (m.result === "yes" ? "res-y" : m.result === "no" ? "res-n" : "res-open");
            html += `<tr><td>${m.ticker}</td><td>${m.yes_sub_title || "—"}</td>` +
              `<td>${fmtP(m.last_price)}</td>` +
              `<td>${fmtP(m.yes_bid)} / ${fmtP(m.yes_ask)}</td>` +
              `<td>${badge(statusKind, String(m.status || "?").toUpperCase())}</td>` +
              `<td>${m.result ? badge(m.result === "yes" ? "res-y" : "res-n", String(m.result).toUpperCase()) : badge("res-open", "OPEN")}</td>` +
              `<td>${fmtT(m.close_time)}</td>` +
              `<td><a href="${m.api_market_url}" target="_blank" rel="noopener">API</a></td></tr>`;
          });
          html += `</table>`;
          if (res) html += `<ul class="sess-note">Resolution log:<br>${res}</ul>`;
        });
        html += `</div>`;
        sections.push(html);
      });
    }
    const ev = state.events;
    if (ev && ev.events && ev.events.length) {
      const byCat = {};
      ev.events.forEach((e) => (byCat[e.category || "other"] = byCat[e.category || "other"] || []).push(e));
      Object.keys(byCat).forEach((cat) => {
        let html = `<div class="topic-group"><h3>${cat.toUpperCase()} ${badge("sim", "SIMULATED tracker")}</h3>`;
        html += `<table class="sess"><tr><th>Event</th><th>Market</th><th>State</th><th>Resolution</th>` +
          `<th>Resolved at</th><th>Last price</th></tr>`;
        byCat[cat].forEach((e) => {
          const last = (e.prices || []).length ? e.prices[e.prices.length - 1].yes_price : null;
          const rk = e.resolution === "YES" ? "res-y" : e.resolution === "NO" ? "res-n" : "res-open";
          html += `<tr><td>${e.event_ticker} — ${e.title}</td><td>${e.market_ticker}</td>` +
            `<td>${badge(e.state === "resolved" ? "res-open" : "res-open", String(e.state || "?").toUpperCase())}</td>` +
            `<td>${e.resolution ? badge(rk, e.resolution) : badge("res-open", "OPEN")}</td>` +
            `<td>${fmtT(e.resolved_at)}</td><td>${fmtP(last)}</td></tr>`;
        });
        html += `</table></div>`;
        sections.push(html);
      });
    }
    root.innerHTML = sections.length
      ? sections.join("")
      : `<p class="sess-bad">No capture loaded — the data files could not be read. ` +
        `Run <code>python -m pipeline.cli collect-kalshi</code> / the refresh workflow to produce them.</p>`;
  }

  // ---- price chart ---------------------------------------------------------
  const chart = { sel: null, window: "minutes", canvas: null };

  function bucketize(points, bucketSec) {
    const out = [];
    let cur = null;
    points.forEach((p) => {
      const b = Math.floor(p.t / bucketSec) * bucketSec;
      if (!cur || cur.t !== b) { cur = { t: b, px: p.px, n: 1 }; out.push(cur); }
      else { cur.px = (cur.px * cur.n + p.px) / (cur.n + 1); cur.n += 1; }
    });
    return out;
  }

  function drawChart() {
    const cv = $("#price-chart");
    if (!cv) return;
    const sel = $("#chart-market");
    const s = state.series.find((x) => x.id === (sel && sel.value)) || state.series[0];
    const status = $("#chart-status");
    const ctx = cv.getContext("2d");
    const W = cv.width, H = cv.height;
    ctx.clearRect(0, 0, W, H);
    if (!s) { if (status) status.textContent = "no series available"; return; }
    const winSec = { seconds: 1, minutes: 60, hours: 3600 }[chart.window] || 60;
    // native step of the capture, so "seconds" never coarsens finer data
    let minStep = Infinity;
    for (let i = 1; i < s.points.length; i++) {
      minStep = Math.min(minStep, s.points[i].t - s.points[i - 1].t);
    }
    const bucket = Math.max(1, Math.min(winSec, isFinite(minStep) ? minStep : winSec));
    const pts = bucketize(s.points, bucket);
    if (status) {
      status.textContent = s.label + " · " + pts.length + " points @ " + bucket +
        "s buckets · " + s.cls + " · x = time (" + chart.window + "), y = contract price";
    }
    const padL = 56, padR = 12, padT = 14, padB = 30;
    const xs = pts.map((p) => p.t), ys = pts.map((p) => p.px);
    const x0 = Math.min(...xs), x1 = Math.max(...xs);
    const y0 = Math.max(0, Math.min(...ys) - 0.03), y1 = Math.min(1, Math.max(...ys) + 0.03);
    const X = (t) => padL + ((t - x0) / Math.max(1, x1 - x0)) * (W - padL - padR);
    const Y = (p) => padT + (1 - (p - y0) / Math.max(1e-9, y1 - y0)) * (H - padT - padB);
    // grid + axes
    ctx.strokeStyle = "#d8d8d8"; ctx.fillStyle = "#666"; ctx.font = "11px system-ui,sans-serif";
    for (let g = 0; g <= 4; g++) {
      const p = y0 + ((y1 - y0) * g) / 4;
      const y = Y(p);
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
      ctx.fillText("$" + p.toFixed(2), 8, y + 4);
    }
    for (let g = 0; g <= 5; g++) {
      const t = x0 + ((x1 - x0) * g) / 5;
      const x = X(t);
      ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, H - padB); ctx.stroke();
      const d = new Date(t * 1000);
      const lbl = chart.window === "hours"
        ? d.toISOString().slice(5, 16).replace("T", " ")
        : d.toISOString().slice(11, 19);
      ctx.fillText(lbl, x - 22, H - padB + 16);
    }
    // line
    ctx.strokeStyle = "#2563eb"; ctx.lineWidth = 1.8;
    ctx.beginPath();
    pts.forEach((p, i) => { const x = X(p.t), y = Y(p.px); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
    ctx.stroke(); ctx.lineWidth = 1;
    // jump markers (>= $0.10)
    (s.jumps || []).forEach((j) => {
      const x = X(j.t), y = Y(j.to);
      ctx.fillStyle = j.direction === "up" ? "#15803d" : "#b91c1c";
      ctx.beginPath(); ctx.arc(x, y, 4.5, 0, Math.PI * 2); ctx.fill();
    });
  }

  function fillSelectors() {
    const opts = state.series
      .map((s) => `<option value="${s.id}">${s.cls === "LIVE" ? "▶ " : "◌ "}${s.label}</option>`)
      .join("");
    ["#chart-market", "#liq-market"].forEach((selId) => {
      const el = $(selId);
      if (el) { el.innerHTML = opts; el.onchange = () => { drawChart(); renderLadder(); }; }
    });
  }

  function bindChartControls() {
    document.querySelectorAll("[data-window]").forEach((btn) => {
      btn.addEventListener("click", () => {
        chart.window = btn.dataset.window;
        drawChart();
      });
    });
  }

  // ---- liquidity ladder ----------------------------------------------------
  function renderLadder() {
    const root = $("#liq-root");
    if (!root) return;
    const sel = $("#liq-market");
    const b = state.ladder.find((x) => x.id === (sel && sel.value)) || state.ladder[0];
    if (!b) { root.innerHTML = `<p class="sess-note">no book in the current captures</p>`; return; }
    let html = `<p><strong>${b.label}</strong> ${badge(b.cls === "LIVE" ? "live" : "sim", b.cls)}</p>`;
    const s = b.summary || {};
    html += `<p class="sess-note">best bid ${fmtP(s.best_bid)} · best ask ${fmtP(s.best_ask)} · ` +
      `spread ${s.spread != null ? "$" + Number(s.spread).toFixed(2) : "—"} · ` +
      `depth YES ${s.depth_yes != null ? "$" + Number(s.depth_yes).toFixed(2) : "—"} · ` +
      `depth NO ${s.depth_no != null ? "$" + Number(s.depth_no).toFixed(2) : "—"}</p>`;
    const maxV = Math.max(1, ...((b.levels || []).flatMap((l) => [l.bid_contracts || 0, l.ask_contracts || 0])),
      ...(b.yes || []).map((x) => x[1] || 0), ...(b.no || []).map((x) => x[1] || 0));
    if (b.kind === "contracts") {
      html += `<table class="sess"><tr><th>Bid price</th><th>Contracts at bid</th><th>Ask price</th><th>Contracts at ask</th><th>Depth</th></tr>`;
      (b.levels || []).forEach((l) => {
        const w = Math.round((100 * Math.max(l.bid_contracts || 0, l.ask_contracts || 0)) / maxV);
        html += `<tr><td>${fmtP(l.bid_price)}</td><td>${l.bid_contracts ?? "—"}</td>` +
          `<td>${fmtP(l.ask_price)}</td><td>${l.ask_contracts ?? "—"}</td>` +
          `<td><div class="bar" style="width:${w}px"></div></td></tr>`;
      });
      html += `</table><p class="sess-note">Contracts shown exactly as captured (simulated book).</p>`;
    } else {
      html += `<table class="sess"><tr><th>YES price</th><th>Liquidity at level (as captured)</th><th>Contracts (derived = $/price)</th><th>Depth</th></tr>`;
      (b.yes || []).forEach(([px, dollars]) => {
        const contracts = px > 0 ? (dollars / px) : null;
        const w = Math.round((100 * (dollars || 0)) / maxV);
        html += `<tr><td>${fmtP(px)}</td><td>$${Number(dollars).toFixed(2)}</td>` +
          `<td>${contracts != null ? Math.round(contracts) : "—"} <span class="sess-note">(derived)</span></td>` +
          `<td><div class="bar" style="width:${w}px"></div></td></tr>`;
      });
      html += `</table><p class="sess-note">Dollars-at-level exactly as captured from the demo exchange ` +
        `(see provenance rows in <code>data/kalshi_sports.json</code>); contract counts are derived ` +
        `arithmetic ($/price) and labelled as such — no captured value is altered.</p>`;
    }
    root.innerHTML = html;
  }

  // ---- jumps ---------------------------------------------------------------
  function renderJumps() {
    const root = $("#jumps-root");
    if (!root) return;
    const rows = [];
    if (state.live) {
      (state.live.jumps || []).forEach((j) => {
        rows.push({
          t: j.t, ticker: j.ticker, league: j.league, from: j.from, to: j.to,
          delta: j.delta, direction: j.direction, cls: "LIVE",
          link: j.api_market_url || "", cause: "", cause_status: "",
          note: "captured from demo exchange tick history (px_src: " + (j.px_src || "—") + ")",
        });
      });
    }
    const pushSim = (arr) => (arr || []).forEach((j) => {
      rows.push({
        t: j.t, ticker: j.ticker || "", league: j.league || "", from: j.from, to: j.to,
        delta: j.delta, direction: j.direction, cls: "SIMULATED",
        link: j.cause || "", cause_status: j.cause_status || "",
        note: j.cause_note || "",
      });
    });
    if (state.events) {
      ((state.events.market_feed || {}).markets || []).forEach((m) => {
        pushSim((m.jumps || []).map((j) => ({
          t: Date.parse(j.to_ts) / 1000, ticker: m.market_ticker, league: m.category,
          from: j.from_price, to: j.to_price, delta: j.delta, direction: j.direction,
          cause: j.cause, cause_status: j.cause_status, cause_note: j.cause_note,
        })));
      });
    }
    if (state.sim) (state.sim.markets || []).forEach((m) => {
      pushSim((m.jumps || []).map((j) => ({
        t: Date.parse(j.to_ts) / 1000, ticker: m.market_ticker, league: m.category,
        from: j.from_price, to: j.to_price, delta: j.delta, direction: j.direction,
        cause: j.cause, cause_status: j.cause_status, cause_note: j.cause_note,
      })));
    });
    rows.sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
    if (!rows.length) {
      root.innerHTML = `<p class="sess-note">No jumps ≥ $0.10 in the current captures.</p>`;
      return;
    }
    let html = `<table class="sess"><tr><th>Time</th><th>League</th><th>Market</th><th>Move</th>` +
      `<th>From → To</th><th>Class</th><th>Cause link / status</th></tr>`;
    rows.forEach((j) => {
      const dirCls = j.direction === "up" ? "jump-up" : "jump-down";
      const linkHtml = j.link
        ? `<a href="${j.link}" target="_blank" rel="noopener">${j.link.length > 60 ? j.link.slice(0, 60) + "…" : j.link}</a>`
        : `<span class="sess-note">no link captured</span>`;
      const causeBadge = j.cause_status
        ? badge(j.cause_status === "verified" ? "live" : "sim", "cause: " + j.cause_status)
        : "";
      html += `<tr><td>${fmtT(j.t)}</td><td>${j.league || "—"}</td><td>${j.ticker}</td>` +
        `<td class="${dirCls}">${
          (j.delta > 0 ? "+" : "") + Number(j.delta).toFixed(3)
        }</td>` +
        `<td>${fmtP(j.from)} → ${fmtP(j.to)}</td>` +
        `<td>${badge(j.cls === "LIVE" ? "live" : "sim", j.cls)}</td>` +
        `<td>${linkHtml} ${causeBadge}<br><span class="sess-note">${j.note}</span></td></tr>`;
    });
    html += `</table>`;
    root.innerHTML = html;
  }

  // ---- boot ----------------------------------------------------------------
  function boot() {
    buildSeries();
    fillSelectors();
    bindChartControls();
    renderLive();
    drawChart();
    renderLadder();
    renderJumps();
  }

  Promise.allSettled([
    jget("data/kalshi_sports.json").then((d) => (state.live = d)),
    jget("data/events.json").then((d) => (state.events = d)),
    jget("data/markets.json").then((d) => (state.sim = d)),
  ]).then(boot);
})();
