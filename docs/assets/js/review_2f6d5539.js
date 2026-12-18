/* Session 2f6d5539 standalone RECORDED-REPLAY review.
   Reads only the session-scoped docs payload. No orders, credentials, connected
   apps, third-party browser calls, shared-feed writes, or inferred missing values. */
(function () {
  "use strict";

  const REPO = "https://github.com/itchywonton558-del/Zencoryx3";
  const EXPECTED = {
    sourceReport: "data/review/2f6d5539/report.json",
    sourceSha256: "b9bd4584bac63ebfcfa3a6e6242e3a6d289306a5f1a7a33acbf70544c9573407",
    resultsCommit: "b6a66b3511b5f1649ddd98430ef2e7acd393ea0e",
    replayCommit: "7cf678a0330725d19e62b9fb2154a2308f6b72f2",
    auditSha256: "294eb9e1967ac0da6f504d6069d70ef9ae374b3719b16a6b1e0b804342138593",
  };
  const state = { doc: null };

  function el(id) { return document.getElementById(id); }
  function text(value) { return document.createTextNode(value == null ? "—" : String(value)); }
  function fmtCents(value, signed) {
    if (value === null || value === undefined || value === "" || !Number.isFinite(Number(value))) return "—";
    const n = Number(value);
    return (signed && n > 0 ? "+" : "") + n.toFixed(2) + "¢";
  }
  function fmtNum(value, digits) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
    return Number(value).toFixed(digits === undefined ? 2 : digits);
  }
  function githubUrl(path, commit) {
    if (typeof path !== "string" || !path || path.startsWith("/") || path.split("/").includes("..")) return null;
    if (typeof commit !== "string" || !/^[0-9a-f]{40}$/i.test(commit)) return null;
    return REPO + "/blob/" + commit + "/" + path.split("/").map(encodeURIComponent).join("/");
  }
  function isHttps(url) {
    if (typeof url !== "string" || !url) return false;
    try { return new URL(url).protocol === "https:"; } catch (err) { return false; }
  }
  function webLink(url, label) {
    if (typeof url !== "string" || !url) return Z.el("span", { class: "badge unverified", text: "source missing" });
    return isHttps(url) ? Z.link(url, label || "source") :
      Z.el("span", { class: "badge unverified", text: "invalid source link" });
  }
  function commitLink(path, commit, label) {
    const url = githubUrl(path, commit);
    return url ? Z.link(url, label || "source") :
      Z.el("span", { class: "badge unverified", text: "commit unavailable" });
  }
  function statusBadge(status) {
    if (status === "pass") return Z.badge("VERIFIED", "pass");
    if (status === "fail") return Z.badge("FLAGGED", "fail");
    return Z.badge("UNVERIFIED", status || "not_evaluable");
  }
  function shortHash(value) {
    return typeof value === "string" && value.length === 64 ? value.slice(0, 12) + "…" : "—";
  }
  function selectTrades(trades, strategy, filter) {
    return (trades || []).filter((trade) => {
      if (strategy && strategy !== "all" && trade.strategy_id !== strategy) return false;
      if (!filter || filter === "all") return true;
      if (filter === "graded") return trade.graded === true;
      if (filter === "open") return trade.graded !== true;
      return trade.fill_quality === filter;
    });
  }
  function payloadProblems(doc) {
    if (!doc || typeof doc !== "object") return ["payload missing"];
    const problems = [];
    const pre = doc.preflight || {}, lineage = doc.page_payload || {};
    const totals = doc.totals || {}, audit = lineage.independent_audit || {};
    const strategies = Array.isArray(doc.strategies) ? doc.strategies : [];
    const trades = Array.isArray(doc.trades) ? doc.trades : [];
    const hash = (value) => /^[0-9a-f]{64}$/i.test(value || "");
    if (doc.schema !== "research_2f6d5539/1") problems.push("unexpected report schema");
    if (doc.data_class !== "RECORDED-REPLAY") problems.push("report is not RECORDED-REPLAY");
    if (doc.mode !== "SIMULATED") problems.push("published envelope is not explicitly SIMULATED");
    if (pre.specs_and_inputs_verified !== true || pre.pinned_paths_clean !== true) problems.push("hash/clean-path preflight is not attested");
    if (pre.git_head !== EXPECTED.replayCommit) problems.push("unexpected replay code commit");
    if (lineage.schema !== "research_2f6d5539/page-payload/v1") problems.push("page lineage is missing");
    if (lineage.source_report !== EXPECTED.sourceReport || lineage.source_report_sha256 !== EXPECTED.sourceSha256) problems.push("source report identity mismatch");
    if (lineage.results_commit !== EXPECTED.resultsCommit || lineage.replay_code_commit !== EXPECTED.replayCommit) problems.push("page commit lineage mismatch");
    if (lineage.projection_surface !== "research only; no pick projection" || lineage.bet_surface !== "gated; no supported bets" || lineage.shared_index_or_navigation_modified !== false) problems.push("page surface scope mismatch");
    if (totals.combined_portfolio_pnl !== null) problems.push("alternative strategies must not have combined portfolio PnL");
    if (totals.promising !== 0 || totals.robust !== 0) problems.push("this frozen review must not promote a strategy");
    if (audit.ok !== true || !Array.isArray(audit.errors) || audit.errors.length || audit.open_pnl_null !== true || audit.all_total_costs_centicent_aligned !== true) problems.push("independent accounting audit did not pass");
    if (audit.sha256 !== EXPECTED.auditSha256 || audit.trade_rows !== trades.length) problems.push("independent audit identity/count mismatch");
    if (!doc.coverage || !doc.coverage.eligible) problems.push("eligible coverage is missing");
    strategies.forEach((strategy) => {
      const id = strategy.id || "unknown";
      const own = trades.filter((trade) => trade.strategy_id === id);
      const ownGraded = own.filter((trade) => trade.graded === true).length;
      const stats = strategy.stats || {}, promotion = strategy.promotion || {};
      if (!hash(strategy.spec_sha256)) problems.push(id + ": invalid spec hash");
      if (!strategy.gates || !strategy.promotion) problems.push(id + ": gates/promotion missing");
      if (promotion.promising !== false || promotion.robust !== false || promotion.not_evaluable_counts_as_pass !== false) problems.push(id + ": invalid promotion state");
      if (own.length !== strategy.n_trades || ownGraded !== strategy.n_graded || own.length - ownGraded !== strategy.n_open) problems.push(id + ": trade counts do not reconcile");
      if (stats.filled_simulated_trades !== strategy.n_trades || stats.graded !== strategy.n_graded || stats.open !== strategy.n_open || stats.skips !== strategy.n_skips) problems.push(id + ": stats do not reconcile");
      if (stats.qualifying_signals !== strategy.n_trades + strategy.n_skips || stats.provenance_errors !== 0) problems.push(id + ": signal/skip/provenance accounting mismatch");
      const auditNet = audit.independent_net_pnl_cents && audit.independent_net_pnl_cents[id];
      if (typeof auditNet !== "string" || Math.abs(Number(auditNet) - Number(strategy.net_pnl_cents)) > 0.000001) problems.push(id + ": independent net PnL mismatch");
    });
    trades.forEach((trade, index) => {
      const prefix = "trade " + index + " (" + (trade.ticker || "unknown") + ")";
      const provenance = trade.provenance || {};
      if (!trade.strategy_id || !trade.ticker || !trade.entry_ts || trade.entry_source !== "snapshot_30m") problems.push(prefix + ": identity/timestamp/source missing");
      if (!isHttps(provenance.market_url) || !hash(provenance.input_sha256) || !hash(trade.resolution_input_sha256)) problems.push(prefix + ": raw/resolution lineage missing");
      if (!isHttps(trade.fee_schedule_source) || !hash(trade.fee_schedule_sha256)) problems.push(prefix + ": fee lineage missing");
      if (typeof trade.graded !== "boolean") problems.push(prefix + ": graded flag is not boolean");
      if (!["liquidity_checked", "liquidity_unverified"].includes(trade.fill_quality)) problems.push(prefix + ": invalid fill quality");
      if (trade.fill_quality === "liquidity_checked" && (!(Number(trade.size_at_ask) >= 1) || trade.size_at_ask === null)) problems.push(prefix + ": checked size is invalid");
      if (trade.fill_quality === "liquidity_unverified" && trade.size_at_ask !== null) problems.push(prefix + ": unverified fill has displayed size");
      if (typeof trade.entry_price_exact_cents !== "string" || typeof trade.fee_exact_cents !== "string" || typeof trade.total_cost_exact_cents !== "string") problems.push(prefix + ": exact-decimal cost lineage missing");
      if (trade.graded === true) {
        if (trade.state !== "settled" || !["yes", "no"].includes(trade.result) || typeof trade.settlement_win !== "boolean" || trade.pnl_cents === null || typeof trade.pnl_exact_cents !== "string" || !isHttps(trade.settlement_source) || !hash(trade.settlement_input_sha256)) problems.push(prefix + ": graded row lacks valid settlement/PnL evidence");
      } else if (trade.state !== "open" || trade.result !== null || trade.settlement_win !== null || trade.pnl_cents !== null || trade.pnl_exact_cents !== null) {
        problems.push(prefix + ": open row has non-null outcome/PnL");
      }
    });
    const graded = trades.filter((trade) => trade.graded === true).length;
    const open = trades.filter((trade) => trade.graded === false).length;
    const skips = strategies.reduce((sum, row) => sum + Number(row.n_skips || 0), 0);
    if (trades.length !== totals.simulated_fills || trades.length !== doc.trades_total || doc.trades_truncated !== false) problems.push("simulated-fill total/truncation does not reconcile");
    if (graded !== totals.graded || open !== totals.open) problems.push("graded/open totals do not reconcile");
    if (skips !== totals.skips || skips !== doc.skips_total) problems.push("skip total does not reconcile");
    return problems;
  }

  function renderHeader() {
    const doc = state.doc, totals = doc.totals, pre = doc.preflight;
    Z.banner(el("review-banner"), {
      tone: "sim",
      title: "RECORDED-REPLAY · Kalshi demo · simulated fills · no supported bets",
      text: doc.note,
      items: [
        "Frozen lockfile revision " + pre.lockfile_revision + " · replay code " + pre.git_head.slice(0, 12) + "…",
        "Independent Decimal audit: " + (doc.page_payload.independent_audit.ok ? "PASS" : "FLAGGED") +
          " · " + doc.page_payload.independent_audit.trade_rows + " trade rows",
        "Generated " + Z.fmt.ts(doc.generated_at) + " · alternative PnL is not additive",
      ],
    });
    Z.stats(el("review-stats"), [
      { label: "Simulated fills", value: Z.fmt.int(totals.simulated_fills), sub: totals.strategies + " alternative strategies", tone: "sim" },
      { label: "Graded", value: Z.fmt.int(totals.graded), sub: doc.strategies.map((s) => s.n_graded + " " + s.id.split("_")[1]).join(" · ") },
      { label: "Open / null PnL", value: Z.fmt.int(totals.open), sub: "excluded from ROI and staked totals", tone: "warn" },
      { label: "Promising / robust", value: totals.promising + " / " + totals.robust, sub: "no strategy promoted", tone: totals.robust ? "ok" : "bad" },
    ]);
    el("review-portfolio-note").textContent = doc.totals.combined_portfolio_note +
      " Source report SHA-256 " + doc.page_payload.source_report_sha256 + ".";
  }

  function renderStrategies() {
    const doc = state.doc;
    Z.table(el("review-strategies"), {
      rows: doc.strategies || [],
      rowClass: (row) => row.promotion.robust ? "row-ok" : (Number(row.net_pnl_cents) < 0 ? "row-bad" : "row-warn"),
      columns: [
        { key: "id", label: "Frozen alternative", mono: true, render: (row) => Z.el("div", {}, [
          Z.el("div", { text: row.id }),
          commitLink("research_2f6d5539/specs/" + row.id + ".json", doc.preflight.git_head, "spec @ " + doc.preflight.git_head.slice(0, 7)),
          Z.el("span", { class: "sub mono", text: "sha256 " + shortHash(row.spec_sha256), title: row.spec_sha256 }),
        ]) },
        { key: "n_graded", label: "Graded", num: true },
        { key: "n_open", label: "Open", num: true },
        { key: "net_pnl_cents", label: "Net PnL", num: true, render: (row) => fmtCents(row.net_pnl_cents, true) },
        { key: "roi_on_total_cost", label: "ROI on cost", num: true, render: (row) => Z.fmt.pct(row.roi_on_total_cost, 2) },
        { key: "fees_cents", label: "Fees", num: true, render: (row) => fmtCents(row.fees_cents) },
        { key: "bootstrap", label: "Cluster 95% LB", num: true, render: (row) => fmtCents(row.bootstrap.lower_95, true) },
        { key: "promotion", label: "Verdict", render: (row) => Z.el("div", {}, [
          Z.badge("GATED", row.promotion.robust ? "robust" : row.promotion.promising ? "promising" : "not promoted"),
          Z.el("span", { class: "sub", text: "G1 " + row.gates.G1_sample.status + " · G8 " + row.gates.G8_concentration.status }),
        ]) },
      ],
    });

    const gateRows = [];
    (doc.strategies || []).forEach((strategy) => {
      Object.entries(strategy.gates || {}).forEach(([name, gate]) => {
        if (name === "promotion") return;
        gateRows.push({ strategy: strategy.id, gate: name, status: gate.status, detail: gate.detail });
      });
    });
    Z.table(el("review-gates"), {
      rows: gateRows,
      rowClass: (row) => row.status === "pass" ? "row-ok" : row.status === "fail" ? "row-bad" : "row-warn",
      columns: [
        { key: "strategy", label: "Strategy", mono: true },
        { key: "gate", label: "Gate", mono: true },
        { key: "status", label: "Status", render: (row) => statusBadge(row.status) },
        { key: "detail", label: "Frozen-rule result" },
      ],
    });
  }

  function renderAccounting() {
    const doc = state.doc;
    const rows = (doc.strategies || []).map((strategy) => {
      const stats = strategy.stats;
      return {
        id: strategy.id,
        scanned: stats.markets_scanned + " / " + stats.markets_excluded,
        signals: stats.qualifying_signals,
        fills: stats.filled_simulated_trades,
        graded: strategy.n_graded,
        open: strategy.n_open,
        skips: strategy.n_skips,
        reasons: Object.entries(stats.skip_reasons || {}).map(([reason, count]) => reason + "=" + count).join(", "),
        errors: stats.provenance_errors,
      };
    });
    Z.table(el("review-accounting"), {
      rows: rows,
      columns: [
        { key: "id", label: "Strategy", mono: true },
        { key: "scanned", label: "Scanned / excluded", num: true },
        { key: "signals", label: "Signals", num: true },
        { key: "fills", label: "Fills", num: true },
        { key: "graded", label: "Graded", num: true },
        { key: "open", label: "Open", num: true },
        { key: "skips", label: "Skips", num: true },
        { key: "reasons", label: "Skip reasons" },
        { key: "errors", label: "Provenance errors", num: true },
      ],
    });
    const note = el("review-skips-note");
    note.textContent = "";
    note.appendChild(text("Inline skip sample: " + doc.skips.length + " of " + doc.skips_total +
      (doc.skips_truncated ? " (truncated)" : " (complete)") + ". "));
    note.appendChild(commitLink(doc.artifacts.full_skips, doc.page_payload.results_commit, "Open full skips JSONL"));
    note.appendChild(text(". Skips are not fills and contribute no PnL."));
  }

  function renderRobustness() {
    const doc = state.doc;
    const correlations = (doc.correlations || []).map((row) => ({
      a: row.a, b: row.b,
      common: row.per_ticker.common, pearson: row.per_ticker.pearson,
      dayCommon: row.per_utc_entry_day.common, dayPearson: row.per_utc_entry_day.pearson,
      reason: row.per_ticker.reason || row.per_utc_entry_day.reason,
    }));
    Z.table(el("review-correlations"), {
      rows: correlations,
      empty: "No strategy pairs",
      columns: [
        { key: "a", label: "A", mono: true }, { key: "b", label: "B", mono: true },
        { key: "common", label: "Common tickers", num: true },
        { key: "pearson", label: "Per-ticker r", num: true, render: (row) => Z.fmt.num(row.pearson, 6) },
        { key: "dayCommon", label: "Common UTC days", num: true },
        { key: "dayPearson", label: "UTC-day r", num: true, render: (row) => Z.fmt.num(row.dayPearson, 6) },
        { key: "reason", label: "Limitation" },
      ],
    });
    const host = el("review-robustness");
    host.textContent = "";
    (doc.strategies || []).forEach((strategy) => {
      const b = strategy.bootstrap, split = strategy.chronological_split, c = strategy.concentration;
      const card = Z.el("article", { class: "card" });
      card.appendChild(Z.el("h3", { class: "mono", text: strategy.id }));
      const dl = Z.el("dl", { class: "kv" });
      const pairs = [
        ["Event clusters", b.n_clusters + " / " + b.n_trades + " graded"],
        ["Bootstrap", Number(b.resamples).toLocaleString() + " resamples · seed " + b.seed],
        ["One-sided 95% LB", fmtCents(b.lower_95, true)],
        ["Bonferroni LB", fmtCents(b.bonferroni_lb, true) + " · k=" + b.bonferroni_k],
        ["Chronological halves", split.first_half_n + " / " + split.second_half_n + " trades; PnL " + fmtCents(split.first_half_pnl, true) + " / " + fmtCents(split.second_half_pnl, true) + " (min " + split.min_half + " each)"],
        ["Topics", c.topics + " · top share " + (c.top_topic_share === null ? "—" : Z.fmt.pct(c.top_topic_share, 1))],
        ["Net without best trade", fmtCents(c.net_without_best_trade_cents, true)],
        ["Displayed / unverified", strategy.gates.G2_liquidity.displayed_depth + " / " + strategy.gates.G2_liquidity.liquidity_unverified],
      ];
      pairs.forEach(([key, value]) => {
        dl.appendChild(Z.el("dt", { text: key })); dl.appendChild(Z.el("dd", { text: value }));
      });
      card.appendChild(dl);
      host.appendChild(card);
    });
  }

  function renderBetSurface() {
    const totals = state.doc.totals;
    Z.banner(el("review-bet-banner"), {
      tone: "blocked",
      title: "GATED — " + totals.promising + " promising / " + totals.robust + " robust · 0 supported bets",
      text: "A positive small-sample replay is not bet approval. Sample, liquidity, chronological and concentration requirements remain unmet; no current offered price or parlay was verified.",
    });
    Z.table(el("review-bets"), {
      rows: [], empty: "No supported bets. No pick, offered-price edge, or 9-of-10 parlay is published from this study.",
      columns: [
        { key: "market", label: "Market" }, { key: "research", label: "Research" },
        { key: "offer", label: "Offered price" }, { key: "edge", label: "Verified edge" },
        { key: "status", label: "Status" },
      ],
    });
    const reward = state.doc.reward_program || {};
    const note = el("review-reward-note");
    note.textContent = "";
    note.appendChild(Z.badge(reward.verified ? "VERIFIED" : "UNVERIFIED", "reward program"));
    note.appendChild(text(" " + (reward.note || "Reward terms unavailable") + " Leaderboard ranks are research only."));
  }

  function renderMethodology() {
    const doc = state.doc;
    const host = el("review-methodology");
    host.textContent = "";
    (doc.strategies || []).forEach((strategy) => {
      const card = Z.el("article", { class: "card" });
      card.appendChild(Z.el("h3", { class: "mono", text: strategy.id }));
      card.appendChild(Z.el("p", { class: "small", text: strategy.signal.text }));
      card.appendChild(Z.el("h4", { text: "Settlement-only grading" }));
      card.appendChild(Z.el("p", { class: "small", text: strategy.settlement_rule }));
      card.appendChild(commitLink("research_2f6d5539/specs/" + strategy.id + ".json", doc.preflight.git_head, "Frozen spec @ " + doc.preflight.git_head.slice(0, 7)));
      host.appendChild(card);
    });

    const fee = doc.fee_evidence, schedule = fee.schedule;
    const card = el("review-fee-method");
    card.textContent = "";
    card.appendChild(Z.el("h3", { text: "Fee evidence and fail-closed policy", style: "margin-top:0" }));
    card.appendChild(Z.badge("FLAGGED", fee.data_class + " · not a historical invoice"));
    card.appendChild(Z.el("p", { class: "small", text: fee.transcription_note }));
    const dl = Z.el("dl", { class: "kv" });
    [
      ["Official schedule effective / updated", schedule.last_updated_and_effective],
      ["Evidence retrieved", Z.fmt.ts(fee.retrieved_at)],
      ["Raw taker fee (dollars)", schedule.raw_fee_formula_dollars],
      ["Position cost (dollars)", schedule.position_cost_formula_dollars],
      ["Rounded total (dollars)", schedule.rounded_total_formula_dollars],
      ["Fee rounding", schedule.rounding],
      ["Settlement fee", schedule.settlement_fee_dollars + " dollars"],
      ["Official table check", schedule.general_table_check],
    ].forEach(([key, value]) => {
      dl.appendChild(Z.el("dt", { text: key }));
      dl.appendChild(Z.el("dd", { class: key.includes("formula") || key.includes("fee (") ? "mono" : "", text: value }));
    });
    card.appendChild(dl);
    const links = Z.el("p", { class: "small" });
    links.appendChild(webLink(schedule.url, "Official fee schedule"));
    links.appendChild(text(" · "));
    links.appendChild(webLink(fee.series_fee_changes.source_url, "Returned series fee changes"));
    links.appendChild(text(" · "));
    links.appendChild(webLink(fee.event_fee_changes.source_url, "Returned event fee changes"));
    const feeInput = (doc.inputs || []).find((row) => row.role === "fee_schedule");
    if (feeInput) {
      links.appendChild(text(" · "));
      links.appendChild(commitLink(feeInput.path, (doc.preflight.input_source_commits || {})[feeInput.path], "Pinned transcription"));
    }
    card.appendChild(links);
    card.appendChild(Z.el("p", { class: "small", text:
      "Returned series-history records: " + fee.series_fee_changes.response_record_count +
      "; eligible-series overlaps: " + fee.series_fee_changes.eligible_series_with_changes.length +
      "; returned event overrides: " + fee.event_fee_changes.records.length +
      ". Empty or partial responses are not exhaustive historical proof." }));
    card.appendChild(Z.el("p", { class: "small muted", text: fee.policy }));
  }

  function renderCoverage() {
    const eligible = state.doc.coverage.eligible;
    const yes = eligible.yes_ask_size, no = eligible.no_ask_size;
    el("review-depth-summary").textContent =
      "Eligible raw rows " + eligible.rows.toLocaleString() + " · multi-point tickers " + eligible.multi_point_tickers.toLocaleString() +
      " · multi-point verified-final YES/NO " + eligible.multi_point_verified_final_yes_no +
      ". YES ask size positive/zero/missing: " + yes.positive + "/" + yes.zero + "/" + yes.missing +
      ". NO ask size positive/zero/missing: " + no.positive + "/" + no.zero + "/" + no.missing +
      ". Missing is not zero and not checked liquidity.";
    Z.table(el("review-coverage"), {
      rows: eligible.series || [],
      columns: [
        { key: "series_ticker", label: "Series", mono: true },
        { key: "title", label: "Official series title" },
        { key: "rows", label: "Rows", num: true },
        { key: "tickers", label: "Tickers", num: true },
        { key: "multi_point_tickers", label: "Multi-point", num: true },
        { key: "multi_point_verified_final_yes_no", label: "Multi + verified final", num: true },
        { key: "yes_ask_size", label: "YES size + / 0 / —", num: true, render: (row) => row.yes_ask_size.positive + " / " + row.yes_ask_size.zero + " / " + row.yes_ask_size.missing },
        { key: "no_ask_size", label: "NO size + / 0 / —", num: true, render: (row) => row.no_ask_size.positive + " / " + row.no_ask_size.zero + " / " + row.no_ask_size.missing },
        { key: "fee_source_url", label: "Fee evidence", render: (row) => webLink(row.fee_source_url, "official series") },
      ],
    });
  }

  function renderTradeFilters() {
    const select = el("review-trade-strategy");
    const ids = [...new Set((state.doc.trades || []).map((trade) => trade.strategy_id))].sort();
    select.textContent = "";
    select.appendChild(Z.el("option", { value: "all", text: "Both alternatives" }));
    ids.forEach((id) => select.appendChild(Z.el("option", { value: id, text: id })));
    select.addEventListener("change", renderTrades);
    el("review-trade-state").addEventListener("change", renderTrades);
  }

  function evidenceCell(trade) {
    const host = Z.el("div");
    host.appendChild(webLink(trade.provenance.market_url, "market"));
    host.appendChild(text(" · "));
    host.appendChild(webLink(trade.fee_schedule_source, "fee series"));
    if (trade.graded && trade.settlement_source) {
      host.appendChild(text(" · ")); host.appendChild(webLink(trade.settlement_source, "settlement"));
    }
    host.appendChild(Z.el("span", { class: "sub mono", text: "raw line " + trade.provenance.input_line + " · " + shortHash(trade.provenance.input_sha256) }));
    return host;
  }

  function renderTrades() {
    if (!state.doc) return;
    const strategy = el("review-trade-strategy").value;
    const filter = el("review-trade-state").value;
    const rows = selectTrades(state.doc.trades, strategy, filter);
    el("review-trade-count").textContent = rows.length + " of " + state.doc.trades_total + " fills";
    Z.table(el("review-trades"), {
      rows: rows,
      empty: "No fills match this filter",
      rowClass: (row) => row.graded ? (Number(row.pnl_cents) < 0 ? "row-bad" : "row-ok") : "row-warn",
      columns: [
        { key: "strategy_id", label: "Strategy", mono: true },
        { key: "title", label: "Market", render: (row) => Z.el("div", {}, [
          Z.el("div", { text: row.title || row.ticker }),
          Z.el("span", { class: "sub mono", text: row.ticker }),
        ]) },
        { key: "side", label: "Side", mono: true },
        { key: "entry_ts", label: "Entry UTC", mono: true, render: (row) => Z.fmt.ts(row.entry_ts) },
        { key: "entry_price_cents", label: "Ask", num: true, render: (row) => fmtCents(row.entry_price_cents) },
        { key: "fee_cents", label: "Fee", num: true, render: (row) => fmtCents(row.fee_cents) },
        { key: "fill_quality", label: "Size / quality", render: (row) => Z.el("div", {}, [
          Z.el("div", { text: fmtNum(row.size_at_ask) }),
          Z.el("span", { class: "sub", text: row.fill_quality }),
        ]) },
        { key: "state", label: "State / flags", render: (row) => Z.el("div", {}, [
          row.graded ? Z.badge("VERIFIED", "settled " + row.result + " · " + (row.settlement_win ? "win" : "loss")) : Z.badge("UNVERIFIED", row.state || "open"),
          Z.el("span", { class: "sub", text: (row.flags || []).join(", ") || "—" }),
        ]) },
        { key: "pnl_cents", label: "Net PnL", num: true, render: (row) => fmtCents(row.pnl_cents, true) },
        { key: "evidence", label: "Evidence", render: evidenceCell },
      ],
    });
    const note = el("review-trades-note");
    note.textContent = state.doc.trades_truncated ?
      "Published table is truncated; use the preserved full JSONL linked below." :
      "All " + state.doc.trades_total + " simulated fills are included in this payload; full JSONL is also preserved.";
  }

  function flagSource(flag) {
    const doc = state.doc;
    if (typeof flag.source === "string" && flag.source.startsWith("https://")) return webLink(flag.source, "official source");
    const commit = (doc.preflight.input_source_commits || {})[flag.source];
    return commitLink(flag.source, commit, "raw source @ " + String(commit || "").slice(0, 7));
  }

  function renderFlags() {
    const host = el("review-flags");
    host.textContent = "";
    (state.doc.flags || []).forEach((flag) => {
      const card = Z.el("article", { class: "card" });
      card.appendChild(Z.el("h3", { class: "mono", text: flag.id }));
      card.appendChild(Z.badge("FLAGGED", flag.status || "needs manual review"));
      card.appendChild(Z.el("p", { class: "small", text: flag.observation || "—" }));
      card.appendChild(Z.el("p", { class: "small muted", text: "Impact: " + (flag.impact || "—") }));
      const links = Z.el("p", { class: "small" });
      links.appendChild(flagSource(flag));
      if (flag.evidence_path) {
        links.appendChild(text(" · "));
        const commit = (state.doc.preflight.input_source_commits || {})[flag.evidence_path] || state.doc.page_payload.replay_code_commit;
        links.appendChild(commitLink(flag.evidence_path, commit, "pinned evidence"));
      }
      card.appendChild(links);
      host.appendChild(card);
    });
  }

  function renderProvenance() {
    const doc = state.doc;
    Z.table(el("review-inputs"), {
      rows: doc.inputs || [],
      columns: [
        { key: "role", label: "Role", mono: true },
        { key: "path", label: "Pinned path", mono: true },
        { key: "sha256", label: "SHA-256", mono: true, render: (row) => Z.el("span", { title: row.sha256, text: row.sha256 }) },
        { key: "commit", label: "Immutable source", render: (row) => {
          const commit = (doc.preflight.input_source_commits || {})[row.path];
          return commitLink(row.path, commit, String(commit || "unavailable").slice(0, 12));
        } },
      ],
    });
    const audit = doc.page_payload.independent_audit;
    const auditHost = el("review-audits");
    auditHost.textContent = "";
    const summary = Z.el("p", { class: "small" });
    summary.appendChild(Z.badge(audit.ok ? "VERIFIED" : "FLAGGED", audit.ok ? "independent audit pass" : "independent audit flagged"));
    summary.appendChild(text(" " + audit.trade_rows + " rows · errors " + audit.errors.length +
      " · all total costs centicent-aligned " + audit.all_total_costs_centicent_aligned +
      " · open PnL null " + audit.open_pnl_null));
    auditHost.appendChild(summary);
    const list = Z.el("ul", { class: "prose" });
    const commit = doc.page_payload.results_commit;
    [
      ["data/review/2f6d5539/report.json", "Run-2 report"],
      ["data/review/2f6d5539/trades.jsonl", "Full trades JSONL"],
      ["data/review/2f6d5539/skips.jsonl", "Full skips JSONL"],
      ["data/review/2f6d5539/provenance_errors.jsonl", "Provenance errors (empty)"],
      ["data/review/2f6d5539/audit/accounting_check.json", "Independent accounting check"],
      ["data/review/2f6d5539/audit/run1_manifest.json", "Preserved run-1 manifest"],
      ["data/review/2f6d5539/audit/run1_report.json", "Preserved run-1 report"],
      ["data/review/2f6d5539/audit/run2_manifest.json", "Run-2 comparison manifest"],
    ].forEach(([path, label]) => {
      const item = Z.el("li");
      item.appendChild(commitLink(path, commit, label + " @ " + commit.slice(0, 7)));
      list.appendChild(item);
    });
    auditHost.appendChild(list);
    const limitationHost = el("review-limitations");
    limitationHost.textContent = "";
    (doc.limitations || []).forEach((limitation) => limitationHost.appendChild(Z.el("li", { text: limitation })));
  }

  function renderQA() {
    const doc = state.doc;
    const momentum = doc.strategies.find((row) => row.id === "jump_momentum_next_quote_v1") || {};
    const fade = doc.strategies.find((row) => row.id === "jump_fade_next_quote_v1") || {};
    const correlation = (doc.correlations || [])[0] || {};
    const rows = [
      ["Is momentum profitable?", "Not established. Its recorded replay net is " + fmtCents(momentum.net_pnl_cents, true) + " on only " + momentum.n_graded + " graded trades; sample, liquidity and chronological gates do not pass, and concentration fails. This is not a promoted strategy or a bet."],
      ["What does fade show?", "Recorded replay net " + fmtCents(fade.net_pnl_cents, true) + " on " + fade.n_graded + " graded trades. Negative net and adverse-stress results fail; the small sample still limits broader inference."],
      ["Can the two PnL values be added?", "No. They are alternatives on overlapping markets, not a portfolio. Combined portfolio PnL is null. Per-ticker correlation is " + Z.fmt.num(correlation.per_ticker && correlation.per_ticker.pearson, 6) + " on " + (correlation.per_ticker && correlation.per_ticker.common) + " common tickers."],
      ["Are these real orders or a verified account?", "No. These are offline simulated fills over public demo snapshots. No credential, account, order endpoint, or real-money fill was used or verified."],
      ["Is liquidity fully verified?", "No. Displayed size is checked only where present and ≥1. NO ask size is missing on all " + doc.coverage.eligible.no_ask_size.missing.toLocaleString() + " eligible raw rows; affected fills are liquidity_unverified. Open and unverified rows never enter PnL totals."],
      ["Does verified-final coverage mean that many trades?", "No. " + doc.coverage.eligible.multi_point_verified_final_yes_no + " multi-point tickers have verified-final YES/NO coverage, but the frozen first-jump, next-quote, ask, size, and timing rules yield only " + doc.totals.graded + " graded fills across both alternatives."],
      ["Are NCAA football or every other market covered?", "No result is claimed for excluded markets. Single-snapshot-only series are ineligible; the pinned NCAA football rows have no eligible multi-point series. The explicit 29-series whitelist and per-series coverage are above."],
      ["Are DraftKings edges or 9-of-10 parlays verified?", "No. This replay did not collect or compare current DraftKings offers and did not price a parlay. The bet surface is therefore empty; no correlation or naive-product claim is invented."],
      ["Are jump causes known?", "No cause is inferred. Use the exact market/settlement links and the separate live console's labelled investigation links. An evidence link is not an explanation."],
      ["What still needs manual review?", "The official fee metadata is not an exchange-certified historical fee invoice, and sparse/asymmetric depth limits execution inference. Both are flagged above with source links. Connected apps were not written; GitHub and direct official/public reads were used for this session."],
    ];
    Z.table(el("review-qa"), {
      rows: rows.map(([question, answer]) => ({ question: question, answer: answer })),
      columns: [{ key: "question", label: "Question" }, { key: "answer", label: "Evidence-bounded answer" }],
    });
  }

  async function load() {
    try {
      const doc = await Z.data("review_2f6d5539.json");
      const problems = payloadProblems(doc);
      if (problems.length) throw new Error("Payload validation failed: " + problems.join("; "));
      state.doc = doc;
      renderHeader();
      renderStrategies();
      renderAccounting();
      renderRobustness();
      renderBetSurface();
      renderMethodology();
      renderCoverage();
      renderTradeFilters();
      renderTrades();
      renderFlags();
      renderProvenance();
      renderQA();
    } catch (err) {
      Z.fail(el("review-banner"), err);
      el("review-stats").textContent = "";
    }
  }

  window.Review2F = { fmtCents: fmtCents, githubUrl: githubUrl, selectTrades: selectTrades, payloadProblems: payloadProblems };
  load();
})();
