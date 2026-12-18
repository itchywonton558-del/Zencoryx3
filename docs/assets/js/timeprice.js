/* Time–price lab — renders data/timeprice.json exactly as published.
 *
 * Never computes a number the document does not carry: missing cells render
 * as "—". All tables come from the explore split; the holdout carries counts
 * only until scripts/timeprice_eval.py opens it for a frozen pre-registration.
 */
(function () {
  "use strict";

  const state = { doc: null, seriesIdx: 0, window: "full" };

  function shortTicker(t) {
    return t.length > 34 ? t.slice(0, 33) + "…" : t;
  }

  function renderStats(doc) {
    const u = doc.universe || {};
    const a = doc.explore_aggregates || {};
    Z.stats(Z.q("tp-stats"), [
      { label: "Price points", value: Z.fmt.int(u.points) },
      { label: "Tickers with a series", value: Z.fmt.int(u.tickers_with_series) },
      { label: "Explore tickers", value: Z.fmt.int(a.tickers), tone: "ok" },
      { label: "Holdout tickers (sealed)", value: Z.fmt.int(u.holdout_tickers), tone: "blocked" },
      { label: "Span (UTC)", value: (u.span && u.span.start ? Z.fmt.short(u.span.start, 10) + " → " + Z.fmt.short(u.span.end, 10) : "—"), small: true },
      { label: "Resolved tickers", value: Z.fmt.int(u.resolved_tickers), small: true },
    ]);
  }

  function renderProtocol(doc) {
    const p = doc.protocol || {};
    Z.banner(Z.q("tp-protocol"), {
      tone: "warn",
      title: "Selection protocol — explore in, holdout sealed",
      text: doc.note || "",
      items: [
        "Split: " + (p.split_rule || "—"),
        "Jump: " + (p.jump_definition || "—") + "; primary pair gap ≤ " + (p.max_gap_min || "—") + " min (sensitivity " + (p.sensitivity_gap_min || "—") + " min).",
        "Holdout is opened only by " + (p.holdout_opened_by || "scripts/timeprice_eval.py") + " after a pre-registration is frozen — every aggregate on this page is explore-half.",
        "Demo exchange, recorded data, two days of history. Descriptive research — not a pick, not betting advice.",
      ],
    });
  }

  function renderJumps(doc) {
    const rows = ((doc.explore_aggregates || {}).jump_rate_by_t2c) || [];
    Z.table(Z.q("tp-jumps"), {
      columns: [
        { key: "bucket", label: "Time to close" },
        { key: "n_pairs", label: "Pairs", num: true },
        { key: "n_jumps_ge10c", label: "Jumps ≥10¢", num: true },
        { label: "Jump rate", num: true, render: (r) => Z.fmt.pct(r.jump_rate) },
      ],
      rows,
      empty: "No pairs recorded.",
    });
  }

  function renderVol(doc) {
    const rows = ((doc.explore_aggregates || {}).abs_delta_cents_per_hour_by_t2c) || [];
    Z.table(Z.q("tp-vol"), {
      columns: [
        { key: "bucket", label: "Time to close" },
        { key: "n_values", label: "n", num: true },
        { label: "Median ¢/h", num: true, render: (r) => Z.fmt.num(r.median, 2) },
        { label: "p25", num: true, render: (r) => Z.fmt.num(r.p25, 2) },
        { label: "p75", num: true, render: (r) => Z.fmt.num(r.p75, 2) },
      ],
      rows,
      empty: "No pairs recorded.",
    });
  }

  function renderSpread(doc) {
    const a = doc.explore_aggregates || {};
    Z.table(Z.q("tp-spread"), {
      columns: [
        { key: "bucket", label: "Time to close" },
        { key: "n_values", label: "n", num: true },
        { label: "Median spread", num: true, render: (r) => Z.fmt.num(r.median, 1) + "¢" },
        { label: "p25–p75", num: true, render: (r) => Z.fmt.num(r.p25, 1) + "–" + Z.fmt.num(r.p75, 1) + "¢" },
      ],
      rows: a.spread_cents_by_t2c || [],
      empty: "No quotes recorded.",
    });
    Z.table(Z.q("tp-spread-price"), {
      columns: [
        { key: "bucket", label: "Mid price" },
        { key: "n_values", label: "n", num: true },
        { label: "Median spread", num: true, render: (r) => Z.fmt.num(r.median, 1) + "¢" },
        { label: "p25–p75", num: true, render: (r) => Z.fmt.num(r.p25, 1) + "–" + Z.fmt.num(r.p75, 1) + "¢" },
      ],
      rows: a.spread_cents_by_price || [],
      empty: "No quotes recorded.",
    });
  }

  function renderReversion(doc) {
    const rr = ((doc.explore_aggregates || {}).jump_reversion) || {};
    Z.banner(Z.q("tp-reversion-note"), {
      tone: "",
      title: "Overall: " + (rr.n_jumps ? Z.fmt.pct(rr.revert_rate) : "—") + " of jumps reverted (n=" + (rr.n_jumps || 0) + ")",
      text: rr.definition || "",
      items: [
        "Continues: " + (rr.n_continues || 0) + " · flat: " + (rr.n_flat || 0) + " · reverts: " + (rr.n_reverts || 0) + ".",
        "Unconditional reversion ≈ coin flip; the hypothesis conditions on time-to-expiry (>24 h arm only).",
      ],
    });
    Z.table(Z.q("tp-reversion"), {
      columns: [
        { key: "bucket", label: "Time to close at jump" },
        { key: "n_jumps", label: "Jumps", num: true },
        { key: "n_reverts", label: "Reverted", num: true },
        { label: "Revert rate", num: true, render: (r) => Z.fmt.pct(r.revert_rate) },
      ],
      rows: rr.by_t2c || [],
      empty: "No jumps with a following pair.",
    });
  }

  function renderConvergence(doc) {
    const c = doc.convergence_explore || {};
    Z.table(Z.q("tp-convergence"), {
      columns: [
        { key: "bucket", label: "Time to close" },
        { key: "n_points", label: "Points", num: true },
        { label: "Favorite hit rate", num: true, render: (r) => Z.fmt.pct(r.favorite_hit_rate) },
        { label: "Median |mid − result|", num: true, render: (r) => Z.fmt.num(r.median_abs_error_cents, 1) + "¢" },
      ],
      rows: c.by_t2c || [],
      empty: "No resolved tickers with series in the explore split.",
    });
  }

  /* --- SVG price-path chart (no canvas, no deps) --- */
  const NS = "http://www.w3.org/2000/svg";

  function svgEl(tag, attrs) {
    const n = document.createElementNS(NS, tag);
    for (const k of Object.keys(attrs || {})) n.setAttribute(k, attrs[k]);
    return n;
  }

  function windowedPoints(points) {
    if (state.window === "full" || !points.length) return points;
    const hours = { "24h": 24, "12h": 12, "6h": 6 }[state.window] || 0;
    if (!hours) return points;
    const end = new Date(points[points.length - 1].ts).getTime();
    const cutoff = end - hours * 3600 * 1000;
    return points.filter((p) => new Date(p.ts).getTime() >= cutoff);
  }

  function renderChart(doc) {
    const host = Z.q("tp-chart");
    if (!host) return;
    host.textContent = "";
    const samples = doc.chart_samples_explore || [];
    if (!samples.length) {
      Z.banner(host, { tone: "warn", title: "No explore-half series with ≥ 4 points", text: "" });
      return;
    }
    const sel = samples[Math.min(state.seriesIdx, samples.length - 1)];
    const pts = windowedPoints(sel.points || []);
    const W = 760, H = 280, L = 46, R = 14, T = 14, B = 40;
    const svg = svgEl("svg", {
      viewBox: "0 0 " + W + " " + H,
      width: "100%", height: "auto",
      role: "img",
      "aria-label": "Mid price over time for " + sel.ticker,
    });
    if (!pts.length) {
      svg.appendChild(svgEl("text", { x: W / 2, y: H / 2, "text-anchor": "middle", fill: "#888" }));
      host.appendChild(svg);
      return;
    }
    const times = pts.map((p) => new Date(p.ts).getTime());
    let t0 = Math.min.apply(null, times), t1 = Math.max.apply(null, times);
    if (t0 === t1) { t0 -= 1800e3; t1 += 1800e3; }
    const x = (t) => L + ((t - t0) / (t1 - t0)) * (W - L - R);
    const y = (c) => T + (1 - c / 100) * (H - T - B);

    [0, 25, 50, 75, 100].forEach((c) => {
      svg.appendChild(svgEl("line", { x1: L, x2: W - R, y1: y(c), y2: y(c), stroke: "#e3e6ea" }));
      const lbl = svgEl("text", { x: L - 6, y: y(c) + 4, "text-anchor": "end", fill: "#666", "font-size": "11" });
      lbl.textContent = c + "¢";
      svg.appendChild(lbl);
    });
    const fmtT = (ms) => new Date(ms).toISOString().slice(5, 16).replace("T", " ");
    [t0, t1].forEach((t, i) => {
      const lbl = svgEl("text", {
        x: i === 0 ? L : W - R, y: H - 14,
        "text-anchor": i === 0 ? "start" : "end", fill: "#666", "font-size": "11",
      });
      lbl.textContent = fmtT(t) + "Z";
      svg.appendChild(lbl);
    });

    const d = pts.map((p, i) =>
      (i ? "L" : "M") + x(new Date(p.ts).getTime()).toFixed(1) + " " + y(p.mid_cents).toFixed(1)
    ).join(" ");
    svg.appendChild(svgEl("path", { d: d, fill: "none", stroke: "#2b6cb0", "stroke-width": "2" }));
    pts.forEach((p) => {
      const c = svgEl("circle", {
        cx: x(new Date(p.ts).getTime()).toFixed(1), cy: y(p.mid_cents).toFixed(1),
        r: "3", fill: "#2b6cb0",
      });
      const title = svgEl("title", {});
      title.textContent = p.ts + " · mid " + p.mid_cents + "¢ · spread " + p.spread_cents +
        "¢ · close in " + p.t2c_min + " min";
      c.appendChild(title);
      svg.appendChild(c);
    });
    host.appendChild(svg);

    Z.banner(Z.q("tp-chart-note"), {
      tone: "",
      title: sel.ticker,
      text: pts.length + " recorded points in view (window: " + state.window + "). " +
        "Hover a point for quote time, mid, spread and time to close. " +
        "Explore-half sample only — never a holdout ticker.",
    });
  }

  function renderChartControls(doc) {
    const picker = Z.q("tp-series-picker");
    const win = Z.q("tp-window-picker");
    const samples = doc.chart_samples_explore || [];
    if (picker) {
      picker.textContent = "";
      samples.forEach((s, i) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "chip" + (i === state.seriesIdx ? " active" : "");
        b.textContent = shortTicker(s.ticker);
        b.title = s.ticker;
        b.addEventListener("click", () => { state.seriesIdx = i; renderChartControls(doc); renderChart(doc); });
        picker.appendChild(b);
      });
    }
    if (win) {
      win.textContent = "";
      ["full", "24h", "12h", "6h"].forEach((w) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "chip" + (w === state.window ? " active" : "");
        b.textContent = w === "full" ? "full span" : "last " + w;
        b.addEventListener("click", () => { state.window = w; renderChartControls(doc); renderChart(doc); });
        win.appendChild(b);
      });
    }
  }

  function renderLive(doc) {
    const live = doc.live_cross_section || {};
    if (!live.available) {
      Z.banner(Z.q("tp-live-jumps"), { tone: "warn", title: "Latest sports capture not available", text: "" });
      return;
    }
    const j = live.jumps_ge_10c || {};
    Z.stats(Z.q("tp-live-stats"), [
      { label: "Capture", value: Z.fmt.ts(live.capture_generated_at), small: true },
      { label: "Moves ≥ $0.10", value: Z.fmt.int(j.n) },
      { label: "All recorded moves", value: Z.fmt.int(j.n_all_recorded), small: true },
      { label: "Markets with a book", value: Z.fmt.int((live.depth || {}).n_markets_with_book) },
      { label: "Median YES depth ±5¢", value: Z.fmt.num((live.depth || {}).median_yes_depth_within_5c, 0) + " ctr", small: true },
    ]);
    Z.table(Z.q("tp-live-jumps"), {
      columns: [
        { key: "ticker", label: "Ticker", mono: true },
        { label: "Δ", num: true, render: (r) => (r.delta_dollars >= 0 ? "+" : "") + Z.fmt.num(r.delta_dollars, 3) + "$" },
        { label: "from → to", num: true, render: (r) => Z.fmt.num(r.from, 3) + " → " + Z.fmt.num(r.to, 3) },
        { label: "time (UTC)", render: (r) => r.t ? Z.fmt.ts(new Date(r.t * 1000).toISOString()) : "—" },
        { label: "source", render: (r) => r.url ? Z.link(r.url, "market") : "—" },
      ],
      rows: (j.examples || []),
      empty: "No ≥$0.10 moves in this capture.",
    });
    Z.table(Z.q("tp-depth"), {
      columns: [
        { label: "Book depth near mid", render: () => "YES depth within ±5¢ of mid, latest capture" },
        { label: "median", num: true, render: () => Z.fmt.num((live.depth || {}).median_yes_depth_within_5c, 1) + " ctr" },
        { label: "p25–p75", num: true, render: () => Z.fmt.num((live.depth || {}).p25, 1) + "–" + Z.fmt.num((live.depth || {}).p75, 1) + " ctr" },
        { label: "markets", num: true, render: () => Z.fmt.int((live.depth || {}).n_markets_with_book) },
      ],
      rows: [{}],
      empty: "",
    });
  }

  function renderTrades(doc) {
    const t = doc.demo_trades || {};
    const statusRows = Object.keys(t.by_status || {}).map((k) => ({
      status: k, n: t.by_status[k],
      counts_toward_pnl: k === "settled" ? "yes" : "no",
    }));
    Z.stats(Z.q("tp-trades"), [
      { label: "Recorded rows", value: Z.fmt.int(t.n_recorded) },
      { label: "Filled + settled", value: Z.fmt.int(t.n_filled_settled), tone: "ok" },
      { label: "Won / lost", value: (t.n_won || 0) + " / " + (t.n_lost || 0), small: true },
      { label: "Net P&L (settled)", value: Z.fmt.usd(t.net_pnl_usd_settled), small: true },
      { label: "Median pick gap", value: Z.fmt.num((t.gap_min || {}).median, 2) + " min", small: true },
      { label: "Median jump", value: Z.fmt.num((t.jump_delta_c || {}).median, 1) + "¢", small: true },
    ]);
    Z.table(Z.q("tp-trades"), {
      columns: [
        { key: "status", label: "Status", mono: true },
        { key: "n", label: "Rows", num: true },
        { key: "counts_toward_pnl", label: "Counts toward P&L", num: true },
      ],
      rows: statusRows,
      empty: "No recorded trades.",
    });
  }

  async function renderEval() {
    let ev;
    try {
      const res = await fetch("data/timeprice_eval.json", { cache: "no-store" });
      if (!res.ok) throw new Error("HTTP " + res.status);
      ev = await res.json();
    } catch (err) {
      const msg = String(err && err.message ? err.message : err);
      if (msg.indexOf("HTTP 404") !== -1) {
        Z.banner(Z.q("tp-eval-banner"), {
          tone: "",
          title: "Holdout evaluation not yet published",
          text: "The frozen pre-registration exists; docs/data/timeprice_eval.json has not been generated in this deployment.",
        });
        return;
      }
      Z.fail(Z.q("tp-eval-banner"), err);
      return;
    }

    const verdict = ev.verdict || "—";
    const tone = verdict === "APPROVED" ? "ok" : (verdict === "REJECTED" ? "blocked" : "warn");
    Z.banner(Z.q("tp-eval-banner"), {
      tone: tone === "ok" ? "" : (tone === "blocked" ? "blocked" : "warn"),
      title: "Verdict: " + verdict,
      text: ev.note || "",
      items: [
        "Strategy " + (ev.strategy_id || "—") + " · pre-registration " +
          ((ev.prereg && ev.prereg.sha256) || "—").slice(0, 16) + "… frozen " +
          ((ev.prereg && ev.prereg.frozen_at) || "—") + " (sidecar verified: " +
          ((ev.prereg && ev.prereg.sidecar_verified) ? "yes" : "no") + ")",
        "Evaluated " + Z.fmt.ts(ev.generated_at) + " · data class " + (ev.data_class || "—"),
        verdict === "APPROVED"
          ? "Approved for PAPER/DEMO use only — never a live-money claim."
          : "NOT approved for betting. The rule stands rejected/inconclusive as printed; thresholds may not be changed to rescue it.",
      ],
    });

    const u = ev.universe || {}, s = ev.summary || {};
    Z.stats(Z.q("tp-eval-stats"), [
      { label: "Signal events (holdout)", value: Z.fmt.int(u.events_total) },
      { label: "Graded (official result)", value: Z.fmt.int(u.events_graded), tone: u.events_graded >= 10 ? "ok" : "" },
      { label: "Awaiting official result", value: Z.fmt.int(u.events_awaiting_official_result), small: true },
      { label: "Skipped (entry band)", value: Z.fmt.int(u.events_skipped_entry_band), small: true },
      { label: "Net P&L after fees", value: Z.fmt.num(s.net_pnl_cents, 1) + "¢", small: true },
      { label: "ROI / wins–losses", value: Z.fmt.pct(s.roi) + " · " + (s.wins || 0) + "–" + (s.losses || 0), small: true },
    ]);

    Z.table(Z.q("tp-eval-gates"), {
      columns: [
        { key: "gate", label: "Gate" },
        { label: "Result", render: (r) => r.passed === null ? "not run" : (r.passed ? Z.passBadge(true) : Z.passBadge(false)) },
        { key: "detail", label: "Detail" },
      ],
      rows: Object.keys(ev.gates || {}).map((k) => ({ gate: k, ...(ev.gates[k] || {}) })),
      empty: "No gates recorded.",
    });

    Z.table(Z.q("tp-eval-events"), {
      columns: [
        { key: "ts", label: "Signal time (UTC)", render: (r) => Z.fmt.ts(r.ts) },
        { key: "ticker", label: "Ticker", mono: true },
        { label: "Δ mid", num: true, render: (r) => Z.fmt.num(r.d_mid_cents, 1) + "¢" },
        { label: "Faded", render: (r) => (r.faded_side || "—").toUpperCase() },
        { label: "Entry", num: true, render: (r) => Z.fmt.num(r.entry_cents, 1) + "¢" },
        { label: "Result", render: (r) => r.result ? r.result.toUpperCase() : (r.skipped ? "skipped" : "awaiting") },
        { label: "P&L", num: true, render: (r) => (r.pnl_cents === undefined ? "—" : Z.fmt.num(r.pnl_cents, 2) + "¢") },
        { label: "settlement", render: (r) => r.settlement_source ? Z.link(r.settlement_source, "market") : "—" },
      ],
      rows: ev.events || [],
      empty: "No holdout events.",
    });
  }

  function renderSources(doc) {
    const rows = (doc.sources || []).map((s) => ({
      path: s.path,
      n: s.rows !== undefined ? s.rows : (s.files !== undefined ? s.files + " files" : "—"),
      bytes: Z.fmt.int(s.bytes),
      hash: (s.sha256 || s.manifest_sha256 || "").slice(0, 16) + "…",
    }));
    Z.table(Z.q("tp-sources"), {
      columns: [
        { key: "path", label: "Input", mono: true },
        { key: "n", label: "Rows", num: true },
        { key: "bytes", label: "Bytes", num: true },
        { key: "hash", label: "SHA-256 (head)", mono: true },
      ],
      rows,
      empty: "No sources recorded.",
    });
    const gen = doc.generated_at || "";
    const p = Z.q("tp-sources");
    if (p) {
      const note = document.createElement("p");
      note.className = "small";
      note.textContent = "Built " + Z.fmt.ts(gen) + " · data class " + (doc.data_class || "—") +
        " · full report: reports/timeprice-2026-12-18-db44294e.md (repository)";
      p.appendChild(note);
    }
  }

  function renderLimits(doc) {
    Z.banner(Z.q("tp-limits"), {
      tone: "blocked",
      title: "Limitations",
      text: "Read before using anything on this page.",
      items: [
        "Demo exchange only (external-api.demo.kalshi.co) — play-money books; structure may not transfer to the real exchange.",
        "Explore split only: every aggregate here has touched the rule-selection process. The holdout is sealed until a pre-registration is frozen and evaluated by scripts/timeprice_eval.py.",
        "Two days of recorded history (2026-12-16 → 2026-12-18); near-close buckets carry small n (4–52 pairs).",
        "No DraftKings prices in this study (F-02) — no beat-the-price claim is made here.",
        "Empty/stub books are excluded by the quote filter (10,179 of 18,186 rows dropped, counted, never imputed).",
        "Not a pick, not betting advice. Blank cells mean unverified, not zero.",
      ],
    });
  }

  async function main() {
    let doc;
    try {
      doc = await Z.data("timeprice.json");
    } catch (err) {
      Z.fail(Z.q("tp-stats"), err);
      return;
    }
    state.doc = doc;
    renderStats(doc);
    renderProtocol(doc);
    renderJumps(doc);
    renderVol(doc);
    renderSpread(doc);
    renderReversion(doc);
    renderConvergence(doc);
    renderChartControls(doc);
    renderChart(doc);
    renderLive(doc);
    renderTrades(doc);
    await renderEval();
    renderSources(doc);
    renderLimits(doc);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", main);
  } else {
    main();
  }
})();
