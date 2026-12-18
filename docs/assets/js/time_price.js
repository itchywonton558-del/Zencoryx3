/* Time × price study — renders docs/data/time_price.json.
   No dependencies beyond site.js (Z.*). Every value printed here comes from the
   JSON written by scripts/build_time_price.py; nothing is computed in the
   browser except the canvas geometry and the nearest-point hover. */
(function () {
  "use strict";

  const MIN_X = 1;          // minutes to close, log axis start (1 min)
  const MAX_X = 10000;      // ~7 days
  const COLORS = { yes: "#4ade80", no: "#f87171", mean: "#7dd3fc", grid: "#1e2a38", text: "#8b9bb0" };

  function logPos(v) {
    const lo = Math.log10(MIN_X), hi = Math.log10(MAX_X);
    const c = Math.min(hi, Math.max(lo, Math.log10(Math.max(v, MIN_X))));
    return (hi - c) / (hi - lo);   // left = near close
  }

  function drawScatter(canvas, doc, opts) {
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth || 600;
    const h = Number(canvas.dataset.height || 360);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.height = h + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const pad = { l: 46, r: 12, t: 12, b: 30 };
    const iw = w - pad.l - pad.r;
    const ih = h - pad.t - pad.b;
    const xAt = (m) => pad.l + logPos(m) * iw;
    const yAt = (c) => pad.t + (1 - c / 100) * ih;

    // y grid + labels
    ctx.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textBaseline = "middle";
    ctx.textAlign = "right";
    [0, 25, 50, 75, 100].forEach((c) => {
      const y = yAt(c);
      ctx.strokeStyle = COLORS.grid;
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();
      ctx.fillStyle = COLORS.text;
      ctx.fillText(c + "¢", pad.l - 6, y);
    });

    // x grid at decade boundaries
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const ticks = [
      [1, "1m"], [10, "10m"], [60, "1h"], [360, "6h"], [1440, "1d"], [10080, "7d"],
    ];
    ticks.forEach(([m, label]) => {
      const x = xAt(m);
      ctx.strokeStyle = COLORS.grid;
      ctx.beginPath(); ctx.moveTo(x, pad.t); ctx.lineTo(x, h - pad.b); ctx.stroke();
      ctx.fillStyle = COLORS.text;
      ctx.fillText(label, x, h - pad.b + 6);
    });
    ctx.fillStyle = COLORS.text;
    ctx.textAlign = "center";
    ctx.fillText("minutes to close (log) →", pad.l + iw / 2, h - 12);

    // points
    const pts = (doc.scatter && doc.scatter.points) || [];
    pts.forEach((p) => {
      if (!opts.showNo && p.y_ === 0) return;
      ctx.fillStyle = p.y_ === 1 ? "rgba(74,222,128,.55)" : "rgba(248,113,113,.45)";
      ctx.beginPath();
      ctx.arc(xAt(p.x), yAt(p.y), 2.1, 0, Math.PI * 2);
      ctx.fill();
    });

    // mean price per band as a step line
    if (opts.showLine) {
      const bands = (doc.price_vs_close || []).filter((b) => b.mean_price !== null);
      ctx.strokeStyle = COLORS.mean;
      ctx.lineWidth = 2;
      ctx.beginPath();
      let started = false;
      bands.forEach((b) => {
        const hi = b.hi_min === null ? MAX_X : b.hi_min;
        const x1 = xAt(hi), x2 = xAt(b.lo_min);
        const y = yAt(b.mean_price * 100);
        if (!started) { ctx.moveTo(x1, y); started = true; } else { ctx.lineTo(x1, y); }
        ctx.lineTo(x2, y);
      });
      ctx.stroke();

      // legend
      ctx.fillStyle = COLORS.mean;
      ctx.fillRect(pad.l + 4, pad.t + 4, 14, 2);
      ctx.fillStyle = COLORS.text;
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.fillText("mean recorded price by band", pad.l + 22, pad.t + 5);
    }
  }

  function nearest(doc, mx, my, canvas) {
    const w = canvas.clientWidth || 600;
    const h = Number(canvas.dataset.height || 360);
    const pad = { l: 46, r: 12, t: 12, b: 30 };
    const iw = w - pad.l - pad.r, ih = h - pad.t - pad.b;
    let best = null, bestD = 1e9;
    ((doc.scatter && doc.scatter.points) || []).forEach((p) => {
      const x = pad.l + logPos(p.x) * iw;
      const y = pad.t + (1 - p.y / 100) * ih;
      const d = (x - mx) ** 2 + (y - my) ** 2;
      if (d < bestD) { bestD = d; best = p; }
    });
    return bestD < 400 ? best : null;
  }

  (async function () {
    let doc;
    try {
      doc = await Z.data("time_price.json");
    } catch (err) {
      Z.banner(document.getElementById("tp-banner"), {
        tone: "danger", title: "Data unavailable",
        text: "time_price.json could not be loaded: " + err.message,
      });
      return;
    }

    const inv = doc.inventory || {};
    const win = doc.window || {};
    const cov = doc.coverage || {};

    const set = (id, text) => {
      const el = document.getElementById(id);
      if (el) el.textContent = text;
    };
    set("window-line", (win.series_hours ? win.series_hours + " h" : "—") +
      (win.series_first_ts ? " (" + Z.fmt.ts(win.series_first_ts) + " → " + Z.fmt.ts(win.series_last_ts) + ")" : ""));
    set("sample-line", Z.fmt.int(inv.resolved_markets_used || 0) + " resolved markets · " +
      Z.fmt.int(inv.resolved_events_used || 0) + " resolved events · " +
      Z.fmt.int(inv.resolved_observations || 0) + " recorded quotes");
    set("bonf-family", String(doc.calibration_bonferroni_family_size || 0));
    document.querySelectorAll(".bonf-inline").forEach((n) => {
      n.textContent = String(doc.calibration_bonferroni_family_size || 0);
    });

    Z.banner(document.getElementById("tp-banner"), {
      tone: "sim",
      title: doc.data_class + " — measured from recorded demo data, nothing fetched",
      text: doc.note,
      items: [
        "Window: " + Z.fmt.ts(win.series_first_ts) + " → " + Z.fmt.ts(win.series_last_ts) +
          " (" + (win.series_hours || "—") + " h of recording)",
        "Sources: " + (doc.sources || []).length + " recorded feeds · every point carries its own provenance in the JSON",
        "Bootstrap: " + Z.fmt.int(inv.bootstrap_iterations || 0) + " resamples over events, fixed seed " + (inv.bootstrap_seed || "—"),
      ],
    });

    const tested = (doc.calibration || []).filter((c) => c.tested).length;
    const clear = (doc.verdict && doc.verdict.calibration_buckets_clearing_bonferroni) || [];
    Z.stats(document.getElementById("tp-stats"), [
      { label: "Resolved markets", value: Z.fmt.int(inv.resolved_markets_used || 0),
        sub: Z.fmt.int(inv.resolved_events_used || 0) + " events" },
      { label: "Recorded quotes used", value: Z.fmt.int(inv.resolved_observations || 0),
        sub: Z.fmt.int(inv.points_dropped_no_price || 0) + " dropped for no price" },
      { label: "Calibration buckets tested", value: Z.fmt.int(tested),
        sub: Z.fmt.int(clear.length) + " clear the Bonferroni bar" },
      { label: "Reversion (trade prints)", value: Z.fmt.num((doc.verdict || {}).persistence_p_same_sign_trade_only, 3),
        sub: "0.5 = coin flip; lower = reversion" },
    ]);

    // ---- scatter
    const canvas = document.getElementById("scatter");
    const opts = { showLine: true, showNo: true };
    const redraw = () => drawScatter(canvas, doc, opts);
    redraw();
    window.addEventListener("resize", redraw);
    document.getElementById("toggle-line").addEventListener("change", (e) => {
      opts.showLine = e.target.checked; redraw();
    });
    document.getElementById("toggle-no").addEventListener("change", (e) => {
      opts.showNo = e.target.checked; redraw();
    });
    set("scatter-badge", ((doc.scatter || {}).shown || 0) + " of " +
      ((doc.scatter || {}).total || 0) + " quotes plotted");
    set("scatter-note", "deterministic sample, every " + ((doc.scatter || {}).sampled_every || 1) + "th resolved quote");
    canvas.addEventListener("mousemove", (e) => {
      const r = canvas.getBoundingClientRect();
      const p = nearest(doc, e.clientX - r.left, e.clientY - r.top, canvas);
      set("scatter-hover", p
        ? p.t + " · " + Z.fmt.num(p.x, 1) + " min to close · " + Z.fmt.num(p.y, 1) + "¢ · resolved " + (p.y_ === 1 ? "yes" : "no")
        : "");
    });
    canvas.addEventListener("mouseleave", () => set("scatter-hover", ""));

    // ---- table 1
    Z.table(document.getElementById("tbl-close"), {
      rows: doc.price_vs_close || [],
      empty: "No resolved markets with recorded quotes.",
      columns: [
        { label: "Time to close", key: "bucket" },
        { label: "Quotes", key: "n_obs", num: true },
        { label: "Events", key: "n_events", num: true },
        { label: "Mean price", render: (r) => r.mean_price === null ? "—" : Z.fmt.num(r.mean_price * 100, 1) + "¢", num: true },
        { label: "Realised YES", render: (r) => r.obs_rate === null ? "—" : Z.fmt.pct(r.obs_rate), num: true },
        { label: "Gap [95% cluster CI]", render: (r) => r.gap === null ? "—" :
            Z.fmt.pctPts(r.gap) + " [" + Z.fmt.pctPts(r.ci_lo) + ", " + Z.fmt.pctPts(r.ci_hi) + "]" },
        { label: "Brier", render: (r) => Z.fmt.num(r.brier, 3), num: true, hint: "price vs outcome; lower is better" },
        { label: "Base Brier", render: (r) => Z.fmt.num(r.brier_base_rate, 3), num: true, hint: "band's own average rate vs outcome" },
        { label: "Testable", render: (r) => Z.passBadge(r.tested) },
      ],
    });

    // ---- table 2
    Z.table(document.getElementById("tbl-cal"), {
      rows: doc.calibration || [],
      empty: "No price buckets.",
      rowClass: (r) => r.clears_zero ? "" : "",
      columns: [
        { label: "Price bucket", key: "bucket" },
        { label: "Quotes", key: "n_obs", num: true },
        { label: "Events", key: "n_events", num: true },
        { label: "Mean price", render: (r) => r.mean_price === null ? "—" : Z.fmt.num(r.mean_price * 100, 1) + "¢", num: true },
        { label: "Realised YES", render: (r) => r.obs_rate === null ? "—" : Z.fmt.pct(r.obs_rate), num: true },
        { label: "Gap [95% CI]", render: (r) => r.gap === null ? "—" :
            Z.fmt.pctPts(r.gap) + " [" + Z.fmt.pctPts(r.ci_lo) + ", " + Z.fmt.pctPts(r.ci_hi) + "]" },
        { label: "p (raw)", render: (r) => Z.fmt.num(r.p_one_sided, 4), num: true },
        { label: "p (Bonf.)", render: (r) => Z.fmt.num(r.p_bonferroni, 4), num: true },
        { label: "Clears zero", render: (r) => Z.passBadge(r.clears_zero) },
        { label: "Testable", render: (r) => Z.passBadge(r.tested) },
      ],
    });

    // ---- table 3
    Z.table(document.getElementById("tbl-move"), {
      rows: doc.move_vs_time || [],
      empty: "No consecutive quote pairs.",
      columns: [
        { label: "Elapsed", key: "bucket" },
        { label: "Pairs", key: "n_pairs", num: true },
        { label: "Median |Δ|", render: (r) => r.median_abs_cents === null ? "—" : Z.fmt.num(r.median_abs_cents, 2) + "¢", num: true },
        { label: "RMS |Δ|", render: (r) => r.rms_cents === null ? "—" : Z.fmt.num(r.rms_cents, 2) + "¢", num: true },
        { label: "Jumps ≥10¢", key: "jumps_ge_10c", num: true },
        { label: "Jumps / hour", render: (r) => Z.fmt.num(r.jumps_per_hour, 3), num: true },
        { label: "Pairs moving ≤1¢", render: (r) => r.at_or_below_one_cent === null ? "—" : Z.fmt.pct(r.at_or_below_one_cent), num: true,
          hint: "share of pairs that are effectively a stale quote" },
      ],
    });

    // ---- table 4
    Z.table(document.getElementById("tbl-liq"), {
      rows: doc.liquidity || [],
      empty: "No snapshot rows with depth.",
      columns: [
        { label: "Time to close", key: "bucket" },
        { label: "Snapshot rows", key: "n_points", num: true },
        { label: "Markets", key: "n_markets", num: true },
        { label: "Median spread", render: (r) => r.median_spread_cents === null ? "—" : Z.fmt.num(r.median_spread_cents, 2) + "¢", num: true,
          sub: (r) => (r.p25_spread_cents === null ? "" : "p25 " + Z.fmt.num(r.p25_spread_cents, 1) + " / p75 " + Z.fmt.num(r.p75_spread_cents, 1)) },
        { label: "Median ask size", render: (r) => r.median_ask_size === null ? "—" : Z.fmt.num(r.median_ask_size, 0), num: true },
        { label: "Round-trip friction", render: (r) => r.round_trip_friction_cents === null ? "—" : Z.fmt.num(r.round_trip_friction_cents, 2) + "¢", num: true,
          hint: "median spread + two official taker fees at the measured price" },
        { label: "Median move in band", render: (r) => r.median_abs_move_cents === null ? "—" : Z.fmt.num(r.median_abs_move_cents, 2) + "¢", num: true,
          sub: (r) => (r.median_elapsed_minutes === null ? "" : "over " + Z.fmt.num(r.median_elapsed_minutes, 0) + " min") },
        { label: "Move clears friction", render: (r) => {
            const f = (doc.friction_vs_move || []).find((x) => x.bucket === r.bucket);
            return f && f.median_move_clears_friction !== null ? Z.passBadge(f.median_move_clears_friction) : "—";
          } },
      ],
    });

    // ---- persistence
    Z.table(document.getElementById("tbl-persist"), {
      rows: doc.persistence || [],
      empty: "No move triples.",
      columns: [
        { label: "Condition", render: (r) => {
            const names = {
              all_nonzero_moves: "all non-zero moves",
              trade_prints_only: "trade prints only (bounce control)",
              prior_move_ge_10c: "prior move ≥10¢",
            };
            return names[r.condition] || r.condition;
          } },
        { label: "Triples", key: "n", num: true },
        { label: "Events", key: "n_events", num: true },
        { label: "p(same sign)", render: (r) => Z.fmt.num(r.p_same_sign, 3), num: true },
        { label: "95% cluster CI", render: (r) => r.ci_lo === null ? "—" :
            "[" + Z.fmt.num(r.ci_lo, 3) + ", " + Z.fmt.num(r.ci_hi, 3) + "]" },
        { label: "vs coin flip", render: (r) => r.ci_hi === null ? "—" :
            Z.passBadge(r.ci_hi < 0.5 || r.ci_lo > 0.5) },
        { label: "Mean next |move|", render: (r) => r.mean_next_abs_cents === null ? "—" : Z.fmt.num(r.mean_next_abs_cents, 2) + "¢", num: true },
      ],
    });

    // ---- power
    Z.table(document.getElementById("tbl-power"), {
      rows: doc.power || [],
      empty: "No testable buckets.",
      columns: [
        { label: "Price bucket", key: "bucket" },
        { label: "Events recorded", key: "observed_events", num: true },
        { label: "Events needed (80%)", render: (r) => r.events_needed_80pct === null ? "—" : Z.fmt.int(r.events_needed_80pct), num: true },
        { label: "Enough?", render: (r) => r.already_enough === null ? "—" : Z.passBadge(r.already_enough) },
      ],
    });

    // ---- coverage + notes
    const kv = document.getElementById("coverage-kv");
    if (kv) {
      kv.textContent = "";
      const rows = [
        ["Resolved markets with any recorded quote", cov.resolved_markets_with_any_point],
        ["… with a quote within 60 min of close", cov.within_60min_of_close],
        ["… within 30 min", cov.within_30min_of_close],
        ["… within 10 min", cov.within_10min_of_close],
        ["Median minutes of last quote before close", cov.median_minutes_of_last_point_before_close],
        ["Share whose last quote is >60 min before close", cov.share_30min_snapshots_unavailable_at_close],
        ["Quotes dropped for no usable price", inv.points_dropped_no_price],
      ];
      rows.forEach(([k, v]) => {
        const dt = document.createElement("dt"); dt.textContent = k;
        const dd = document.createElement("dd");
        dd.textContent = (v === null || v === undefined) ? "—"
          : (k.startsWith("Share") ? Z.fmt.pct(v) : (k.startsWith("Median minutes") ? Z.fmt.num(v, 1) + " min" : Z.fmt.int(v)));
        kv.appendChild(dt); kv.appendChild(dd);
      });
    }
    const notes = document.getElementById("notes-list");
    if (notes) {
      notes.textContent = "";
      (doc.notes || []).forEach((n) => {
        const li = document.createElement("li");
        li.textContent = n;
        notes.appendChild(li);
      });
    }

    // ---- verdict
    const v = doc.verdict || {};
    Z.banner(document.getElementById("verdict-banner"), {
      tone: v.reversion_survives_bounce_control ? "sim" : "neutral",
      title: "Measured, not claimed",
      text: v.statement,
      items: [
        "Calibration: " + Z.fmt.int(v.calibration_buckets_tested || 0) + " testable buckets, " +
          ((v.calibration_buckets_clearing_bonferroni || []).length) + " clear the Bonferroni bar",
        "Persistence: p(same sign) " + Z.fmt.num(v.persistence_p_same_sign_all, 3) +
          " overall, " + Z.fmt.num(v.persistence_p_same_sign_trade_only, 3) + " on trade prints only " +
          "(CI " + Z.fmt.num(((v.persistence_trade_only_ci || [])[0]), 3) + "–" + Z.fmt.num(((v.persistence_trade_only_ci || [])[1]), 3) + ")",
        "Friction: median move clears the round trip in " + Z.fmt.int(v.friction_buckets_where_median_move_clears_friction || 0) +
          " of " + Z.fmt.int(v.friction_buckets_compared || 0) + " bands",
        "30–60 min gap to resolution: " + Z.fmt.pctPts(v.price_vs_close_30_60_gap) +
          " (CI " + Z.fmt.pctPts(((v.price_vs_close_30_60_ci || [])[0])) + " to " + Z.fmt.pctPts(((v.price_vs_close_30_60_ci || [])[1])) + ")",
      ],
    });

    // ---- sources
    const host = document.getElementById("sources-list");
    if (host) {
      Z.table(host, {
        rows: doc.sources || [],
        empty: "No sources recorded.",
        columns: [
          { label: "Feed", key: "id", mono: true },
          { label: "Rows", key: "rows", num: true },
          { label: "What it carries", key: "what" },
          { label: "Endpoint", render: (r) => Z.link(r.url, "open ↗", "mono") },
        ],
      });
      const fee = document.createElement("p");
      fee.className = "small muted";
      fee.appendChild(document.createTextNode("Taker fee formula (0.07 × C × P × (1−P), rounded up per contract): "));
      fee.appendChild(Z.link(doc.fee_schedule_url, "official Kalshi fee schedule ↗", "mono"));
      host.appendChild(fee);
    }
  })();
})();
