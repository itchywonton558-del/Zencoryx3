/* Zencoryx Signal Desk — static, evidence-gated GitHub Pages client. */
(() => {
  "use strict";

  const NAV = [
    ["overview", "Overview", "signal-desk.html"],
    ["events", "Live events", "signal-events.html"],
    ["projection", "Projection", "signal-projection.html"],
    ["betting", "Bet", "signal-betting.html"],
    ["strategies", "Strategies", "signal-strategies.html"],
    ["portfolio", "Portfolio", "signal-portfolio.html"],
    ["injuries", "Injuries", "signal-injuries.html"],
    ["research", "Research", "signal-research.html"],
    ["sources", "Sources", "signal-sources.html"],
    ["suggestions", "Suggestions", "signal-suggestions.html"],
    ["review", "Flagged for Review", "signal-review.html"],
  ];

  const appState = {
    sources: [],
    sourceById: new Map(),
    requirements: [],
    picks: [],
    strategies: [],
    liveEvents: [],
    markets: [],
    alerts: [],
    pollTimer: null,
    activeTicker: "",
    requestController: null,
  };

  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[char]));

  const dateText = (value) => {
    if (!value) return "Not available";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "Not available" : date.toLocaleString();
  };

  async function loadJson(path, fallback) {
    try {
      const response = await fetch(path, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return await response.json();
    } catch (error) {
      console.warn(`Could not load ${path}:`, error.message);
      return fallback;
    }
  }

  function sourceLink(id, label) {
    const source = appState.sourceById.get(id);
    if (!source || !source.url || !source.url.startsWith("https://")) {
      return `<span class="small-note">No official source link confirmed</span>`;
    }
    const text = label || source.label || "Official source link";
    return `<a href="${esc(source.url)}" target="_blank" rel="noopener noreferrer">${esc(text)} ↗</a>`;
  }

  function sourceLinks(ids) {
    return (ids || []).map((id) => {
      const source = appState.sourceById.get(id);
      return source ? sourceLink(id, source.label) : "";
    }).filter(Boolean).join("<br>");
  }

  function statusPill(text, kind = "muted") {
    return `<span class="pill ${esc(kind)}">${esc(text)}</span>`;
  }

  function pageHeading(kicker, title, description, meta = "") {
    return `<header class="page-heading">
      <div><p class="eyebrow">${esc(kicker)}</p><h1>${esc(title)}</h1><p class="lead">${esc(description)}</p></div>
      ${meta ? `<div class="heading-meta">${meta}</div>` : ""}
    </header>`;
  }

  function banner(title, body, kind = "warning") {
    const danger = kind === "danger" ? "danger" : kind === "success" ? "success" : "";
    const icon = kind === "danger" ? "!" : kind === "success" ? "✓" : "i";
    return `<section class="banner ${danger}" role="status"><div class="banner-icon" aria-hidden="true">${icon}</div><div><strong>${esc(title)}</strong><p>${body}</p></div></section>`;
  }

  function renderHeader(active) {
    const host = document.getElementById("site-header");
    if (!host) return;
    host.innerHTML = `<header class="site-header"><div class="header-inner">
      <a class="brand" href="./signal-desk.html" aria-label="Zencoryx Signal Desk home">
        <span class="brand-mark" aria-hidden="true">Zx</span>
        <span><span class="brand-name">Zencoryx</span><span class="brand-sub">Signal desk</span></span>
      </a>
      <nav class="main-nav" aria-label="Main navigation">${NAV.map(([key, title, href]) =>
        `<a href="./${href}"${key === active ? ' aria-current="page"' : ""}>${esc(title)}</a>`).join("")}</nav>
      <div class="header-status"><span class="status-dot"></span><span>Publication gated</span></div>
    </div></header>`;
  }

  function renderFooter() {
    const host = document.getElementById("site-footer");
    if (!host) return;
    host.innerHTML = `<footer class="footer"><div class="footer-inner">
      <span><strong>Zencoryx Signal Desk</strong> · evidence-gated research, not betting advice.</span>
      <span>No verified slate, picks, or trades are loaded.</span>
      <span><a href="./signal-review.html">Review limitations</a> · <a href="./docs/site-deployment.md">Deployment notes</a></span>
    </div></footer>`;
  }

  function statCard(label, value, note, kind = "") {
    return `<article class="metric-card ${kind}"><div class="metric-label">${esc(label)}</div><div class="metric-value">${esc(value)}</div><div class="metric-note">${esc(note)}</div></article>`;
  }

  function renderOverview() {
    const requirements = appState.requirements;
    const officialRecordCount = appState.picks.length;
    const content = `${pageHeading("OVERVIEW / RESEARCH MODE", "A calmer way to read the slate", "Separate verified market data, model projections, and bets. Nothing is promoted until its sources, price, and validation gates pass.", "Snapshot timestamp: <strong>None verified</strong>")}
      ${banner("No verified inputs — bet publishing is blocked", "This repository has no official schedule, result, injury, team-stat, player-log, DraftKings price, or Kalshi market snapshot. The dashboard deliberately shows no picks or performance figures.")}
      <section class="metrics-grid" aria-label="Current project status">
        ${statCard("Verified picks", String(officialRecordCount), "No picks loaded from verified inputs", "warning")}
        ${statCard("Live markets", "Not loaded", "Refresh the demo event page to attempt a read-only request")}
        ${statCard("Settled results", "Not loaded", "Official final-score feed is not connected")}
        ${statCard("Demo portfolio", "Not connected", "No account balance or orders were requested")}
      </section>
      <section class="grid-2">
        <article class="panel"><div class="panel-header"><div><p class="panel-kicker">Today's slate</p><h2>Official feed status</h2><p>Schedules and game states are intentionally empty until source records are verified.</p></div>${statusPill("NO VERIFIED FEED", "blocked")}</div>
          <div class="empty-state"><strong>No verified slate is available</strong><p>Current schedules, odds, and player availability have not been fetched. See the source register and flagged review list.</p></div>
          <p class="small-note" style="margin:12px 0 0">Source discovery: ${sourceLink("nba-schedule", "NBA schedule")} · ${sourceLink("nfl-schedule", "NFL schedule")} · ${sourceLink("ncaa-statistics", "NCAA statistics portal")}</p>
        </article>
        <article class="panel"><div class="panel-header"><div><p class="panel-kicker">Control room</p><h2>Data quality gates</h2><p>${requirements.length} required feed families are defined; none is currently connected.</p></div>${statusPill("FAIL CLOSED", "blocked")}</div>
          <div class="stat-line"><span>Schedule, standings & results</span><strong>Unverified</strong></div>
          <div class="stat-line"><span>Team and player statistics</span><strong>Unverified</strong></div>
          <div class="stat-line"><span>Injuries and rotation shares</span><strong>Unverified</strong></div>
          <div class="stat-line"><span>DraftKings prices and rules</span><strong>Not connected</strong></div>
          <div class="stat-line"><span>Kalshi demo market history</span><strong>Not connected</strong></div>
          <p style="margin:13px 0 0"><a class="text-link" href="./signal-sources.html">Open source register →</a></p>
        </article>
      </section>
      <section class="grid-3" style="margin-top:16px" aria-label="Dashboard sections">
        <article class="feature-card"><span class="feature-icon" aria-hidden="true">◌</span><h3>Projection surface</h3><p>Two independent estimators, visible disagreement, rotation context, and uncertainty. Safe-to-publish projections are separate from wagers.</p><a class="text-link" href="./signal-projection.html">View projections →</a></article>
        <article class="feature-card"><span class="feature-icon" aria-hidden="true">↗</span><h3>Bet surface</h3><p>DraftKings prices, exact market rules, provenance, and strategy gates are required. There are no published picks right now.</p><a class="text-link" href="./signal-betting.html">View gated bets →</a></article>
        <article class="feature-card"><span class="feature-icon" aria-hidden="true">⌁</span><h3>Live event tracker</h3><p>Try a read-only demo refresh, inspect available order-book levels, and chart local price observations. No account key is used.</p><a class="text-link" href="./signal-events.html">Open live events →</a></article>
      </section>
      <section class="panel" style="margin-top:18px"><div class="panel-header"><div><p class="panel-kicker">Executive summary</p><h2>What is known now</h2><p>The project's hypotheses are registered; their profitability is unknown.</p></div></div>
        <div class="grid-2"><ul class="list-clean"><li>Three versioned strategy hypotheses are locked for pre-bet paper testing.</li><li>Game totals are specified as possessions × points per possession.</li><li>Home advantage is fixed to measured training-window home-win rate.</li></ul><ul class="list-clean"><li>Estimator disagreement is the intended headline; blend is secondary.</li><li>Parlay pricing requires measured rho and displays the naive product.</li><li>Missing, stale, or unverified evidence blocks publication.</li></ul></div>
        <p class="small-note" style="margin:12px 0 0"><a href="./signal-research.html">Read the strategy hypothesis and risk critique →</a></p>
      </section>`;
    document.getElementById("app").innerHTML = content;
  }

  function renderProjection() {
    document.getElementById("app").innerHTML = `${pageHeading("PROJECTION / SAFE TO PUBLISH", "Projection workspace", "This surface is for sourced estimates and uncertainty only. A projection is not a wager and is never copied automatically into the Bet surface.", "Data cut: <strong>None</strong>")}
      ${banner("No projections are loaded", "The required schedules, traditional/opponent/advanced team statistics, player logs, injury revisions, and venue data are not verified. No estimated line or confidence score is fabricated.")}
      <section class="grid-2">
        <article class="panel"><p class="panel-kicker">Game estimator 1</p><h2>Possessions × efficiency</h2><p class="small-note">Projected total = projected possessions × expected points per possession, with separate offense/defense inputs. The home effect is pinned to the measured training-window home-win rate.</p><div class="callout"><strong>Required inputs:</strong> official schedule, opponent-adjusted traditional/opponent/advanced statistics, rest, sourced travel, and an as-of timestamp.</div></article>
        <article class="panel"><p class="panel-kicker">Independent estimator 2</p><h2>Market-anchored prior</h2><p class="small-note">Blend an independently trained probability with the market price available at the registered decision cutoff. Learn the weight from earlier rolling-origin out-of-sample log loss.</p><div class="callout"><strong>Leakage rule:</strong> a closing price observed after the pick time is evaluation-only; it cannot be used as a prior feature for an earlier decision.</div></article>
      </section>
      <section class="panel" style="margin-top:16px"><div class="panel-header"><div><p class="panel-kicker">Projection table</p><h2>Upcoming slate estimates</h2><p>Disagreement is the primary confidence signal; rotation availability has its own field.</p></div>${statusPill("0 VERIFIED ROWS", "muted")}</div>
        <div class="table-wrap"><table><thead><tr><th>League / game</th><th>Estimator 1</th><th>Estimator 2</th><th>Disagreement (headline)</th><th>Market blend (secondary)</th><th>Rotation availability</th><th>Source</th></tr></thead><tbody><tr><td colspan="7"><div class="empty-state"><strong>No verified projections</strong><p>Rows remain empty until every input is source-linked, timestamped, and fresh.</p></div></td></tr></tbody></table></div>
        <p class="small-note" style="margin:12px 0 0">Method and validation details: <a href="./docs/strategy-hypotheses.md">strategy hypotheses</a> · <a href="./docs/data-contracts.md">data contracts</a></p>
      </section>`;
  }

  function renderBetting() {
    const rows = appState.requirements;
    const blockedRows = rows.filter((row) => row.status !== "verified");
    document.getElementById("app").innerHTML = `${pageHeading("BET / GATED", "No bet is authorized", "A pick appears here only after provenance, freshness, price, settlement, estimator, rotation, uncertainty, and strategy gates pass.", "Publication state: <strong>Blocked</strong>")}
      ${banner("Bet surface is separate and fail-closed", "No DraftKings prices or official settlement rules are connected, and no strategy has out-of-sample evidence. The table is intentionally empty; no bet recommendation is being made.", "danger")}
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Picks</p><h2>Published bets</h2><p>Every future row must carry source links, timestamps, line/price, and exact settlement rule.</p></div>${statusPill("NO PICKS", "blocked")}</div>
        <div class="table-wrap"><table><thead><tr><th>League / event</th><th>Player / market</th><th>Line & price</th><th>Estimator disagreement</th><th>Market prior</th><th>Rotation availability</th><th>EV / risk</th><th>Sources & rule</th></tr></thead><tbody><tr><td colspan="8"><div class="empty-state"><strong>No publishable picks</strong><p>Zero records are present in <code>data/picks.json</code>; this is not a claim that any side has value.</p></div></td></tr></tbody></table></div>
      </section>
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Validation gate inventory</p><h2>Why a bet cannot be published yet</h2><p>Requirement rows link to candidate official-source entry points; they are not claims that the data was verified.</p></div></div>
        <div class="table-wrap"><table><thead><tr><th>Topic</th><th>Required evidence</th><th>Status</th><th>Blocking rule</th><th>Official source link(s)</th></tr></thead><tbody>${blockedRows.map((row) => `<tr><td>${esc(row.topic)}</td><td>${esc(row.requirement)}</td><td>${statusPill(row.status.replaceAll("_", " "), "blocked")}</td><td>${esc(row.gate)}</td><td>${sourceLinks(row.source_ids)}</td></tr>`).join("")}</tbody></table></div>
      </section>`;
  }

  function renderStrategyCards() {
    if (!appState.strategies.length) return `<div class="empty-state"><strong>Registration files did not load</strong><p>No strategy may be enabled until its frozen file and hash are checked.</p></div>`;
    return `<div class="strategy-grid">${appState.strategies.map((strategy) => {
      const detail = strategy.detail || {};
      const hypothesis = detail.hypothesis || "Hypothesis text not available.";
      const universe = (detail.universe?.competitions || []).join(" · ");
      const signal = detail.signal || {};
      const threshold = signal.minimum_absolute_edge_probability;
      const settlement = detail.settlement_rule || {};
      const gateLines = Object.entries(detail.validation_gates || {}).map(([key, value]) => `<li><strong>${esc(key.replaceAll("_", " "))}:</strong> ${esc(typeof value === "string" ? value : JSON.stringify(value))}</li>`).join("");
      return `<article class="strategy-card"><div class="panel-header"><div><p class="panel-kicker">${esc(detail.strategy_id || strategy.strategy_id)}</p><h3>${esc((detail.strategy_id || "").replaceAll("-", " "))}</h3></div>${statusPill("PRE-BET / PAPER ONLY", "blocked")}</div>
        <div class="strategy-meta"><span class="tag muted">v${esc(detail.version || "?")}</span><span class="tag muted">${esc(detail.registration_status || "unknown")}</span>${threshold !== undefined ? `<span class="tag warn">edge ≥ ${(Number(threshold) * 100).toFixed(0)} pp (hypothesis)</span>` : ""}</div>
        <p>${esc(hypothesis)}</p><div class="stat-line"><span>Universe</span><strong>${esc(universe || "Not specified")}</strong></div>
        <div class="stat-line"><span>Registration time</span><strong>${esc(detail.registered_at_utc || "Not available")}</strong></div>
        <details><summary>Signal, gates, and settlement rule</summary><ul>${gateLines}<li><strong>Settlement:</strong> ${esc(settlement.scope || "Rule not loaded")}; ${esc(settlement.source || settlement.sources || "source rule missing")}</li></ul></details>
        <p class="small-note" style="margin:10px 0 0">Registration SHA-256: <span class="mono">${esc(strategy.sha256 || "not computed")}</span></p>
      </article>`;
    }).join("")}</div>`;
  }

  function renderStrategies() {
    document.getElementById("app").innerHTML = `${pageHeading("STRATEGIES / PRE-REGISTERED", "Hypotheses before bets", "Every signal, threshold, universe, risk cap, and internal settlement rule is frozen before any first wager. All strategy versions are paper-only and currently blocked.", "Registrations: <strong>${appState.strategies.length}</strong>")}
      ${banner("No strategy has evidence of profitability", "Pre-registration controls hindsight; it does not establish an edge. The tested code has only synthetic unit fixtures. No backtest on official sports or sportsbook data has been run.")}
      ${renderStrategyCards()}
      <section class="panel" style="margin-top:18px"><div class="panel-header"><div><p class="panel-kicker">Portfolio construction</p><h2>Parlays: rho-adjusted, never assumed independent</h2><p>Every eligible parlay must show the measured rho price beside the naive product.</p></div></div>
        <div class="grid-3"><div class="method-card"><span class="method-index">01</span><h3>Measure rho</h3><p>Estimate from earlier time-ordered out-of-sample residuals; show pair sample counts and shrinkage.</p></div><div class="method-card"><span class="method-index">02</span><h3>Validate the matrix</h3><p>Require a positive-semidefinite correlation matrix. Missing or invalid rho blocks the price; never substitute independence.</p></div><div class="method-card"><span class="method-index">03</span><h3>Show both prices</h3><p>Display rho-adjusted joint probability/fair odds beside naive-product probability/fair odds and the actual quoted payout.</p></div></div>
        <p class="small-note" style="margin:13px 0 0">The current Gaussian-copula implementation is experimental; empirical-bootstrap and tail-dependence sensitivity checks are still required.</p>
      </section>
      <p class="small-note" style="margin-top:14px"><a href="./docs/strategy-hypotheses.md">Read the complete hypotheses and test protocol →</a></p>`;
  }

  function renderPortfolio() {
    document.getElementById("app").innerHTML = `${pageHeading("PORTFOLIO / PAPER FIRST", "Performance ledger", "Demo account and paper results stay separate. No account balance, orders, fills, fees, or settlements have been queried.", "Ledger head: <strong>Empty</strong>")}
      ${banner("Kalshi demo account is not connected", "No key was used and no order was sent. A private signing key pasted into chat must be rotated. Static GitHub Pages must never contain a signing key or submit signed requests.", "danger")}
      <section class="metrics-grid">
        ${statCard("Starting balance", "Not read", "Account balance is not connected")}
        ${statCard("Open positions", "Not read", "No demo portfolio request was made")}
        ${statCard("Paper P/L", "Not measured", "No simulated trade ledger entries exist")}
        ${statCard("Settled demo orders", "None verified", "No Kalshi order history is available", "warning")}
      </section>
      <section class="grid-2">
        <article class="panel"><p class="panel-kicker">Tamper-evident ledger</p><h2>Pre-tip pick → official settlement</h2><p class="small-note">Each pick record binds the exact pick, strategy hash, official source hashes, and publication time before scheduled start. Settlements append separately from official finals.</p><div class="stat-line"><span>Sealed pick records</span><strong>0</strong></div><div class="stat-line"><span>Settlement records</span><strong>0</strong></div><div class="stat-line"><span>Chain verification</span><strong>Ready to verify; no data</strong></div><p style="margin:13px 0 0"><a href="./docs/ledger.md">Ledger format and verification command →</a></p></article>
        <article class="panel"><p class="panel-kicker">Paper risk rules</p><h2>Frozen before a test</h2><div class="stat-line"><span>Single wager cap</span><strong>≤ 1% paper bankroll</strong></div><div class="stat-line"><span>Parlay cap</span><strong>≤ 0.5% paper bankroll</strong></div><div class="stat-line"><span>Daily loss stop</span><strong>2% paper bankroll</strong></div><p class="small-note" style="margin:10px 0 0">These are pre-registered research-policy choices, not guarantees. No stake is calculated or submitted without verified odds and risk evidence.</p></article>
      </section>
      <section class="panel" style="margin-top:16px"><div class="panel-header"><div><p class="panel-kicker">Trade history</p><h2>No demo or paper orders</h2><p>Missing records are shown as unknown, never as a zero-profit result.</p></div>${statusPill("NO ORDERS", "muted")}</div><div class="empty-state"><strong>No trade records</strong><p>No simulated or demo transaction has been created in this session.</p></div><p class="small-note" style="margin-top:12px"><a href="./docs/kalshi-demo.md">Read the demo integration boundary and required security steps →</a></p></section>`;
  }

  function renderInjuries() {
    document.getElementById("app").innerHTML = `${pageHeading("INJURIES / ROTATION", "Availability with provenance", "Injury revision time and retrieval time must stay visible. An unknown status is not treated as active.", "Report revision: <strong>Unavailable</strong> · Retrieved: <strong>Unavailable</strong>")}
      ${banner("No official injury report has been archived", "There are no PDFs, source hashes, consecutive-report diffs, or current player statuses in the repository. Any pick dependent on an unavailable report is blocked.")}
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Report archive</p><h2>Injury status changes</h2><p>Store each report timestamp and original PDF hash; compare each report only with its immediately preceding archived version.</p></div></div>
        <div class="table-wrap"><table><thead><tr><th>League / team</th><th>Player</th><th>Status</th><th>Report revision time</th><th>Retrieved at</th><th>Previous → current</th><th>PDF / source</th></tr></thead><tbody><tr><td colspan="7"><div class="empty-state"><strong>No injury-report rows</strong><p>Candidate discovery links: ${sourceLink("nba-injuries", "NBA official site")} · ${sourceLink("nfl-injuries", "NFL injury reports")} · ${sourceLink("ncaa-schools", "NCAA schools directory")}</p></div></td></tr></tbody></table></div>
      </section>
      <section class="grid-2">
        <article class="panel"><p class="panel-kicker">Rotation redistribution</p><h2>Top eight + replacements</h2><p class="small-note">For each basketball team, show top-eight minutes shares and expected replacements for unavailable players. For football, use a separately defined snap/opportunity share.</p><div class="empty-state"><strong>No rotation inputs</strong><p>Official player logs and availability reports are not connected.</p></div></article>
        <article class="panel"><p class="panel-kicker">Player game logs</p><h2>Recent opponent-aware production</h2><p class="small-note">Capture minutes/snaps, points, rebounds, assists, event ID, date, and opponent for every injury-report player and every candidate prop.</p><div class="empty-state"><strong>No verified player logs</strong><p>Do not display a last-10 hit count without the complete official game-log rows.</p></div></article>
      </section>
      <p class="small-note" style="margin-top:14px"><a href="./docs/data-contracts.md">Data contracts for PDFs, diffs, rotations, and game logs →</a></p>`;
  }

  function renderResearch() {
    const questions = [
      ["Competition coverage", "The pre-registration narrows basketball to Division I; the candidate football link only points to FBS. Select the exact division universe before calling a slate complete.", ["ncaa-mens-basketball-scoreboard", "ncaa-womens-basketball-scoreboard", "ncaa-football-scoreboard"]],
      ["DraftKings access and rules", "No live line feed or exact market settlement terms are connected. Confirm permitted source, jurisdiction, timestamps, both-side prices, and rules for each market.", ["draftkings-sportsbook"]],
      ["Injury-source authority", "NBA/NFL candidate links are unverified and NCAA has no selected central source here. Confirm team-level official reports and report revision timestamps.", ["nba-injuries", "nfl-injuries", "ncaa-schools"]],
      ["Kalshi API and credential rotation", "The demo base URLs were user-provided but not tested. Rotate the exposed key and verify demo host, signing, order lifecycle, and market settlement rules before any order.", ["kalshi-demo-api", "kalshi-demo-api-external", "kalshi-canvas"]],
      ["Travel and venue coordinates", "No arena coordinates are filled. Pick official venue sources and resolve neutral-site or venue changes before using travel distance.", ["nba-teams-directory", "ncaa-schools"]],
      ["Private runtime and persistence", "GitHub Pages is static and cannot keep a private signing key or shared live ledger. Select an approved secure collector, database, and scheduled runner.", []],
    ];
    document.getElementById("app").innerHTML = `${pageHeading("RESEARCH / EXECUTIVE SUMMARY", "Build evidence before confidence", "The goal is selective, robust signal discovery—not a long list of bets. No current strategy has been validated or shown to return a profit.", "Last official-data verification: <strong>None</strong>")}
      ${banner("Executive summary: work is research-ready, not trade-ready", "The repository now defines preregistered NCAA game, player-prop, and correlated-parlay hypotheses; gates their publication; separates projection from bet pages; and provides a hash-ledger. It contains no verified sports inputs, picks, simulated fills, or demo orders.")}
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Testable plan</p><h2>How the strategy is challenged</h2><p>Every strategy competes against the time-matched closing-market benchmark on a locked chronological holdout.</p></div></div>
        <div class="grid-3"><article class="method-card"><span class="method-index">A</span><h3>Independent estimates</h3><p>Possessions × points-per-possession and a separately trained market-anchored estimator; publish disagreement first, blend second.</p></article><article class="method-card"><span class="method-index">B</span><h3>Luck and rotations</h3><p>Publish team luck z-scores, block beyond the registered noise band, derive rest from schedule, and model unavailable-player replacement shares.</p></article><article class="method-card"><span class="method-index">C</span><h3>Robust outcomes</h3><p>Require multi-season time-ordered OOS validation, calibrated probabilities, positive net-ROI lower bound, market benchmark wins, and multiplicity control.</p></article></div>
      </section>
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Questions before any reasonable decision</p><h2>Known / missing / next action</h2><p>Each source link is a candidate official entry point, not a verified feed.</p></div></div>
        <div class="question-list">${questions.map(([title, body, ids]) => `<article class="question-card"><h3>${esc(title)}</h3><p>${esc(body)}</p><div>${ids.length ? sourceLinks(ids) : `<a href="https://github.com/itchywonton558-del/Zencoryx3" target="_blank" rel="noopener noreferrer">GitHub repository / architecture review ↗</a>`}</div></article>`).join("")}</div>
      </section>
      <section class="grid-2"><article class="panel"><p class="panel-kicker">What the current tests prove</p><h2>Arithmetic and fail-closed behavior only</h2><p class="small-note">Synthetic unit tests check no-vig math, expected value, rho-adjusted price versus naive product, correlation validation, Kelly caps, gate behavior, and ledger tamper detection.</p><div class="callout"><strong>They do not prove:</strong> predictive accuracy, market access, an executable edge, profitability, or live data reliability.</div></article><article class="panel"><p class="panel-kicker">Next phase</p><h2>Connect sources in safe order</h2><ol class="small-note"><li>Official schedule and game IDs.</li><li>Final-score/result feed, then stats and player logs.</li><li>Injury report archival and revision diffs.</li><li>Timestamped DraftKings prices/rules and Kalshi read-only market snapshots.</li><li>Backtest, paper settle, robustness review, then demo account only after key rotation and private backend review.</li></ol></article></section>
      <p class="small-note" style="margin-top:14px"><a href="./docs/strategy-hypotheses.md">Full research protocol</a> · <a href="./docs/limitations.md">Full limitations and review log</a> · <a href="./docs/suggestions.md">Site improvement suggestions</a></p>`;
  }

  function renderSources() {
    const sources = appState.sources;
    const requirements = appState.requirements;
    document.getElementById("app").innerHTML = `${pageHeading("SOURCES / PROVENANCE", "Source register", "Every current source entry is a discovery link only. No external official page or API payload was fetched and verified in this session.", "Fetched source rows: <strong>0</strong>")}
      ${banner("Links are not verification", "A candidate official URL is not proof that a requested field is present, current, accessible, or licensed. Each future data row needs its own official source link, retrieval time, revision time when available, and content hash.")}
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Official and user-provided references</p><h2>Candidate source endpoints</h2><p>Review each current path manually; update its status only after a real fetch and exact payload check.</p></div></div>
        <div class="source-list">${sources.map((source) => `<article class="source-item"><div><strong>${esc(source.label)}</strong><p>${esc(source.id)}</p></div><div class="source-category">${esc(source.category)}</div><div><a href="${esc(source.url)}" target="_blank" rel="noopener noreferrer">${esc(source.url)} ↗</a><p>${esc(source.notes || "")}</p></div><div>${statusPill(source.verification.replaceAll("_", " "), "blocked")}</div></article>`).join("")}</div>
      </section>
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Data coverage</p><h2>Why the site is empty</h2><p>These requirements are explicit so missing values do not get inferred.</p></div></div>
        <div class="table-wrap"><table><thead><tr><th>Topic</th><th>Required data</th><th>Status</th><th>Blocking note</th><th>Official link(s)</th></tr></thead><tbody>${requirements.map((row) => `<tr><td>${esc(row.topic)}</td><td>${esc(row.requirement)}</td><td>${statusPill(row.status.replaceAll("_", " "), "blocked")}</td><td>${esc(row.gate)}</td><td>${sourceLinks(row.source_ids)}</td></tr>`).join("")}</tbody></table></div>
      </section>`;
  }

  function renderReview() {
    const flags = [
      { title: "Kalshi signing key exposed in chat", severity: "SECURITY", body: "The key was not stored, echoed, tested, sent, or committed. Treat it as compromised and rotate/revoke it before any future use; use a private backend secret only.", sources: ["kalshi-demo-api", "kalshi-demo-api-external"] },
      { title: "No current official sports data fetched", severity: "DATA", body: "No schedule, standing, result, score-by-period, team statistic, player log, injury report, or venue coordinate is loaded in this Signal Desk subsite. Candidate links remain unverified.", sources: ["nba-schedule", "nfl-schedule", "ncaa-football-scoreboard", "ncaa-mens-basketball-scoreboard", "ncaa-womens-basketball-scoreboard"] },
      { title: "DraftKings lines and settlement rules unavailable", severity: "DATA", body: "No two-sided price or exact market settlement rule is connected. Do not calculate or display a positive edge without a timestamp-matched price and rule source.", sources: ["draftkings-sportsbook"] },
      { title: "Kalshi endpoints and CORS untested", severity: "INTEGRATION", body: "The two demo REST base URLs were supplied in the request, but their paths, schemas, auth, CORS, and availability were not independently checked. No account query or order was sent.", sources: ["kalshi-demo-api", "kalshi-demo-api-external", "kalshi-canvas"] },
      { title: "Static Pages cannot safely sign orders or persist shared state", severity: "ARCHITECTURE", body: "The Pages client is read-only. A secure backend, private secret manager, persistent store, scheduled collector, and audit controls are needed for durable polling and demo-order execution.", sources: [] },
      { title: "NCAA injury and venue-source coverage unresolved", severity: "SOURCE", body: "No centralized NCAA injury feed or official coordinate table was verified. Team-specific reports and arena/venue mappings need exact source links and revisions.", sources: ["ncaa-schools", "nba-teams-directory"] },
      { title: "NCAA universe not fully resolved", severity: "SCOPE", body: "Strategy registrations currently cover NCAA Division I men's/women's basketball and candidate FBS football only. Coverage of other divisions is not established.", sources: ["ncaa-mens-basketball-scoreboard", "ncaa-womens-basketball-scoreboard", "ncaa-football-scoreboard"] },
      { title: "Connected non-GitHub tools not used", severity: "SCOPE", body: "Per the instruction to use GitHub only, Google apps, Linear, Notion, Supabase, and Vercel were not accessed, configured, or tested.", sources: [] },
      { title: "No profitable strategy evidence", severity: "MODEL", body: "The thresholds are pre-registered researcher choices. There is no backtest on verified data, no settled sample, no leaderboard score, and no profit claim.", sources: ["ncaa-statistics", "draftkings-sportsbook"] },
      { title: "GitHub Pages deployment settings unconfirmed", severity: "DEPLOY", body: "A GitHub Actions Pages workflow is included; repository Pages settings and a successful live deployment must still be confirmed from GitHub after merge.", sources: [] },
    ];
    const fallbackLink = `<a href="https://github.com/itchywonton558-del/Zencoryx3" target="_blank" rel="noopener noreferrer">GitHub repository / review log ↗</a>`;
    document.getElementById("app").innerHTML = `${pageHeading("REVIEW / UNRESOLVED", "Flagged for Review", "Unverified items do not silently become facts or picks. Keep this page visible until each issue is resolved with an official source and a recorded test.", "Open flags: <strong>" + flags.length + "</strong>")}
      ${banner("Manual review required before any wager", "The current safe state is no picks, no demo orders, no portfolio balance, and no profitability claim. The exposed private key must be rotated.", "danger")}
      <section class="review-grid">${flags.map((flag) => {
        const repositoryUrl = flag.repoPath ? `https://github.com/itchywonton558-del/Zencoryx3/blob/main/${flag.repoPath.split("/").map(encodeURIComponent).join("/")}` : "";
        return `<article class="review-card"><div class="review-top"><h3>${esc(flag.title)}</h3>${statusPill(flag.severity, flag.severity === "SECURITY" ? "danger" : "blocked")}</div><p>${esc(flag.body)}</p><div class="review-links">${flag.sources.length ? sourceLinks(flag.sources) : fallbackLink}${repositoryUrl ? `<a href="${esc(repositoryUrl)}" target="_blank" rel="noopener noreferrer">Inspect current GitHub source ↗</a>` : ""}</div></article>`;
      }).join("")}</section>
      <section class="panel" style="margin-top:18px"><div class="panel-header"><div><p class="panel-kicker">Suggested review sequence</p><h2>Resolve the blockers in order</h2><p>Each source link is for manual inspection; the source register still marks all candidate links unverified.</p></div></div><ol class="small-note"><li>Rotate the exposed Kalshi key; do not reuse it.</li><li>Confirm official schedules and results coverage for the selected leagues/divisions.</li><li>Identify official stats and injury-report feeds, including PDF revision times.</li><li>Confirm authorized DraftKings price and market-rule access.</li><li>Verify the Kalshi demo API contract and deploy a private backend.</li><li>Backtest locked preregistrations, publish all failures, and require independent robustness review.</li></ol><p><a href="./docs/limitations.md">Open the full manual-review questions and limitations →</a></p></section>
      <section class="panel" style="margin-top:18px"><div class="panel-header"><div><p class="panel-kicker">Resolved safety control</p><h2>Legacy synthetic runner refuses live mode</h2><p>The main branch's guard is safety-critical; keep its regression test in place.</p></div>${statusPill("GUARDED", "ok")}</div><p>Current <code>scripts/run_pipeline.py --mode live</code> is rejected before data writes, client construction, or order placement. <code>tests/test_run_pipeline_safety.py</code> covers the guard. The <code>--mode simulated</code> pathway still produces synthetic records and is not evidence for this Signal Desk. This session did not invoke the runner or contact an account.</p><p class="small-note"><a href="https://github.com/itchywonton558-del/Zencoryx3/blob/main/scripts/run_pipeline.py" target="_blank" rel="noopener noreferrer">Inspect the live-mode guard ↗</a> · <a href="https://github.com/itchywonton558-del/Zencoryx3/blob/main/tests/test_run_pipeline_safety.py" target="_blank" rel="noopener noreferrer">Inspect its regression test ↗</a></p></section>`;
  }

  function renderSuggestions() {
    const suggestions = [
      ["Keep projection and bet separate", "Preserve different URLs, tables, and gate states; never infer that a projection is a recommendation.", "Partially implemented", "signal-projection.html", "signal-betting.html"],
      ["Lead with estimator disagreement", "Show both independent estimates and their signed/absolute disagreement first; keep a measured-loss blend secondary.", "Schema and UI ready; no data", "signal-projection.html", "signal-strategies.html"],
      ["Make availability a first-class field", "Show injury report revision/retrieval time and rotation availability in its own picks column; unknown status blocks.", "UI/schema ready; no reports", "signal-injuries.html", "signal-betting.html"],
      ["Price parlays with measured rho", "Display pair rho, sample count, shrinkage, joint price, naive-product price, quote, and uncertainty; never assume independence when rho is missing.", "Pricing helper/tests ready; no real rho", "signal-strategies.html", "signal-portfolio.html"],
      ["Give every price a timestamp and depth", "Chart timestamped contract prices with selectable windows and show contracts available at each order-book level.", "Browser-only chart controls ready; API unverified", "signal-events.html", "signal-sources.html"],
      ["Label price-jump context carefully", "Flag absolute moves of at least $0.10 and show a source link; label any news item as possible context, not proven cause.", "UI ready; no snapshots/news feed", "signal-events.html", "signal-review.html"],
      ["Archive injuries and official finals", "Store original reports and hashes, diff consecutive revisions, and settle from verified official finals with visible stamps.", "Schemas and ledger helper ready; no data adapter", "signal-injuries.html", "signal-portfolio.html"],
      ["Surface rest and sourced travel", "Calculate rest/back-to-back/3-in-4 from official schedules; add travel only from a sourced venue-coordinate table.", "Data contracts ready; schedule/coordinates missing", "signal-sources.html", "signal-research.html"],
      ["Use a robustness-first leaderboard", "Rank by OOS lower-bound ROI, calibration, market benchmark, drawdown, exposure, sample size, and luck z-score—not raw win rate.", "Research design only", "signal-strategies.html", "signal-research.html"],
      ["Keep an auditable review trail", "List unresolved sources, scope, security, and deployment questions, with a clear owner/status and official links.", "Flagged review page implemented", "signal-review.html", "signal-sources.html"],
    ];
    document.getElementById("app").innerHTML = `${pageHeading("SUGGESTIONS / CHANGE LOG", "Make the dashboard easier to decide with", "A reviewable list of product improvements. Status distinguishes a UI/schema scaffold from an end-to-end, source-verified implementation.", "Evidence status: <strong>Research only</strong>")}
      ${banner("Suggestions are not measured usability findings", "These recommendations come from the project requirements and research design. No live trader study or performance comparison has been run.")}
      <section class="review-grid">${suggestions.map(([title, body, status, first, second]) => `<article class="review-card"><div class="review-top"><h3>${esc(title)}</h3>${statusPill(status, status.includes("implemented") ? "ok" : "blocked")}</div><p>${esc(body)}</p><div class="review-links"><a href="./${esc(first)}">Open ${esc(first.replace(".html", ""))} ↗</a><a href="./${esc(second)}">Open ${esc(second.replace(".html", ""))} ↗</a></div></article>`).join("")}</section>
      <section class="panel" style="margin-top:18px"><div class="panel-header"><div><p class="panel-kicker">Change process</p><h2>Suggestions → review → verified change</h2><p>Keep each proposed change traceable and do not mark a data-integrity or profitability gate as passed without evidence.</p></div></div><ol class="small-note"><li>Record the suggestion and the decision it is intended to improve.</li><li>Link to official data and describe what remains unverified.</li><li>Make a scoped change, add a test, and record the affected pages/files.</li><li>Keep rejected and superseded suggestions in the review history.</li></ol><p><a href="./docs/suggestions.md">Open the full suggestions list</a> · <a href="./signal-review.html">Open flagged items</a></p></section>`;
  }

  function renderEventShell() {
    document.getElementById("app").innerHTML = `${pageHeading("LIVE EVENTS / DEMO READ ONLY", "Markets, order book, and price movement", "Attempt read-only event discovery on a Kalshi demo endpoint. This browser page never uses a key, sends an order, or claims a price-jump cause.", "History: <strong>This browser only</strong>")}
      ${banner("Demo market data is not connected until a request succeeds", "The request path and response fields are not independently verified. Browser CORS or API changes may block refresh. Never paste credentials into this page.")}
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Read-only discovery</p><h2>Refresh demo events</h2><p>Pick a topic, API host, and market status; a successful response is linked back to the requested Kalshi endpoint.</p></div>${statusPill("NO SNAPSHOT", "muted")}</div>
        <div class="control-row">
          <div class="control"><label for="api-host">Demo API host</label><select id="api-host"><option value="https://demo-api.kalshi.co/trade-api/v2">Demo host B</option><option value="https://external-api.demo.kalshi.co/trade-api/v2">Demo host A</option></select></div>
          <div class="control"><label for="market-status">Market status</label><select id="market-status"><option value="open">Open</option><option value="closed">Closed</option><option value="settled">Settled</option></select></div>
          <div class="control"><label for="topic-filter">Topic</label><select id="topic-filter"><option value="all">All topics</option><option value="NBA">NBA</option><option value="NFL">NFL</option><option value="NCAA college football">NCAA college football</option><option value="NCAA men's basketball">NCAA men's basketball</option><option value="NCAA women's basketball">NCAA women's basketball</option><option value="Other / unclassified">Other / unclassified</option></select></div>
          <button class="button" id="refresh-events" type="button">↻ Refresh events</button>
        </div>
        <p id="events-status" class="small-note" role="status" aria-live="polite">No request has been made. Market status is not loaded.</p>
        <div id="events-table-wrap" class="table-wrap"><table><thead><tr><th>Topic</th><th>Event / market</th><th>Event status</th><th>Ticker</th><th>YES bid / ask</th><th>API-reported result</th><th>Source</th><th>Book</th><th>Track</th></tr></thead><tbody id="events-table-body"><tr><td colspan="9"><div class="empty-state"><strong>No market events loaded</strong><p>Select Refresh events to attempt a read-only demo API request.</p></div></td></tr></tbody></table></div>
      </section>
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Browser-local watchlist</p><h2>Track markets until resolution</h2><p>Tracking state stays in this browser only; manual event refresh is required (no background event poll is configured). Any YES/NO value is only reported by the requested API payload and is not independently verified.</p></div></div>
        <div class="table-wrap"><table><thead><tr><th>Topic</th><th>Event / market</th><th>Ticker</th><th>Last status</th><th>API-reported result</th><th>First tracked</th><th>Last observed</th><th>Source</th></tr></thead><tbody id="tracked-events-body"><tr><td colspan="8" class="small-note">No tracked markets in this browser.</td></tr></tbody></table></div>
      </section>
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Selected market</p><h2>Price history and available liquidity</h2><p>The graph is populated only by successful order-book snapshots. Prices are shown in dollars per contract; quantities are reported as contracts if the API supplies them.</p></div><span id="book-status-pill">${statusPill("NO BOOK", "muted")}</span></div>
        <div class="control-row">
          <div class="control" style="min-width:240px;flex:2"><label for="market-select">Event market</label><select id="market-select"><option value="">No market selected</option></select></div>
          <div class="control"><label for="time-range">Graph length</label><select id="time-range"><option value="30">30 seconds</option><option value="300">5 minutes</option><option value="900">15 minutes</option><option value="3600">1 hour</option><option value="21600">6 hours</option><option value="86400">24 hours</option></select></div>
          <div class="control"><label for="poll-rate">Poll interval</label><select id="poll-rate"><option value="15">15 seconds</option><option value="60">1 minute</option><option value="300">5 minutes</option></select></div>
          <button class="button" id="start-poll" type="button" disabled>Start live updates</button>
          <button class="button secondary" id="stop-poll" type="button" disabled>Stop</button>
        </div>
        <div class="grid-2">
          <div><div class="chart-frame"><canvas id="price-chart" aria-label="Selected Kalshi YES contract price over time"></canvas><div id="chart-placeholder" class="chart-placeholder"><div><strong>No price samples</strong><span>Choose a market and start updates.</span></div></div></div><div class="chart-note"><span>X axis: timestamp</span><span>Y axis: YES price ($0.00–$1.00)</span></div></div>
          <div><div class="panel-header"><div><h3>Order-book levels</h3><p id="book-caption">Available contracts by reported price level.</p></div></div><div class="table-wrap"><table style="min-width:360px"><thead><tr><th>Side</th><th>YES price</th><th>Contracts available</th><th>Source</th></tr></thead><tbody id="book-table-body"><tr><td colspan="4" class="small-note">No verified order book has been loaded.</td></tr></tbody></table></div><p id="book-source" class="small-note" style="margin-top:9px">Source endpoint not yet requested.</p></div>
        </div>
      </section>
      <section class="panel"><div class="panel-header"><div><p class="panel-kicker">Move alerts</p><h2>Price changes ≥ $0.10</h2><p>Detection is based on consecutive browser snapshots; cause is unverified unless a separate source is added.</p></div></div><div id="jump-alerts" class="jump-list"><div class="empty-state"><strong>No price-jump records</strong><p>No price history has been captured.</p></div></div></section>
      <p class="small-note">Endpoint reference: ${sourceLink("kalshi-demo-api", "Kalshi demo REST host B")} · ${sourceLink("kalshi-demo-api-external", "host A")} · ${sourceLink("kalshi-canvas", "Pro Canvas")}. See <a href="./docs/kalshi-demo.md">integration boundary</a>.</p>`;
    bindEventControls();
    renderTrackedEvents();
    appState.alerts = readJumpAlerts();
    renderJumpAlerts();
  }

  function classifyTopic(event, market) {
    const text = [event?.category, event?.series_ticker, event?.title, event?.event_title, event?.subtitle,
      market?.category, market?.series_ticker, market?.title, market?.subtitle, market?.ticker]
      .filter(Boolean).join(" ").toLowerCase();
    if (/women|wbb|basketball.women|wncaab|ncaaw/.test(text)) return "NCAA women's basketball";
    if (/\bnba\b|basketball.*pro/.test(text)) return "NBA";
    if (/\bnfl\b/.test(text)) return "NFL";
    if (/college football|ncaa.*football|football.*ncaa|\bfbs\b|\bfcs\b|\bcfb\b/.test(text)) return "NCAA college football";
    if (/men|mcb|basketball.men|ncaab/.test(text)) return "NCAA men's basketball";
    return "Other / unclassified";
  }

  function normalizeEventPayload(payload) {
    const root = payload?.data || payload?.result || payload;
    const rawEvents = Array.isArray(root?.events) ? root.events : Array.isArray(root?.results) ? root.results : [];
    const events = rawEvents.map((event) => ({
      ...event,
      title: event.title || event.event_title || event.subtitle || event.ticker || "Untitled event",
      markets: Array.isArray(event.markets) ? event.markets : [],
    }));
    if (!events.length && Array.isArray(root?.markets)) {
      return root.markets.map((market) => ({ title: market.title || market.subtitle || market.ticker || "Untitled market", markets: [market], status: market.status, ticker: market.event_ticker }));
    }
    return events;
  }

  function flattenMarkets(events) {
    const result = [];
    for (const event of events) {
      for (const market of (event.markets || [])) {
        result.push({ event, market, ticker: market.ticker || market.market_ticker || "" });
      }
      if (!event.markets?.length && (event.ticker || event.event_ticker)) {
        result.push({ event, market: event, ticker: event.ticker || event.event_ticker });
      }
    }
    return result;
  }

  function valueToDollars(value, isDollars = false) {
    const parsed = Number(value);
    if (!Number.isFinite(parsed) || parsed < 0) return null;
    if (isDollars) return Math.max(0, Math.min(1, parsed));
    // Unsuffixed Kalshi order-book/market price fields are expressed in cents.
    return Math.max(0, Math.min(1, parsed / 100));
  }

  function summaryPrice(market, names, dollars = false) {
    for (const name of names) {
      if (market?.[name] !== undefined && market[name] !== null) {
        const price = valueToDollars(market[name], dollars || name.endsWith("_dollars"));
        if (price !== null) return price;
      }
    }
    return null;
  }

  function fmtMoney(value) {
    return value === null || value === undefined || !Number.isFinite(Number(value)) ? "—" : `$${Number(value).toFixed(2)}`;
  }

  const TRACKED_EVENTS_KEY = "zencoryx.signalDesk.trackedEvents";
  const JUMP_ALERTS_KEY = "zencoryx.signalDesk.jumpAlerts";

  function safeHttpsUrl(value) {
    try {
      const url = new URL(String(value));
      return url.protocol === "https:" ? url.href : "";
    } catch (_) { return ""; }
  }

  function readJumpAlerts() {
    try {
      const saved = JSON.parse(localStorage.getItem(JUMP_ALERTS_KEY) || "[]");
      if (!Array.isArray(saved)) return [];
      return saved.filter((row) => row && typeof row.ticker === "string" &&
        Number.isFinite(row.ts) && Number.isFinite(row.before) && Number.isFinite(row.after) &&
        Number.isFinite(row.delta) && Math.abs(row.delta) >= 0.10 && safeHttpsUrl(row.source)).slice(0, 30);
    } catch (_) { return []; }
  }

  function readTrackedEvents() {
    try {
      const saved = JSON.parse(localStorage.getItem(TRACKED_EVENTS_KEY) || "[]");
      return Array.isArray(saved) ? saved : [];
    } catch (_) { return []; }
  }

  function writeTrackedEvents(rows) {
    try { localStorage.setItem(TRACKED_EVENTS_KEY, JSON.stringify(rows)); } catch (_) { /* Local storage may be disabled/full. */ }
  }

  function explicitResolution(event, market) {
    const raw = market?.result ?? event?.result ?? market?.resolution ?? event?.resolution;
    const value = String(raw ?? "").toLowerCase();
    return value === "yes" || value === "no" ? value.toUpperCase() : "";
  }

  function updateTrackedEventsFromSnapshot(rows) {
    const tracked = readTrackedEvents();
    const byTicker = new Map(rows.filter((row) => row.ticker).map((row) => [row.ticker, row]));
    let changed = false;
    const now = new Date().toISOString();
    const updated = tracked.map((item) => {
      const current = byTicker.get(item.ticker);
      if (!current) return item;
      const status = current.market.status || current.event.status || item.last_status || "unknown";
      const resolution = explicitResolution(current.event, current.market);
      changed = true;
      return { ...item, title: current.market.title || current.market.subtitle || current.event.title || item.title,
        topic: classifyTopic(current.event, current.market), last_status: status,
        resolution: resolution || item.resolution || "", last_observed_at_utc: now,
        source_url: current.ticker ? `${document.getElementById("api-host").value}/markets/${encodeURIComponent(current.ticker)}` : item.source_url,
        resolved: Boolean(resolution) || item.resolved };
    });
    if (changed) writeTrackedEvents(updated);
  }

  function renderTrackedEvents() {
    const tbody = document.getElementById("tracked-events-body");
    if (!tbody) return;
    const tracked = readTrackedEvents().sort((a, b) => String(b.last_observed_at_utc || b.first_tracked_at_utc).localeCompare(String(a.last_observed_at_utc || a.first_tracked_at_utc)));
    if (!tracked.length) {
      tbody.innerHTML = `<tr><td colspan="8" class="small-note">No tracked markets in this browser.</td></tr>`;
      return;
    }
    tbody.innerHTML = tracked.map((item) => {
      const sourceUrl = safeHttpsUrl(item.source_url);
      return `<tr><td>${esc(item.topic || "Other / unclassified")}</td><td>${esc(item.title || "Untitled event")}</td><td class="ticker">${esc(item.ticker)}</td><td>${esc(item.last_status || "unknown")}${item.resolved ? " · API result present" : " · awaiting API result"}</td><td>${esc(item.resolution || "—")}</td><td>${esc(dateText(item.first_tracked_at_utc))}</td><td>${esc(dateText(item.last_observed_at_utc))}</td><td>${sourceUrl ? `<a href="${esc(sourceUrl)}" target="_blank" rel="noopener noreferrer">API source ↗</a>` : "—"}</td></tr>`;
    }).join("");
  }

  function trackMarket(row) {
    if (!row?.ticker) return;
    const tracked = readTrackedEvents();
    const existing = tracked.find((item) => item.ticker === row.ticker);
    const now = new Date().toISOString();
    const result = explicitResolution(row.event, row.market);
    const item = {
      ticker: row.ticker,
      title: row.market.title || row.market.subtitle || row.event.title || "Untitled event",
      topic: classifyTopic(row.event, row.market),
      last_status: row.market.status || row.event.status || "unknown",
      resolution: result || existing?.resolution || "",
      first_tracked_at_utc: existing?.first_tracked_at_utc || now,
      last_observed_at_utc: now,
      source_url: `${document.getElementById("api-host").value}/markets/${encodeURIComponent(row.ticker)}`,
      resolved: Boolean(result) || Boolean(existing?.resolved),
    };
    const next = existing ? tracked.map((value) => value.ticker === row.ticker ? item : value) : [...tracked, item];
    writeTrackedEvents(next);
    renderTrackedEvents();
  }

  function renderMarketTable() {
    const tbody = document.getElementById("events-table-body");
    if (!tbody) return;
    const filter = document.getElementById("topic-filter")?.value || "all";
    const markets = flattenMarkets(appState.liveEvents).filter((row) => filter === "all" || classifyTopic(row.event, row.market) === filter);
    const topicOrder = ["NBA", "NFL", "NCAA college football", "NCAA men's basketball", "NCAA women's basketball", "Other / unclassified"];
    markets.sort((left, right) => {
      const topicDelta = topicOrder.indexOf(classifyTopic(left.event, left.market)) - topicOrder.indexOf(classifyTopic(right.event, right.market));
      if (topicDelta) return topicDelta;
      const leftTitle = left.event.title || left.market.title || left.ticker || "";
      const rightTitle = right.event.title || right.market.title || right.ticker || "";
      return String(leftTitle).localeCompare(String(rightTitle));
    });
    appState.markets = flattenMarkets(appState.liveEvents);
    if (!markets.length) {
      tbody.innerHTML = `<tr><td colspan="9"><div class="empty-state"><strong>No events match this filter</strong><p>Unclassified markets are not guessed into a sports category.</p></div></td></tr>`;
      updateMarketSelector();
      renderTrackedEvents();
      return;
    }
    tbody.innerHTML = markets.map(({ event, market, ticker }, index) => {
      const bid = summaryPrice(market, ["yes_bid_dollars", "yes_bid"], false);
      const ask = summaryPrice(market, ["yes_ask_dollars", "yes_ask"], false);
      const status = market.status || event.status || "unknown";
      const result = explicitResolution(event, market) || "—";
      const source = ticker ? `${document.getElementById("api-host").value}/markets/${encodeURIComponent(ticker)}` : document.getElementById("api-host").value;
      const isTracked = readTrackedEvents().some((item) => item.ticker === ticker);
      return `<tr class="event-row" data-ticker="${esc(ticker)}"><td>${esc(classifyTopic(event, market))}</td><td><strong>${esc(market.title || market.subtitle || event.title)}</strong></td><td>${esc(status)}</td><td class="ticker">${esc(ticker || "—")}</td><td>${fmtMoney(bid)} / ${fmtMoney(ask)}</td><td>${esc(result || "—")}</td><td><a href="${esc(source)}" target="_blank" rel="noopener noreferrer">API source ↗</a></td><td><button type="button" class="button secondary select-market" data-market-index="${index}" ${ticker ? "" : "disabled"}>View book</button></td><td><button type="button" class="button secondary track-market" data-market-index="${index}" ${ticker ? "" : "disabled"}>${isTracked ? "Tracking" : "Track"}</button></td></tr>`;
    }).join("");
    document.querySelectorAll(".select-market").forEach((button) => button.addEventListener("click", () => {
      const index = Number(button.dataset.marketIndex);
      const row = markets[index];
      if (row?.ticker) {
        const select = document.getElementById("market-select");
        select.value = row.ticker;
        onMarketSelected();
      }
    }));
    document.querySelectorAll(".track-market").forEach((button) => button.addEventListener("click", () => {
      const index = Number(button.dataset.marketIndex);
      trackMarket(markets[index]);
    }));
    updateMarketSelector();
    renderTrackedEvents();
  }

  function updateMarketSelector() {
    const select = document.getElementById("market-select");
    if (!select) return;
    const previous = select.value || appState.activeTicker;
    const rows = appState.markets.filter((row) => row.ticker);
    select.innerHTML = rows.length
      ? rows.map((row) => `<option value="${esc(row.ticker)}">${esc(row.ticker)} · ${esc(row.market.title || row.market.subtitle || row.event.title)}</option>`).join("")
      : `<option value="">No market selected</option>`;
    if (rows.some((row) => row.ticker === previous)) select.value = previous;
    else if (rows.length) select.value = rows[0].ticker;
    appState.activeTicker = select.value || "";
    const start = document.getElementById("start-poll");
    if (start) start.disabled = !appState.activeTicker;
  }

  function levelsFrom(raw, dollarsDefault) {
    if (!Array.isArray(raw)) return [];
    return raw.map((entry) => {
      let price;
      let size;
      let isDollars = dollarsDefault;
      if (Array.isArray(entry)) [price, size] = entry;
      else if (entry && typeof entry === "object") {
        price = entry.price_dollars ?? entry.price ?? entry.yes_price_dollars ?? entry.yes_price;
        size = entry.quantity ?? entry.contracts ?? entry.size ?? entry.count;
        if (entry.price_dollars !== undefined || entry.yes_price_dollars !== undefined) isDollars = true;
      }
      const normalizedPrice = valueToDollars(price, isDollars);
      const quantity = Number(size);
      if (normalizedPrice === null || !Number.isFinite(quantity) || quantity < 0) return null;
      return { price: normalizedPrice, quantity };
    }).filter(Boolean);
  }

  function normalizeBook(payload, market) {
    const root = payload?.data || payload?.result || payload;
    const book = root?.orderbook_fp || root?.orderbook || root?.book || root;
    const isFixedPoint = Boolean(root?.orderbook_fp || root?.orderbook_fp?.yes_dollars || book?.yes_dollars);
    const yesRaw = book?.yes_dollars ?? book?.yes ?? book?.yes_bids ?? [];
    const noRaw = book?.no_dollars ?? book?.no ?? book?.no_bids ?? [];
    const yes = levelsFrom(yesRaw, isFixedPoint || book?.yes_dollars !== undefined).sort((a, b) => b.price - a.price);
    const no = levelsFrom(noRaw, isFixedPoint || book?.no_dollars !== undefined).sort((a, b) => b.price - a.price);
    let bid = yes.length ? yes[0].price : summaryPrice(market, ["yes_bid_dollars", "yes_bid"]);
    let ask = no.length ? 1 - no[0].price : summaryPrice(market, ["yes_ask_dollars", "yes_ask"]);
    if (bid !== null && bid !== undefined && bid > 1) bid = null;
    if (ask !== null && ask !== undefined && ask > 1) ask = null;
    let price = null;
    let method = "";
    if (bid !== null && ask !== null && bid <= ask) {
      price = (bid + ask) / 2;
      method = "YES bid/ask midpoint";
    } else if (summaryPrice(market, ["last_price_dollars", "last_price"]) !== null) {
      price = summaryPrice(market, ["last_price_dollars", "last_price"]);
      method = "last price";
    } else if (bid !== null) {
      price = bid;
      method = "best YES bid";
    } else if (ask !== null) {
      price = ask;
      method = "best YES ask (derived from NO bid)";
    }
    const rows = [
      ...yes.map((level) => ({ side: "YES bid", price: level.price, quantity: level.quantity })),
      ...no.map((level) => ({ side: "YES ask (from NO bid)", price: 1 - level.price, quantity: level.quantity })),
    ].sort((a, b) => a.price - b.price);
    return { bid, ask, price, method, yes, no, rows, raw: payload };
  }

  function selectedMarket() {
    const ticker = document.getElementById("market-select")?.value;
    return appState.markets.find((row) => row.ticker === ticker) || null;
  }

  function getHistory(ticker) {
    try {
      const value = JSON.parse(localStorage.getItem(`zencoryx.market.${ticker}`) || "[]");
      return Array.isArray(value) ? value.filter((sample) => Number.isFinite(sample.ts) && Number.isFinite(sample.price)) : [];
    } catch (_) { return []; }
  }

  function saveSample(ticker, sample) {
    if (!ticker) return [];
    const values = getHistory(ticker);
    const previous = values[values.length - 1];
    values.push(sample);
    const keepAfter = Date.now() - 7 * 24 * 60 * 60 * 1000;
    const filtered = values.filter((row) => row.ts >= keepAfter).slice(-25000);
    try { localStorage.setItem(`zencoryx.market.${ticker}`, JSON.stringify(filtered)); } catch (_) { /* Browser storage may be disabled/full. */ }
    if (previous && Math.abs(sample.price - previous.price) >= 0.10) {
      appState.alerts.unshift({ ticker, before: previous.price, after: sample.price, delta: sample.price - previous.price, ts: sample.ts, source: sample.source });
      appState.alerts = appState.alerts.slice(0, 30);
      try { localStorage.setItem(JUMP_ALERTS_KEY, JSON.stringify(appState.alerts)); } catch (_) { /* Browser storage may be disabled/full. */ }
      renderJumpAlerts();
    }
    return filtered;
  }

  function currentRangeSamples(samples) {
    const range = Number(document.getElementById("time-range")?.value || 900);
    const cutoff = Date.now() - range * 1000;
    return samples.filter((sample) => sample.ts >= cutoff);
  }

  function drawChart() {
    const canvas = document.getElementById("price-chart");
    const placeholder = document.getElementById("chart-placeholder");
    if (!canvas || !placeholder) return;
    const ticker = document.getElementById("market-select")?.value;
    const samples = currentRangeSamples(ticker ? getHistory(ticker) : []);
    const context = canvas.getContext("2d");
    if (!context) return;
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const width = Math.max(300, rect.width);
    const height = 260;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    context.setTransform(dpr, 0, 0, dpr, 0, 0);
    context.clearRect(0, 0, width, height);
    if (!samples.length) {
      canvas.style.display = "none";
      placeholder.style.display = "grid";
      return;
    }
    canvas.style.display = "block";
    placeholder.style.display = "none";
    const left = 48, right = width - 14, top = 14, bottom = height - 32;
    context.font = "10px ui-sans-serif,system-ui,sans-serif";
    context.strokeStyle = "#e8edf4";
    context.lineWidth = 1;
    context.fillStyle = "#7a879b";
    for (let i = 0; i <= 4; i++) {
      const y = top + (bottom - top) * i / 4;
      const value = 1 - i / 4;
      context.beginPath(); context.moveTo(left, y); context.lineTo(right, y); context.stroke();
      context.fillText(`$${value.toFixed(2)}`, 3, y + 3);
    }
    const minTs = Date.now() - Number(document.getElementById("time-range")?.value || 900) * 1000;
    const maxTs = Date.now();
    context.fillStyle = "#7a879b";
    for (let i = 0; i <= 3; i++) {
      const x = left + (right - left) * i / 3;
      const stamp = new Date(minTs + (maxTs - minTs) * i / 3);
      context.beginPath(); context.moveTo(x, top); context.lineTo(x, bottom); context.stroke();
      context.fillText(stamp.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), x - 22, height - 9);
    }
    context.beginPath();
    samples.forEach((sample, index) => {
      const x = left + Math.max(0, Math.min(1, (sample.ts - minTs) / (maxTs - minTs))) * (right - left);
      const y = top + (1 - Math.max(0, Math.min(1, sample.price))) * (bottom - top);
      if (index === 0) context.moveTo(x, y); else context.lineTo(x, y);
    });
    context.strokeStyle = "#2463eb";
    context.lineWidth = 2.3;
    context.lineJoin = "round";
    context.stroke();
    const last = samples[samples.length - 1];
    const x = left + Math.max(0, Math.min(1, (last.ts - minTs) / (maxTs - minTs))) * (right - left);
    const y = top + (1 - last.price) * (bottom - top);
    context.fillStyle = "#2463eb";
    context.beginPath(); context.arc(x, y, 4, 0, Math.PI * 2); context.fill();
  }

  function renderBook(book, sourceUrl, ticker) {
    const tbody = document.getElementById("book-table-body");
    const caption = document.getElementById("book-caption");
    const source = document.getElementById("book-source");
    const pill = document.getElementById("book-status-pill");
    if (!tbody) return;
    if (!book.rows.length) {
      tbody.innerHTML = `<tr><td colspan="4"><div class="empty-state"><strong>Order-book levels unavailable</strong><p>The response contained no recognized YES/NO depth values.</p></div></td></tr>`;
    } else {
      tbody.innerHTML = book.rows.slice(0, 50).map((row) => `<tr><td>${esc(row.side)}</td><td>${fmtMoney(row.price)}</td><td>${Number(row.quantity).toLocaleString()}</td><td><a href="${esc(sourceUrl)}" target="_blank" rel="noopener noreferrer">API source ↗</a></td></tr>`).join("");
    }
    if (caption) caption.textContent = `Current ${book.method || "price unavailable"}; quantities shown only when supplied by the API.`;
    if (source) source.innerHTML = `Source: <a href="${esc(sourceUrl)}" target="_blank" rel="noopener noreferrer">${esc(ticker)} order-book endpoint ↗</a>`;
    if (pill) pill.innerHTML = statusPill(book.price === null ? "BOOK / NO PRICE" : "BOOK UPDATED", book.price === null ? "blocked" : "ok");
    drawChart();
  }

  async function fetchOrderBook(ticker) {
    const base = document.getElementById("api-host")?.value;
    if (!base || !ticker) return;
    const url = `${base}/markets/${encodeURIComponent(ticker)}/orderbook?depth=100`;
    if (appState.requestController) appState.requestController.abort();
    const controller = new AbortController();
    appState.requestController = controller;
    const timeout = window.setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(url, { method: "GET", mode: "cors", credentials: "omit", cache: "no-store", signal: controller.signal, headers: { "Accept": "application/json" } });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const payload = await response.json();
      const selected = selectedMarket();
      const book = normalizeBook(payload, selected?.market || {});
      if (book.price !== null && book.price !== undefined) {
        const sample = { ts: Date.now(), price: book.price, method: book.method, source: url };
        saveSample(ticker, sample);
      }
      renderBook(book, url, ticker);
      const status = document.getElementById("events-status");
      if (status) status.textContent = `Order book refreshed ${new Date().toLocaleTimeString()}; source payload not independently archived. Browser history is local only.`;
    } catch (error) {
      const status = document.getElementById("events-status");
      if (status) status.textContent = `Order-book request failed: ${error.name === "AbortError" ? "timeout or cancelled" : error.message}. No price was recorded. Check CORS, endpoint schema, and network availability.`;
      const pill = document.getElementById("book-status-pill");
      if (pill) pill.innerHTML = statusPill("REQUEST FAILED", "danger");
    } finally {
      window.clearTimeout(timeout);
      if (appState.requestController === controller) appState.requestController = null;
    }
  }

  function renderJumpAlerts() {
    const container = document.getElementById("jump-alerts");
    if (!container) return;
    if (!appState.alerts.length) {
      container.innerHTML = `<div class="empty-state"><strong>No price-jump records</strong><p>Moves can only be detected after at least two price observations.</p></div>`;
      return;
    }
    container.innerHTML = appState.alerts.map((alert) => {
      const sourceUrl = safeHttpsUrl(alert.source);
      return `<article class="jump-item"><strong>${esc(alert.ticker)} · ${alert.delta >= 0 ? "+" : "−"}${fmtMoney(Math.abs(alert.delta))} (${fmtMoney(alert.before)} → ${fmtMoney(alert.after)})</strong><span>${esc(dateText(new Date(alert.ts).toISOString()))} · possible move; causal source not verified · <a href="${esc(sourceUrl)}" target="_blank" rel="noopener noreferrer">market endpoint ↗</a></span></article>`;
    }).join("");
  }

  async function refreshEvents() {
    const base = document.getElementById("api-host")?.value;
    const statusSelect = document.getElementById("market-status")?.value || "open";
    const status = document.getElementById("events-status");
    const button = document.getElementById("refresh-events");
    if (!base || !status) return;
    const url = `${base}/events?status=${encodeURIComponent(statusSelect)}&with_nested_markets=true&limit=100`;
    button.disabled = true;
    status.textContent = `Requesting ${statusSelect} demo events…`;
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch(url, { method: "GET", mode: "cors", credentials: "omit", cache: "no-store", signal: controller.signal, headers: { "Accept": "application/json" } });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const payload = await response.json();
      appState.liveEvents = normalizeEventPayload(payload);
      updateTrackedEventsFromSnapshot(flattenMarkets(appState.liveEvents));
      renderMarketTable();
      status.textContent = `Received ${appState.liveEvents.length} event records at ${new Date().toLocaleString()}. This browser response has not been independently verified or stored centrally.`;
      const pill = document.querySelector("#app .panel-header .pill");
      if (pill) pill.outerHTML = statusPill(`${appState.liveEvents.length} EVENTS RECEIVED`, "ok");
    } catch (error) {
      appState.liveEvents = [];
      appState.markets = [];
      renderMarketTable();
      status.textContent = `Event request failed: ${error.name === "AbortError" ? "timeout or cancelled" : error.message}. No market values were shown. The endpoint path, CORS policy, or host may be unavailable.`;
      const pill = document.querySelector("#app .panel-header .pill");
      if (pill) pill.outerHTML = statusPill("REQUEST FAILED", "danger");
    } finally {
      window.clearTimeout(timeout);
      button.disabled = false;
    }
  }

  function onMarketSelected() {
    const select = document.getElementById("market-select");
    appState.activeTicker = select?.value || "";
    drawChart();
    const start = document.getElementById("start-poll");
    if (start) start.disabled = !appState.activeTicker;
    const stop = document.getElementById("stop-poll");
    if (stop) stop.disabled = !appState.pollTimer;
  }

  function startPolling() {
    stopPolling();
    const ticker = document.getElementById("market-select")?.value;
    if (!ticker) return;
    appState.activeTicker = ticker;
    const interval = Number(document.getElementById("poll-rate")?.value || 5) * 1000;
    fetchOrderBook(ticker);
    appState.pollTimer = window.setInterval(() => {
      if (document.getElementById("market-select")?.value !== ticker) {
        stopPolling();
        return;
      }
      fetchOrderBook(ticker);
    }, interval);
    document.getElementById("start-poll").disabled = true;
    document.getElementById("stop-poll").disabled = false;
  }

  function stopPolling() {
    if (appState.pollTimer) window.clearInterval(appState.pollTimer);
    appState.pollTimer = null;
    const start = document.getElementById("start-poll");
    const stop = document.getElementById("stop-poll");
    if (start) start.disabled = !document.getElementById("market-select")?.value;
    if (stop) stop.disabled = true;
  }

  function bindEventControls() {
    document.getElementById("refresh-events")?.addEventListener("click", refreshEvents);
    document.getElementById("topic-filter")?.addEventListener("change", renderMarketTable);
    document.getElementById("market-select")?.addEventListener("change", onMarketSelected);
    document.getElementById("start-poll")?.addEventListener("click", startPolling);
    document.getElementById("stop-poll")?.addEventListener("click", stopPolling);
    document.getElementById("time-range")?.addEventListener("change", drawChart);
    document.getElementById("api-host")?.addEventListener("change", () => {
      stopPolling();
      appState.liveEvents = [];
      appState.markets = [];
      renderMarketTable();
      const status = document.getElementById("events-status");
      if (status) status.textContent = "Host changed. Refresh events to request a new snapshot.";
    });
    window.addEventListener("resize", drawChart);
  }

  async function loadStrategies() {
    const manifest = await loadJson("./data/site/signal-desk/strategies/manifest.json", { strategies: [] });
    const registrations = await Promise.all((manifest.strategies || []).map(async (item) => {
      const detail = await loadJson(`./data/site/signal-desk/${item.path}`, null);
      return { ...item, detail };
    }));
    appState.strategies = registrations;
  }

  async function init() {
    const page = document.body.dataset.page || "overview";
    renderHeader(page);
    renderFooter();
    const [sourcesData, requirementsData, picksData] = await Promise.all([
      loadJson("./data/site/signal-desk/official_sources.json", { sources: [] }),
      loadJson("./data/site/signal-desk/requirements.json", { requirements: [] }),
      loadJson("./data/site/signal-desk/picks.json", { picks: [] }),
    ]);
    appState.sources = sourcesData.sources || [];
    appState.sourceById = new Map(appState.sources.map((source) => [source.id, source]));
    appState.requirements = requirementsData.requirements || [];
    appState.picks = picksData.picks || [];
    await loadStrategies();
    const renderers = {
      overview: renderOverview,
      events: renderEventShell,
      projection: renderProjection,
      betting: renderBetting,
      strategies: renderStrategies,
      portfolio: renderPortfolio,
      injuries: renderInjuries,
      research: renderResearch,
      sources: renderSources,
      suggestions: renderSuggestions,
      review: renderReview,
    };
    (renderers[page] || renderOverview)();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init, { once: true });
  else init();
})();
