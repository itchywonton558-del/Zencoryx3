/* Daily edge board.
 *
 * Reads ONE document — data/edge_board.json, written by `python -m edgeboard
 * build` on a GitHub runner — and renders it. The page never invents a price,
 * an expected value, or a verdict: a field absent from the document renders
 * as "—". The DraftKings column is blank because the document says
 * status=unavailable; this page keeps it blank.
 */
(function () {
  "use strict";

  const state = { doc: null };

  const num = (v, digits) =>
    v === null || v === undefined || Number.isNaN(Number(v))
      ? "—"
      : Number(v).toFixed(digits === undefined ? 0 : digits);
  const cents = (v) =>
    v === null || v === undefined || Number.isNaN(Number(v))
      ? "—"
      : (Number(v) >= 0 ? "+" : "") + Number(v).toFixed(2) + "¢";
  const pct = (v) =>
    v === null || v === undefined || Number.isNaN(Number(v))
      ? "—"
      : (Number(v) * 100).toFixed(1) + "%";
  const dollars = (v) =>
    v === null || v === undefined || Number.isNaN(Number(v))
      ? "—"
      : "$" + (Number(v) / 100).toFixed(2);
  // Capture quote fields are already dollars per contract. Do not pass them
  // through dollars(), which is exclusively for integer/float cent values.
  const contractPrice = (v) =>
    v === null || v === undefined || Number.isNaN(Number(v))
      ? "—"
      : "$" + Number(v).toFixed(2);
  const short = (v, n) => (!v ? "—" : v.length > (n || 14) ? v.slice(0, n) + "…" : v);

  function clock(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return d.toISOString().replace("T", " ").replace(".000Z", "Z").replace("Z", " UTC");
  }

  function verdictBadge(v) {
    if (v === "published") return Z.badge("VERIFIED", "published");
    if (v === "candidate") return Z.badge("MIXED", "candidate");
    return Z.badge("BLOCKED", "blocked");
  }

  function gateBadges(gates) {
    const wrap = Z.el("span", {});
    const order = ["G1_sample", "G2_positive_pnl", "G3_bootstrap_ci",
                   "G4_chrono_split", "G5_topic_concentration"];
    order.forEach((k) => {
      const raw = gates && gates[k];
      if (!raw) return;
      // Strategy gates arrive as {status, detail}; signal-level measured gates
      // arrive as plain status strings. Render both without inventing detail.
      const st = typeof raw === "string" ? raw : raw.status;
      const detail = typeof raw === "string" ? raw : (raw.detail || raw.status || "");
      const cls = st === "pass" ? "pass" : st === "fail" ? "fail" : "neutral";
      wrap.appendChild(Z.el("span", {
        class: "badge " + cls,
        text: k.split("_")[0] + (st === "pass" ? "" : "·" + String(st || "?").slice(0, 4)),
        title: detail,
      }));
      wrap.appendChild(document.createTextNode(" "));
    });
    return wrap;
  }

  function signalCell(s) {
    const box = Z.el("span", {});
    box.appendChild(Z.el("span", { class: "mono small", text: s.spec_id }));
    if (s.reason) box.appendChild(Z.el("div", { class: "sub", text: s.reason }));
    return box;
  }

  function blockersCell(s) {
    if (!s.blockers || !s.blockers.length) return "—";
    const box = Z.el("span", {});
    s.blockers.forEach((b, i) => {
      box.appendChild(Z.el("span", {
        class: "badge fail",
        text: b.code,
        title: b.detail || "",
      }));
      if (i < s.blockers.length - 1) box.appendChild(document.createTextNode(" "));
    });
    return box;
  }

  function evCell(s) {
    if (!s.ev) return "—";
    const box = Z.el("span", {});
    box.appendChild(Z.el("span", {
      class: "badge " + (s.ev.ev_cents >= 1 ? "pass" : "fail"),
      text: cents(s.ev.ev_cents),
      title: "p_win " + pct(s.ev.p_win) + " at ask " + s.ev.entry_ask_cents +
             "¢ → win leg " + s.ev.win_leg_cents + "¢ − lose leg " +
             s.ev.lose_leg_cents + "¢ − fee " + s.ev.fee_cents + "¢",
    }));
    return box;
  }

  function sourceCell(row) {
    const url = row.source && row.source.api_market_url;
    if (!url) return Z.badge("UNVERIFIED", "no source");
    return Z.link(url, "exchange", "");
  }

  function renderStats(doc) {
    const t = doc.totals || {};
    const f = (doc.capture && doc.capture.freshness) || {};
    Z.stats(Z.q("board-stats"), [
      { label: "Markets evaluated", value: t.markets_evaluated,
        sub: "observed capture" },
      { label: "Signals fired", value: t.signals_fired,
        sub: t.rows_without_signal + " rows with no signal" },
      { label: "Published", value: t.published_rows,
        sub: "bet surface" + (t.published_rows ? "" : " — empty by gates"),
        tone: t.published_rows ? "" : "muted" },
      { label: "Candidates", value: t.candidate_rows, sub: "watchlist" },
      { label: "Strategies robust", value: t.strategies_robust + " / " + t.strategies,
        sub: "Bonferroni k=" + (doc.replay && doc.replay.k_strategies) },
      { label: "Capture age", value: f.age_minutes === undefined ? "—" : f.age_minutes + "m",
        sub: "fresh ≤ " + f.limit_minutes + "m",
        tone: f.fresh ? "" : "muted" },
      { label: "DraftKings price", value: "blank",
        sub: "player-prop bets blocked (F-2)" },
      { label: "Player props", value: t.player_props_evaluated,
        sub: (t.player_props_published || 0) + " published · exact DK match required" },
      { label: "Data class", value: doc.data_class || "—",
        sub: "replay: RECORDED-REPLAY" },
    ]);
  }

  function renderBanner(doc) {
    const t = doc.totals || {};
    const host = Z.q("verdict-banner");
    if (t.published_rows > 0) {
      Z.banner(host, {
        tone: "",
        title: t.published_rows + " row(s) cleared every gate",
        text: "Each published row passed the exchange row checks, the price test at the current ask, " +
              "G1–G5, and the Bonferroni bound. This is not a DraftKings-qualified player-prop bet; " +
              "prop signals remain blocked while that exact price is unavailable.",
      });
      return;
    }
    // Count blockers across all fired signals for an honest headline.
    const counts = {};
    (doc.rows || []).forEach((r) => (r.signals || []).forEach((s) => {
      (s.blockers || []).forEach((b) => { counts[b.code] = (counts[b.code] || 0) + 1; });
    }));
    const items = Object.keys(counts).sort((a, b) => counts[b] - counts[a])
      .slice(0, 8).map((k) => k + " × " + counts[k]);
    Z.banner(host, {
      tone: "blocked",
      title: "Nothing published today — the gates said no",
      text: "0 rows cleared every exchange gate. A signal must beat the current ask AND its " +
            "strategy must be robust after multiple-testing correction. Player props additionally " +
            "require an exact DraftKings match and stay blocked while it is unavailable. Blockers:",
      items: items,
    });
  }

  function renderPublished(doc) {
    const rows = [];
    (doc.rows || []).forEach((r) => (r.signals || []).forEach((s) => {
      if (s.verdict === "published") rows.push({ r: r, s: s });
    }));
    Z.table(Z.q("published-table"), {
      empty: "No row cleared every gate today. The publish list stays empty rather than " +
             "weakening the gates — see the robustness critique below.",
      columns: [
        { label: "Market", render: (x) => {
          const box = Z.el("span", {});
          box.appendChild(Z.el("div", { text: x.r.title || x.r.ticker }));
          box.appendChild(Z.el("div", { class: "sub mono", text: short(x.r.ticker, 42) }));
          return box;
        }},
        { label: "League", key: "league" },
        { label: "Signal", render: (x) => signalCell(x.s) },
        { label: "Entry", render: (x) =>
          (x.s.entry_side || "—").toUpperCase() + " @ " + dollars(x.s.entry_ask_cents) },
        { label: "EV vs ask", num: true, render: (x) => evCell(x.s) },
        { label: "Measured", render: (x) =>
          "p=" + pct(x.s.measured && x.s.measured.win_rate) +
          " · n=" + (x.s.measured ? x.s.measured.n_graded : "—") },
        { label: "Source", render: (x) => sourceCell(x.r) },
      ],
      rows: rows,
    });
  }

  function renderCandidates(doc) {
    const rows = [];
    (doc.rows || []).forEach((r) => (r.signals || []).forEach((s) => {
      if (s.verdict === "candidate") rows.push({ r: r, s: s });
    }));
    Z.table(Z.q("candidate-table"), {
      empty: "No watchlist rows: either no signal fired, the price test failed, or no " +
             "strategy is currently promising (G1–G5 all pass).",
      columns: [
        { label: "Market", render: (x) => {
          const box = Z.el("span", {});
          box.appendChild(Z.el("div", { text: x.r.title || x.r.ticker }));
          box.appendChild(Z.el("div", { class: "sub mono", text: short(x.r.ticker, 42) }));
          return box;
        }},
        { label: "Signal", render: (x) => signalCell(x.s) },
        { label: "Entry", render: (x) =>
          (x.s.entry_side || "—").toUpperCase() + " @ " + dollars(x.s.entry_ask_cents) },
        { label: "EV vs ask", num: true, render: (x) => evCell(x.s) },
        { label: "Why not published", render: (x) => blockersCell(x.s) },
        { label: "Source", render: (x) => sourceCell(x.r) },
      ],
      rows: rows,
    });
  }

  function renderSignals(doc) {
    const rows = [];
    (doc.rows || []).forEach((r) => (r.signals || []).forEach((s) => {
      if (s.fired) rows.push({ r: r, s: s });
    }));
    Z.table(Z.q("signal-table"), {
      empty: "No frozen signal fired on any observed market at this capture.",
      columns: [
        { label: "Ticker", mono: true, render: (x) => short(x.r.ticker, 40) },
        { label: "League", key: "league", render: (x) => x.r.league },
        { label: "Strategy", render: (x) => signalCell(x.s) },
        { label: "Verdict", render: (x) => verdictBadge(x.s.verdict) },
        { label: "EV", num: true, render: (x) => evCell(x.s) },
        { label: "Gates", render: (x) => gateBadges(x.s.measured && x.s.measured.gates) },
        { label: "Blockers", render: (x) => blockersCell(x.s) },
        { label: "Source", render: (x) => sourceCell(x.r) },
      ],
      rows: rows,
    });
  }

  function renderLeagueCoverage(doc) {
    Z.table(Z.q("league-coverage-table"), {
      empty: "No league-coverage document was generated.",
      columns: [
        { label: "League", key: "label" },
        { label: "Observed open", num: true, key: "capture_markets" },
        { label: "Selected", num: true, key: "selected_markets" },
        { label: "Selected games", num: true, key: "games" },
        { label: "Selected props", num: true, key: "player_props" },
        { label: "Published", num: true, key: "published_rows" },
        { label: "Series evidence", render: (r) => {
          const rows = r.series || [];
          if (!rows.length) return "—";
          return rows.map((s) => (s.series_ticker || "?") + ": " +
            (s.exists === true ? "found" : s.exists === false ? "absent" : "unknown") +
            (s.http_status ? " (HTTP " + s.http_status + ")" : "")).join(", ");
        }},
        { label: "Coverage status", render: (r) =>
          Z.badge(r.status || "UNVERIFIED", r.verified === true ? "sourced" : "unverified") +
          (r.flag ? " " + r.flag : "") },
        { label: "Source", render: (r) => r.source_url
          ? Z.link(r.source_url, "market", "")
          : Z.badge("UNVERIFIED", "blank") },
      ],
      rows: doc.league_coverage || [],
    });
  }

  function renderMarkets(doc) {
    Z.table(Z.q("market-table"), {
      empty: "Capture has no markets.",
      columns: [
        { label: "Market", render: (r) => {
          const box = Z.el("span", {});
          box.appendChild(Z.el("div", { text: r.title || r.ticker }));
          box.appendChild(Z.el("div", { class: "sub mono", text: short(r.ticker, 40) }));
          return box;
        }},
        { label: "League", key: "league" },
        { label: "Kind", key: "kind" },
        { label: "YES bid/ask", num: true, render: (r) => {
          const q = r.quote || {};
          return contractPrice(q.yes_bid) + " / " + contractPrice(q.yes_ask);
        }},
        { label: "Spread", num: true, render: (r) => {
          const s = r.quote && r.quote.spread;
          return s === null || s === undefined ? "—" : (Number(s) * 100).toFixed(0) + "¢";
        }},
        { label: "Ask size", num: true, render: (r) => num(r.quote && r.quote.yes_ask_size) },
        { label: "OI", num: true, render: (r) => num(r.quote && r.quote.open_interest) },
        { label: "Depth (Y/N)", num: true, render: (r) =>
          r.liquidity ? num(r.liquidity.depth_yes) + " / " + num(r.liquidity.depth_no) : "—" },
        { label: "Signals", num: true, render: (r) => (r.signals || []).length },
        { label: "Verdict", render: (r) => verdictBadge(r.verdict) },
        { label: "Closes", render: (r) => clock(r.close_time) },
        { label: "Source", render: sourceCell },
      ],
      rows: doc.rows || [],
    });
  }

  function renderStrategies(doc) {
    Z.table(Z.q("strategy-table"), {
      empty: "No strategies loaded.",
      columns: [
        { label: "Spec", render: (s) => {
          const box = Z.el("span", {});
          box.appendChild(Z.el("div", { class: "mono", text: s.id }));
          box.appendChild(Z.el("div", { class: "sub", text: s.title || "" }));
          if (s.post_hoc_variant_note)
            box.appendChild(Z.el("div", { class: "sub", text: "post-hoc variant (see spec)" }));
          return box;
        }},
        { label: "Frozen", render: (s) => clock(s.frozen_at) },
        { label: "SHA-256", mono: true, render: (s) => short(s.spec_sha256, 12) },
        { label: "Graded", num: true, key: "n_graded" },
        { label: "Net after fees", num: true, render: (s) => cents(s.net_pnl_cents) },
        { label: "Win rate", num: true, render: (s) => pct(s.win_rate) },
        { label: "Gates", render: (s) => gateBadges(s.gates) },
        { label: "Bonferroni LB", num: true, render: (s) => {
          const p = s.promotion || {};
          return cents(p.bonferroni_lb) + (p.bonferroni_k ? " (k=" + p.bonferroni_k + ")" : "");
        }},
        { label: "Status", render: (s) => {
          const p = s.promotion || {};
          if (p.robust_to_multiple_testing) return Z.badge("VERIFIED", "robust");
          if (p.promising) return Z.badge("MIXED", "promising");
          return Z.badge("BLOCKED", "not promoted");
        }},
      ],
      rows: doc.strategies || [],
    });
  }

  async function load() {
    try {
      const doc = await Z.data("edge_board.json");
      state.doc = doc;
      const f = (doc.capture && doc.capture.freshness) || {};
      Z.q("board-badge").className = "badge verified";
      Z.q("board-badge").textContent = "built " + clock(doc.generated_at);
      const capBadge = Z.q("capture-badge");
      capBadge.className = "badge " + (f.fresh ? "verified" : "danger");
      capBadge.textContent = "capture " + (f.verdict || "?") + " (" +
        (f.age_minutes === undefined ? "?" : f.age_minutes + "m") + ")";
      Z.q("board-note").textContent =
        "capture " + ((doc.capture && doc.capture.generated_at) || "?") +
        " · replay k=" + ((doc.replay && doc.replay.k_strategies) || "?") +
        " · inputs " + short((doc.replay && doc.replay.inputs &&
          doc.replay.inputs.sha256) || "", 12);
      renderStats(doc);
      renderBanner(doc);
      renderPublished(doc);
      renderCandidates(doc);
      renderSignals(doc);
      renderLeagueCoverage(doc);
      renderMarkets(doc);
      renderStrategies(doc);
      renderFlags(doc);
    } catch (err) {
      Z.fail(Z.q("verdict-banner"), err);
    }
  }

  function renderFlags(doc) {
    const host = Z.q("flag-table");
    const items = [];
    if (doc.draftkings) {
      items.push({ code: doc.draftkings.flag || "F-2",
                   what: "DraftKings price column",
                   detail: doc.draftkings.reason });
    }
    (doc.notes || []).forEach((n, i) => {
      items.push({ code: "N-" + (i + 1), what: "board note", detail: n });
    });
    Z.table(host, {
      empty: "—",
      columns: [
        { label: "Flag", mono: true, key: "code" },
        { label: "What", key: "what" },
        { label: "Detail", key: "detail" },
      ],
      rows: items,
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    Z.renderChrome();
    const btn = Z.q("reload-btn");
    if (btn) btn.addEventListener("click", () => location.reload());
    load();
  });
})();
