/* 9-of-10 board (evidence) — renders data/props_board.json exactly as published.
 *
 * This page never computes a number the document does not carry: a missing cell
 * renders as "—" with its flag. The DraftKings column is blank on purpose (F-02 —
 * no verified DK feed), and the Kalshi column is labelled a secondary reference
 * that never satisfies the beat-the-price gate.
 */
(function () {
  "use strict";

  const state = { doc: null, league: "all" };

  const LEAGUE_NAME = {
    nba: "NBA", nfl: "NFL", ncaaf: "NCAAF", ncaab: "NCAAB-M", ncaawb: "NCAAB-W", wnba: "WNBA",
  };

  function badgeFor(status) {
    const s = String(status || "");
    // These are observed projection evidence, not account-verified picks and not
    // synthetic outcomes.  Unknown badge statuses intentionally use the neutral style.
    if (s === "candidate_9of10") return Z.badge("PROJECTION", "9/10 candidate");
    if (s === "streak_below_9of10") return Z.badge("OBSERVED", "below 9/10");
    return Z.badge("UNVERIFIED", "insufficient evidence");
  }

  function num(v, d) {
    return v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d === undefined ? 0 : d);
  }

  function renderStats(doc) {
    const c = doc.counts || {};
    Z.stats(Z.q("board-stats"), [
      { label: "Prop markets", value: c.prop_markets },
      { label: "9/10 candidates", value: c.candidates_9of10, tone: "ok" },
      { label: "Parlay cards", value: c.parlay_cards },
      { label: "Markets refused by parser", value: c.unmatched_markets },
      { label: "Market prices", value: doc.market_data_class, small: true },
      { label: "Game logs", value: doc.log_data_class, small: true },
      { label: "Market capture", small: true,
        value: doc.market_capture && doc.market_capture.generated_at ? Z.fmt.ts(doc.market_capture.generated_at) : "—",
        sub: doc.market_capture ? (doc.market_capture.data_class || "unknown") + " · " + Z.fmt.short(doc.market_capture.sha256 || "—", 12) : "" },
    ]);
  }

  function captureIsCurrent(doc, capture) {
    const mc = doc.market_capture || {};
    return Boolean(mc.generated_at && capture && capture.generated_at &&
      mc.generated_at === capture.generated_at && mc.data_class === capture.data_class);
  }

  function renderNote(doc, capture) {
    const current = captureIsCurrent(doc, capture);
    const mc = doc.market_capture || {};
    const items = [
      "Candidates are players who cleared this line in ≥9 of their last 10 appeared games — a selection filter, not an edge.",
      "The beat-the-price gate (model number vs the DraftKings price) cannot run while the DK column is blank (F-02).",
      "Preregistration: " + (doc.prereg ? (doc.prereg.strategy_id || "S1_nine_of_ten") + " frozen " + (doc.prereg.frozen_at || "?") : "S1_nine_of_ten"),
    ];
    if (!current) {
      items.unshift("Board capture: " + (mc.generated_at || "missing") + " · current capture: " + (capture && capture.generated_at ? capture.generated_at : "unavailable"));
    }
    Z.banner(Z.q("board-note"), {
      tone: current ? "warn" : "blocked",
      title: current ? "Projection surface — the bet surface stays gated" : "STALE capture — projection rows withheld",
      text: current ? (doc.note || "") : "The committed board was built from a different capture. Rebuild it from the current capture before using any price or candidate row.",
      items,
    });
  }

  function renderFilter() {
    const host = Z.q("league-filter");
    if (!host) return;
    host.textContent = "";
    const leagues = ["all"];
    (state.doc.rows || []).forEach((r) => {
      if (r.league && leagues.indexOf(r.league) === -1) leagues.push(r.league);
    });
    leagues.forEach((lg) => {
      const chip = Z.el("button", {
        class: "chip" + (state.league === lg ? " active" : ""),
        text: lg === "all" ? "All leagues" : (LEAGUE_NAME[lg] || lg),
        onclick: () => { state.league = lg; renderFilter(); renderRows(); renderWindows(); },
      });
      host.appendChild(chip);
    });
  }

  function filteredRows() {
    return (state.doc.rows || []).filter((r) => state.league === "all" || r.league === state.league);
  }

  function renderRows() {
    Z.table(
      Z.q("rows-table"), {
        columns: [
        { label: "Status", render: (r) => badgeFor(r.status) },
        { label: "League", render: (r) => LEAGUE_NAME[r.league] || r.league || "—" },
        { label: "Game", render: (r) => r.game_date || "—" },
        { label: "Player", render: (r) => r.player || "—" },
        { label: "Line", render: (r) => r.line || "—" },
        { label: "Clears", num: true, render: (r) => {
            const ev = r.evidence;
            return ev && ev.games_in_window ? ev.clears + "/" + ev.games_in_window : "—";
          } },
        { label: "Hit rate", num: true, render: (r) => Z.fmt.pct(r.evidence && r.evidence.hit_rate) },
        { label: "Wilson 95% LB", num: true, render: (r) => {
            const w = r.evidence && r.evidence.wilson_95;
            return w ? Z.fmt.pct(w[0]) : "—";
          } },
        { label: "sel p", num: true, render: (r) => {
            const p = r.evidence && r.evidence.selection_noise_p;
            return p === null || p === undefined ? "—" : Number(p).toFixed(3);
          }, sub: (r) => (r.evidence && r.evidence.base_rate) ? "base " + Z.fmt.pct(r.evidence.base_rate, 1) : "base unmeasured" },
        { label: "Model A P(clear)", num: true, render: (r) => Z.fmt.pct(r.model && r.model.a_prob_clear) },
        { label: "Disagreement", num: true, render: (r) => Z.fmt.num(r.model && r.model.disagreement_z),
          sub: () => "estimator B unavailable" },
        { label: "DK price", num: true, render: () => Z.badge("UNVERIFIED", "F-02 blank") },
        { label: "Kalshi ask", num: true, render: (r) => {
            const k = r.prices && r.prices.kalshi;
            return k && k.yes_ask !== null ? Z.fmt.cents(k.yes_ask) : "—";
          }, sub: (r) => {
            const k = r.prices && r.prices.kalshi;
            return k && k.edge_vs_kalshi_ask !== null ? "edge " + Z.fmt.signed(k.edge_vs_kalshi_ask, 3) + " (secondary)" : "secondary ref only";
          } },
        { label: "Source", render: (r) => r.source_url ? Z.link(r.source_url, "market") : Z.badge("UNVERIFIED", "no source") },
      ],
        rows: filteredRows(),
        empty: "No prop markets are captured right now — the board stays empty rather than inventing rows.",
      });
  }

  function renderWindows() {
    const host = Z.q("windows");
    host.textContent = "";
    const cands = filteredRows().filter((r) => r.status === "candidate_9of10" && r.evidence && r.evidence.games);
    if (!cands.length) {
      Z.banner(host, {
        tone: "neutral",
        title: "No 9-of-10 candidates on this slate",
        text: "Either the streaks are below 9 of 10, or the verified game logs for these players are not collected yet. Both are shown in the rows table above.",
      });
      return;
    }
    cands.forEach((r) => {
      host.appendChild(Z.el("h3", { text: r.player + " — " + r.line + " (" + (LEAGUE_NAME[r.league] || r.league) + ", " + (r.game_date || "date n/a") + ")" }));
      Z.table(
        host, {
          columns: [
          { label: "Date", render: (g) => g.date || "—" },
          { label: "Opp", render: (g) => g.opponent || "—" },
          { label: "Stat", num: true, render: (g) => num(g.stat, 1) },
          { label: "Line", render: () => r.line },
          { label: "Cleared", render: (g) => g.cleared ? Z.badge("OBSERVED", "cleared") : Z.badge("OBSERVED", "not cleared") },
          { label: "Box score", render: (g) => g.source_url ? Z.link(g.source_url, "official") : Z.badge("UNVERIFIED", "no link") },
        ],
          rows: r.evidence.games,
          empty: "no games in window",
        });
      host.appendChild(Z.el("p", {
        class: "small muted",
        text: "DNP games excluded from this window: " + (r.evidence.dnp_excluded || 0) +
          " · selection-noise p: " + (r.evidence.selection_noise_p === null || r.evidence.selection_noise_p === undefined
            ? "unmeasured" : Number(r.evidence.selection_noise_p).toFixed(3)) +
          " · streak z vs base: " + (r.evidence.streak_z_vs_base === null || r.evidence.streak_z_vs_base === undefined
            ? "unmeasured" : num(r.evidence.streak_z_vs_base, 2)),
      }));
    });
  }

  function renderParlayCards() {
    const card = (state.doc && state.doc.parlay_card) || {};
    const host = Z.q("parlay-cards");
    host.textContent = "";
    if (!card.cards || !card.cards.length) {
      Z.banner(host, {
        tone: "neutral",
        title: "No card today",
        text: card.no_card_reason || "Fewer than two qualifying candidates on this slate.",
        items: [card.pricing_rule].filter(Boolean),
      });
      return;
    }
    Z.table(
      host, {
        columns: [
        { label: "Legs", render: (c) => c.legs.map((l) => l.player + " " + l.line).join(" + ") },
        { label: "Leg rates", render: (c) => c.legs.map((l) => Z.fmt.pct(l.hit_rate, 0)).join(" × ") },
        { label: "Naive product", num: true, render: (c) => Z.fmt.pct(c.naive_prob, 1) },
        { label: "ρ", num: true, render: (c) => num(c.rho, 3), sub: (c) => "n=" + c.rho_n + " · " + c.rho_source },
        { label: "ρ-priced", num: true, render: (c) => Z.fmt.pct(c.rho_prob, 1),
          sub: (c) => (c.sensitivity || []).map((s) => "ρ" + (s.rho >= 0 ? "+" : "") + s.rho + ":" + Z.fmt.pct(s.prob, 0)).join(" ") },
        { label: "Surface", render: () => Z.badge("SIMULATED", "projection") },
      ],
        rows: card.cards,
        empty: "no cards",
      });
    host.appendChild(Z.el("p", { class: "small muted", text: card.rule || "" }));
    host.appendChild(Z.el("p", { class: "small muted", text: card.pricing_rule || "" }));
  }

  function renderGatesNote() {
    Z.banner(Z.q("gates-note"), {
      tone: "blocked",
      title: "This page is not a bet",
      text: "Publication on the bet surface (picks.html) requires every gate in pipeline/core/gates.py to pass on verified inputs. Today's blockers:",
      items: [
        "G0 observed data: the graded record behind any promoted strategy is still SIMULATED until settlements accumulate from verified finals.",
        "F-02: no verified DraftKings feed — the core posting rule (the numbers must beat the DK price) cannot be evaluated.",
        "Estimator B (RidgeContext) has no verified team advanced-stats feed, so the disagreement headline — the primary confidence signal — stays blank rather than being faked.",
        "Team luck z-scores need verified team results; they are blank, not guessed.",
      ],
    });
  }

  function renderMethodology(doc) {
    const host = Z.q("methodology");
    host.textContent = "";
    const m = doc.methodology || {};
    const fl = doc.flags_legend || {};
    const card = Z.el("div", { class: "card" });
    const ul = Z.el("ul", { class: "prose" });
    [m.rule, m.window, m.dnp, m.clear, m.parlay_pricing].filter(Boolean).forEach((t) => ul.appendChild(Z.el("li", { text: t })));
    card.appendChild(ul);
    const ul2 = Z.el("ul", { class: "prose" });
    Object.entries(fl).forEach(([k, v]) => ul2.appendChild(Z.el("li", { text: k + " — " + v })));
    card.appendChild(Z.el("h3", { text: "Flags" }));
    card.appendChild(ul2);
    host.appendChild(card);
  }

  function renderProvenance(doc) {
    Z.table(
      Z.q("provenance"), {
        columns: [
        { label: "URL", render: (p) => Z.link(p.url, Z.fmt.short(p.url, 72)) },
        { label: "Retrieved", render: (p) => Z.fmt.ts(p.retrieved_at) },
        { label: "SHA-256", mono: true, render: (p) => Z.fmt.short(p.sha256 || "—", 16) },
      ],
        rows: doc.provenance || [],
        empty: "no provenance rows",
      });
  }

  async function start() {
    try {
      const [doc, capture] = await Promise.all([
        Z.data("props_board.json"), Z.data("kalshi_sports.json"),
      ]);
      state.doc = doc;
      renderStats(doc);
      renderNote(doc, capture);
      // Do not render a board whose prices/candidates came from another capture.
      // The Python committed-hash check is the authoritative byte-level gate; this
      // browser check makes a stale deploy visible immediately to a trader.
      if (!captureIsCurrent(doc, capture)) return;
      renderFilter();
      renderRows();
      renderWindows();
      renderParlayCards();
      renderGatesNote();
      renderMethodology(doc);
      renderProvenance(doc);
    } catch (e) {
      Z.fail(Z.q("board-note"), e);
    }
  }

  document.addEventListener("DOMContentLoaded", start);
})();
