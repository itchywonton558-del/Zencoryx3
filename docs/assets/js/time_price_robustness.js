/* Price & time — renders docs/data/time_price_robustness.json (RECORDED-OBSERVATION).
   No dependencies beyond the shared helpers in site.js. Blank means "not
   computable from the inputs", never zero. */
(function () {
  "use strict";

  let DOC = null;
  let cut = "all";

  const cents = (v) => (v === null || v === undefined ? "—" : Number(v).toFixed(1) + "¢");
  const num = (v, d) => (v === null || v === undefined ? "—" : Number(v).toFixed(d === undefined ? 3 : d));
  const pval = (c) => {
    if (!c) return "—";
    if (c.p_two_sided === null || c.p_two_sided === undefined) return c.note || "—";
    if (c.p_two_sided === 0) return "< 1e-308";
    return Number(c.p_two_sided).toExponential(2);
  };
  const int = (v) => (v === null || v === undefined ? "—" : Number(v).toLocaleString("en-US"));

  /* ---- simple SVG bar chart ------------------------------------------- */
  function barChart(host, rows, opts) {
    if (!host) return;
    host.textContent = "";
    const data = rows.filter((r) => r.value !== null && r.value !== undefined);
    if (!data.length) {
      host.appendChild(Z.el("p", { class: "small", text: opts.empty || "No computable values." }));
      return;
    }
    const W = 720, H = 190, PAD_L = 44, PAD_B = 46, PAD_T = 14, PAD_R = 8;
    const max = Math.max.apply(null, data.map((d) => d.value).concat([0])) || 1;
    const bw = (W - PAD_L - PAD_R) / data.length;
    const svg = Z.el("svg", {
      class: "tp-chart", viewBox: "0 0 " + W + " " + H,
      role: "img", "aria-label": opts.label || "bar chart",
    });
    svg.appendChild(Z.el("line", { class: "axis", x1: PAD_L, y1: H - PAD_B, x2: W - PAD_R, y2: H - PAD_B }));
    [0, 0.5, 1].forEach((f) => {
      const y = H - PAD_B - f * (H - PAD_B - PAD_T);
      svg.appendChild(Z.el("line", { class: "axis", x1: PAD_L, y1: y, x2: W - PAD_R, y2: y, opacity: f === 0 ? 1 : 0.4 }));
      svg.appendChild(Z.el("text", { x: 4, y: y + 4, text: (max * f).toFixed(opts.decimals || 1) + (opts.unit || "") }));
    });
    data.forEach((d, i) => {
      const h = Math.max(1, (d.value / max) * (H - PAD_B - PAD_T));
      const x = PAD_L + i * bw + bw * 0.15;
      svg.appendChild(Z.el("rect", {
        class: d.alt ? "bar-alt" : "bar", x: x, y: H - PAD_B - h,
        width: bw * 0.7, height: h, rx: 2,
      }));
      svg.appendChild(Z.el("text", {
        x: x + bw * 0.35, y: H - PAD_B + 14, "text-anchor": "middle", text: d.label,
      }));
      if (d.sub) {
        svg.appendChild(Z.el("text", {
          x: x + bw * 0.35, y: H - PAD_B + 30, "text-anchor": "middle", text: d.sub,
        }));
      }
      svg.appendChild(Z.el("title", { text: d.label + ": " + d.value + (opts.unit || "") }));
    });
    host.appendChild(svg);
  }

  /* ---- tables ---------------------------------------------------------- */
  function bucketTable() {
    const c = DOC.cuts[cut] || {};
    Z.table(Z.q("tp-buckets"), {
      rows: c.time_to_close || [],
      empty: "No rows.",
      rowClass: (r) => (r.n_observations === 0 ? "row-muted" : ""),
      columns: [
        { key: "time_to_close", label: "Time to close", mono: true },
        { key: "n_observations", label: "Obs", num: true, render: int },
        { key: "n_markets", label: "Markets", num: true, render: int },
        { key: "n_pairs", label: "Pairs", num: true, render: int },
        { key: "median_spread_c", label: "Median spread", num: true, render: cents },
        { key: "spread_p25_c", label: "Spread p25", num: true, render: cents },
        { key: "spread_p75_c", label: "Spread p75", num: true, render: cents },
        { key: "median_extremity_c", label: "|mid−50|", num: true, render: cents },
        { key: "median_abs_delta_c", label: "Median |Δ|", num: true, render: (v) => cents(v) },
        { key: "median_rate_c_per_hour", label: "¢/hour", num: true, render: (v) => num(v, 2) },
        { key: "jump_rate", label: "Jump ≥10¢", num: true, render: (v) => (v === null ? "—" : Z.fmt.pct(v, 1)) },
        { key: "jump_rate_short_gap", label: "Jump (≤65 min gap)", num: true, render: (v) => (v === null ? "—" : Z.fmt.pct(v, 1)) },
        { key: "degenerate_book_share", label: "Degenerate book", num: true, render: (v) => (v === null ? "—" : Z.fmt.pct(v, 1)) },
        { key: "median_yes_ask_size", label: "Median size*", num: true, render: num },
        { key: "top_topics", label: "Dominant topics", render: (r) =>
            (r.top_topics || []).map((t) => t.topic + " (" + t.n_observations + ")").join(", ") || "—" },
      ],
    });
    barChart(Z.q("tp-bucket-chart"),
      (c.time_to_close || []).map((b) => ({
        label: b.time_to_close, value: b.median_spread_c,
        sub: b.degenerate_book_share === null ? "" : Math.round(b.degenerate_book_share * 100) + "% deg.",
      })),
      { label: "median spread by time-to-close band", unit: "¢", decimals: 0 });
  }

  function corrTable() {
    Z.table(Z.q("tp-correlations"), {
      rows: DOC.correlations || [],
      empty: "No relationships computed.",
      rowClass: (r) => (String(r.relationship).indexOf("sensitivity") >= 0 || r.unit === "capture_wave" ? "row-ok" : ""),
      columns: [
        { key: "relationship", label: "Relationship" },
        { key: "unit", label: "Unit", mono: true },
        { key: "rho", label: "Spearman ρ", num: true, render: (r) => num(r.rho, 4) },
        { key: "n", label: "n", num: true, render: int },
        { key: "p_two_sided", label: "p (two-sided)", num: true, render: pval },
        { key: "significant_at_0.05", label: "p < 0.05", render: (r) =>
            r.p_two_sided === null || r.p_two_sided === undefined ? "—" :
              Z.badge(r["significant_at_0.05"] ? "VERIFIED" : "FLAGGED",
                r["significant_at_0.05"] ? "yes" : "no") },
      ],
    });
  }

  function confoundBlock() {
    const host = Z.q("tp-confounds");
    if (!host) return;
    host.textContent = "";
    const cf = DOC.confounds_and_robustness || {};
    const card = Z.el("div", { class: "card" });
    card.appendChild(Z.el("p", { class: "prose", text: cf.why || "" }));
    const ul = Z.el("ul", { class: "check-list" });
    (cf.reading || []).forEach((t) => ul.appendChild(Z.el("li", { text: t })));
    card.appendChild(ul);
    host.appendChild(card);
    Z.table(host, {
      rows: [
        { k: "Observations within 60 min of close", v: int(cf.observations_within_60min_of_close) },
        { k: "…share that is NOT NBA/NFL/NCAA", v: cf.within_60min_non_sports_share === null ? "—" : Z.fmt.pct(cf.within_60min_non_sports_share, 1) },
        { k: "…share with a degenerate book (≥ 95¢)", v: cf.within_60min_degenerate_book_share === null ? "—" : Z.fmt.pct(cf.within_60min_degenerate_book_share, 1) },
        { k: "Sports-cut observations", v: int(cf.sports_cut_observations) },
        { k: "Sports-cut observations inside 24 h of close", v: int(cf.sports_cut_observations_within_24h_of_close) },
        { k: "Sports-cut band counts", v: JSON.stringify(cf.sports_cut_buckets || {}) },
      ],
      columns: [{ key: "k", label: "Computed fact" }, { key: "v", label: "Value", num: true }],
    });
  }

  function hourBlocks() {
    const rows = DOC.time_of_day_utc || [];
    Z.table(Z.q("tp-hours"), {
      rows: rows,
      empty: "No rows.",
      rowClass: (r) => (r.n_observations === 0 ? "row-muted" : ""),
      columns: [
        { key: "hour_utc", label: "Hour (UTC)", mono: true, render: (r) => String(r.hour_utc).padStart(2, "0") + ":00" },
        { key: "n_observations", label: "Obs", num: true, render: int },
        { key: "n_with_book", label: "With book", num: true, render: int },
        { key: "median_spread_c", label: "Median spread", num: true, render: cents },
        { key: "n_pairs", label: "Pairs", num: true, render: int },
        { key: "jump_rate", label: "Jump ≥10¢", num: true, render: (v) => (v === null ? "—" : Z.fmt.pct(v, 1)) },
        { key: "median_rate_c_per_hour", label: "¢/hour", num: true, render: (v) => num(v, 2) },
      ],
    });
    barChart(Z.q("tp-hour-chart"),
      rows.map((h) => ({ label: String(h.hour_utc), value: h.median_spread_c })),
      { label: "median spread by hour UTC", unit: "¢", decimals: 0, empty: "No spread values." });
  }

  function convergenceBlocks() {
    const cv = DOC.convergence_and_calibration || {};
    Z.stats(Z.q("tp-conv-stats"), [
      { label: "Markets scored", value: int(cv.n_eligible), sub: "of " + int(cv.n_resolved_markets_in_input) + " resolved in input" },
      { label: "Brier — last observation", value: num(cv.brier_last_observation, 4), sub: "lower is better" },
      { label: "Brier — first observation", value: num(cv.brier_first_observation, 4), sub: "same markets" },
      { label: "Brier — constant base rate", value: num(cv.brier_constant_base_rate, 4),
        sub: cv.brier_skill_last_vs_constant === null ? "benchmark" : "skill " + num(cv.brier_skill_last_vs_constant, 3) },
    ]);
    Z.table(Z.q("tp-calibration"), {
      rows: cv.calibration_last_observation || [],
      empty: "No scored markets.",
      columns: [
        { key: "price_band", label: "Price band", mono: true },
        { key: "n", label: "n", num: true },
        { key: "mean_price", label: "Mean price", num: true, render: (v) => num(v, 3) },
        { key: "win_rate", label: "Realized win rate", num: true, render: (v) => num(v, 3) },
        { key: "brier", label: "Brier", num: true, render: (v) => num(v, 4) },
      ],
    });
    Z.table(Z.q("tp-gap"), {
      rows: cv.brier_by_last_obs_gap || [],
      empty: "No scored markets.",
      columns: [
        { key: "last_obs_to_close", label: "Last obs to close", mono: true },
        { key: "n", label: "n", num: true },
        { key: "mean_price", label: "Mean price", num: true, render: (v) => num(v, 3) },
        { key: "win_rate", label: "Win rate", num: true, render: (v) => num(v, 3) },
        { key: "brier", label: "Brier", num: true, render: (v) => num(v, 4) },
      ],
    });
  }

  function topicTable() {
    Z.table(Z.q("tp-topics"), {
      rows: DOC.topics || [],
      empty: "No topics.",
      columns: [
        { key: "topic", label: "Topic", mono: true },
        { key: "league_hint", label: "League hint" },
        { key: "n_observations", label: "Obs", num: true, render: int },
        { key: "n_markets", label: "Markets", num: true, render: int },
        { key: "median_spread_c", label: "Median spread", num: true, render: cents },
        { key: "example_title", label: "Example market title (source text)" },
      ],
    });
  }

  function methodBlock() {
    const host = Z.q("tp-method");
    if (!host) return;
    host.textContent = "";
    const m = DOC.method || {};
    const card = Z.el("div", { class: "card" });
    const dl = Z.el("dl", { class: "kv" });
    const add = (k, v) => {
      dl.appendChild(Z.el("dt", { text: k }));
      dl.appendChild(Z.el("dd", { text: v }));
    };
    add("Question", m.question || "");
    Object.entries(m.definitions || {}).forEach(([k, v]) => add(k, v));
    const ba = m.bucket_assignment || {};
    add("Bands", (ba.edges_min || []).join(" · "));
    add("Band choice", ba.chosen || "");
    add("Pair band rule", ba.pairs || "");
    add("Sports cut rule", (m.cuts || {}).nba_nfl_ncaa || "");
    add("Sensitivity rows", Object.entries(m.sensitivity || {}).map(([k, v]) =>
      k + ": " + (Array.isArray(v) ? v.join("; ") : v)).join(" | "));
    add("Independence caveat", m.independence_caveat || "");
    (m.caveats || []).forEach((c, i) => add("Caveat " + (i + 1), c));
    card.appendChild(dl);
    host.appendChild(card);
  }

  function sourceBlock() {
    const host = Z.q("tp-sources");
    if (!host) return;
    host.textContent = "";
    const rows = (DOC.sources || []).map((s) => ({
      label: s.label, url: s.url,
      fetched: s.fetched_this_session ? "fetched this session" : "reference link — not fetched this session",
    }));
    const inputs = Object.values(DOC.inputs || {}).map((i) => ({
      label: i.path + " (sha256 " + String(i.sha256).slice(0, 16) + "…)",
      url: i.captured_from, fetched: "committed input file — read locally",
    }));
    Z.table(host, {
      rows: rows.concat(inputs),
      empty: "No sources.",
      columns: [
        { key: "label", label: "Source" },
        { key: "fetched", label: "Status" },
        { key: "url", label: "URL", render: (r) => Z.link(r.url, r.url) },
      ],
    });
  }

  function limitationBlock() {
    const host = Z.q("tp-limitations");
    if (!host) return;
    host.textContent = "";
    const ul = Z.el("ul", { class: "check-list" });
    (DOC.limitations || []).forEach((t) => ul.appendChild(Z.el("li", { text: t })));
    host.appendChild(ul);
    const p = Z.el("p", { class: "small" });
    p.textContent = "Liquidity field: liquidity_field_verified = " +
      String((DOC.coverage || {}).liquidity_field_verified) +
      " — top-of-book depth is NOT reconstructible from this feed; size values are shown only as recorded.";
    host.appendChild(p);
  }

  function bannerAndStats() {
    const cov = DOC.coverage || {};
    const cv = DOC.convergence_and_calibration || {};
    Z.banner(Z.q("tp-banner"), {
      tone: "sim",
      title: "RECORDED-OBSERVATION — " + int(cov.observations) + " recorded observations · " +
             int(cov.capture_waves) + " capture waves · " + int(cov.distinct_markets) + " markets",
      text: DOC.note,
      items: [
        "Inputs: " + (DOC.inputs || {}).ticks?.path + " and " + (DOC.inputs || {}).resolutions?.path +
          " (SHA-256 published in Sources).",
        "Scored against official results: " + int(cv.n_eligible) + " of " +
          int(cv.n_resolved_markets_in_input) + " resolved markets; skip reasons: " +
          JSON.stringify(cv.skip_reasons || {}),
        "Median gap between capture waves: " + num(cov.median_wave_gap_min, 1) +
          " min (max " + num(cov.max_wave_gap_min, 1) + " min) — movement between waves is invisible here.",
      ],
    });
    Z.stats(Z.q("tp-stats"), [
      { label: "Observations", value: int(cov.observations), sub: int(cov.distinct_markets) + " distinct markets" },
      { label: "Capture waves", value: int(cov.capture_waves), sub: int(cov.markets_observed_once) + " markets seen once" },
      { label: "Consecutive pairs", value: int(cov.consecutive_pairs), sub: int(cov.pairs_gap_le_65min) + " within 65 min" },
      { label: "Resolved & scored", value: int(cv.n_eligible), sub: "of " + int(cv.n_resolved_markets_in_input) + " in input" },
    ]);
  }

  function bindCutButtons() {
    document.querySelectorAll(".tp-cut button").forEach((btn) => {
      btn.addEventListener("click", () => {
        cut = btn.getAttribute("data-cut");
        document.querySelectorAll(".tp-cut button").forEach((b) =>
          b.setAttribute("aria-pressed", String(b === btn)));
        bucketTable();
      });
    });
  }

  (async function init() {
    try {
      DOC = await Z.data("time_price_robustness.json");
      bannerAndStats();
      bucketTable();
      corrTable();
      confoundBlock();
      hourBlocks();
      convergenceBlocks();
      topicTable();
      methodBlock();
      sourceBlock();
      limitationBlock();
      bindCutButtons();
    } catch (err) {
      Z.fail(Z.q("tp-banner"), err);
    }
  })();
})();
