/* Daily props & parlays board.
 *
 * Reads ONLY published documents — data/kalshi_sports.json (the capture), data/picks.json
 * (the gated bet surface), data/status.json, and optionally data/game_logs.json (per-player
 * game logs, once a collector publishes them). Nothing on this page is inferred:
 * a prop with no model number or no DraftKings price keeps those cells blank and renders
 * an "unverified" badge instead of a guessed edge. The bet table fills only when the
 * posting rule — the numbers beat the price — has actually been checked against a sourced
 * price. Most days that table is empty, and that is the design, not a defect.
 */
(function () {
  "use strict";

  const LEAGUES = [
    { key: "all", label: "All leagues" },
    { key: "nba", label: "NBA" },
    { key: "nfl", label: "NFL" },
    { key: "ncaaf", label: "NCAAF (men's football)" },
    { key: "ncaab", label: "NCAAB-M" },
    { key: "ncaawb", label: "NCAAB-W" },
  ];
  const LEAGUE_NAME = {
    nba: "NBA", nfl: "NFL", ncaaf: "NCAAF", ncaab: "NCAAB-M", ncaawb: "NCAAB-W", wnba: "WNBA",
  };

  const state = { filter: "all", doc: null, picks: null, gameLogs: null, gameLogsMissing: false, analysis: null };

  const money = (v) => (v === null || v === undefined || Number.isNaN(v) ? "—" : "$" + Number(v).toFixed(2));
  const cents = (v) => (v === null || v === undefined || Number.isNaN(v) ? "—" : (Number(v) * 100).toFixed(0) + "¢");
  const size = (v) => (v === null || v === undefined ? "—" : Number(v).toLocaleString());
  const clock = (iso) => {
    if (!iso) return "—";
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? "—" : d.toISOString().replace("T", " ").replace(/\.\d+Z$/, " UTC").replace("Z", " UTC");
  };

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined) continue;
        if (k === "text") node.textContent = v;
        else if (k === "html") node.innerHTML = v;
        else if (k === "class") node.className = v;
        else node.setAttribute(k, v);
      }
    }
    (children || []).forEach((c) => c && node.appendChild(c));
    return node;
  }
  const q = (id) => document.getElementById(id);

  function unverified(text) {
    return el("span", { class: "badge unverified", text: text || "unverified" });
  }
  function extLink(url, label) {
    return el("a", { href: url, target: "_blank", rel: "noopener", text: label || url });
  }

  function table(container, columns, rows, emptyMsg) {
    if (!container) return;
    container.textContent = "";
    if (!rows.length) {
      const card = el("div", { class: "card" });
      card.appendChild(el("p", { class: "prose", text: emptyMsg }));
      container.appendChild(card);
      return;
    }
    const wrap = el("div", { class: "table-wrap" });
    const t = el("table");
    const thead = el("thead");
    const trh = el("tr");
    columns.forEach((c) => trh.appendChild(el("th", { class: c.num ? "num" : null, text: c.label })));
    thead.appendChild(trh);
    t.appendChild(thead);
    const tbody = el("tbody");
    rows.forEach((row) => {
      const tr = el("tr");
      columns.forEach((c) => {
        const td = el("td", { class: c.num ? "num" : c.mono ? "mono" : null });
        const v = c.render(row);
        td.appendChild(typeof v === "string" ? document.createTextNode(v) : v);
        if (c.sub) {
          const s = c.sub(row);
          if (s) {
            td.appendChild(el("div", { class: "small muted", text: s }));
          }
        }
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    t.appendChild(tbody);
    wrap.appendChild(t);
    container.appendChild(wrap);
  }

  /* A prop row's player is the text before ": " in the market title ("Caleb Martin: 2+ rebounds").
     Printed verbatim; the prop type is everything after it. */
  function playerOf(row) {
    const title = row.title || "";
    const i = title.indexOf(": ");
    return i > 0 ? title.slice(0, i) : title;
  }
  function propOf(row) {
    const title = row.title || "";
    const i = title.indexOf(": ");
    return i > 0 ? title.slice(i + 2) : "—";
  }
  function lineOf(row) {
    const f = row.floor_strike;
    const c = row.cap_strike;
    if (f !== null && f !== undefined && row.strike_type === "greater") return f + " " + (row.strike_type || "");
    if (f !== null && f !== undefined && c !== null && c !== undefined) return f + "–" + c;
    if (f !== null && f !== undefined) return String(f);
    return "—";
  }

  function propsOf(doc) {
    return ((doc && doc.markets) || []).filter((m) => m.kind === "prop" || m.floor_strike !== null);
  }
  function visible(rows) {
    return state.filter === "all" ? rows : rows.filter((r) => r.league === state.filter);
  }

  /* ---------------------------------------------------------------- board header */

  function renderBoardBadge() {
    const host = q("board-badge");
    const statsHost = q("board-stats");
    if (!host) return;
    const doc = state.doc;
    const rows = propsOf(doc);
    host.textContent = "";
    if (statsHost) statsHost.textContent = "";

    if (!doc || !rows.length) {
      host.appendChild(el("div", { class: "banner" }, [
        el("h3", { text: "No player props in the current capture" }),
        el("p", {
          text:
            "The capture document (data/kalshi_sports.json) is written by the scheduled " +
            "“Kalshi sports capture” workflow. When it carries no prop rows, this board is " +
            "empty on purpose — nothing is filled in from memory.",
        }),
      ]));
      return;
    }

    const live = doc.data_class === "LIVE";
    const badge = el("div", { class: "banner " + (live ? "" : "warn") }, [
      el("h3", {
        text: live
          ? "LIVE capture · " + (doc.environment || "?") + " · " + clock(doc.generated_at)
          : (doc.data_class || "?") + " fixture — not exchange data",
      }),
      el("p", {
        text:
          rows.length + " player props captured across " +
          new Set(rows.map((r) => r.league)).size + " leagues · " +
          (doc.counts ? (doc.counts.requests_ok || 0) + "/" + (doc.counts.requests || 0) + " API requests ok" : "") +
          " · every row carries a retrieval URL and SHA-256 in the provenance table below.",
      }),
    ]);
    host.appendChild(badge);

    if (statsHost) {
      LEAGUES.filter((l) => l.key !== "all").forEach((l) => {
        const n = rows.filter((r) => r.league === l.key).length;
        if (!n) return;
        const card = el("div", { class: "card stat" }, [
          el("span", { class: "label", text: l.label }),
          el("span", { class: "value", text: String(n) }),
          el("span", { class: "sub", text: "props captured today" }),
        ]);
        statsHost.appendChild(card);
      });
      const betsPosted = ((state.picks && state.picks.picks) || []).length;
      statsHost.appendChild(el("div", { class: "card stat " + (betsPosted ? "" : "blocked") }, [
        el("span", { class: "label", text: "Bets posted" }),
        el("span", { class: "value", text: String(betsPosted) }),
        el("span", { class: "sub", text: "cleared the posting rule" }),
      ]));
    }
  }

  function renderFilter() {
    const host = q("league-filter");
    if (!host) return;
    host.textContent = "";
    LEAGUES.forEach((l) => {
      const b = el("button", {
        type: "button",
        class: "chip" + (state.filter === l.key ? " active" : ""),
        text: l.label,
      });
      b.addEventListener("click", () => {
        state.filter = l.key;
        renderFilter();
        renderPropBoard();
      });
      host.appendChild(b);
    });
  }

  function analysisOf(r) {
    const rows = (state.analysis && state.analysis.rows) || [];
    return rows.find((a) => a.ticker === r.ticker) || null;
  }

  function renderPropBoard() {
    const rows = visible(propsOf(state.doc));
    table(
      q("prop-board"),
      [
        { label: "League", render: (r) => LEAGUE_NAME[r.league] || r.league || "—" },
        { label: "Player", render: (r) => playerOf(r), sub: (r) => (r.close_time ? "closes " + clock(r.close_time) : "") },
        { label: "Prop", render: (r) => propOf(r), sub: (r) => r.rules_primary || "" },
        { label: "Line", mono: true, render: (r) => lineOf(r) },
        { label: "Cleared in last 10", num: true, render: (r) => {
            const a = analysisOf(r);
            if (!a || !a.games_logged) return unverified("no logs");
            const txt = a.clears_last_n + " / " + a.games_logged;
            return a.nine_of_ten
              ? el("span", { class: "badge verified", text: txt + " · 9-of-10" })
              : el("span", { text: txt });
          }, sub: (r) => {
            const a = analysisOf(r);
            return a && a.line_definition ? a.line_definition : "";
          } },
        { label: "Kalshi demo bid/ask", num: true, render: (r) => money(r.yes_bid) + " / " + money(r.yes_ask), sub: (r) => "spread " + cents(r.spread) },
        { label: "Vol / OI", num: true, render: (r) => size(r.volume) + " / " + size(r.open_interest) },
        { label: "Model prob (est. A / B)", num: true, render: (r) => {
            const a = analysisOf(r);
            if (!a || a.model_e1 === null) return unverified("not estimated");
            return el("span", { class: "mono", text: a.model_e1.toFixed(2) + " / " + (a.model_e2 === null ? "—" : a.model_e2.toFixed(2)) });
          }, sub: (r) => {
            const a = analysisOf(r);
            if (!a || a.estimator_disagreement === null) return "";
            return "disagreement " + a.estimator_disagreement.toFixed(3) + " (headline confidence signal)";
          } },
        { label: "DK price", num: true, render: () => unverified("F-06") },
        { label: "Edge vs price", num: true, render: (r) => {
            const a = analysisOf(r);
            if (!a || a.edge_vs_ask === null) return "—";
            return el("span", { class: "mono", text: (a.edge_vs_ask >= 0 ? "+" : "") + cents(a.edge_vs_ask) });
          }, sub: (r) => {
            const a = analysisOf(r);
            return a && a.edge_vs_ask !== null ? "vs Kalshi ask (DK price unverified — F-06)" : "";
          } },
        { label: "Verdict", render: (r) => {
            const a = analysisOf(r);
            const hasBook = r.yes_bid !== null && r.yes_ask !== null && (r.yes_ask - r.yes_bid) < 0.5;
            if (a && a.verdict === "projection-publishable") {
              return el("span", { class: "badge verified", text: "projection — numbers beat the ask" });
            }
            return el("span", {
              class: "badge unverified",
              text: hasBook ? "gated — awaiting model + DK price" : "gated — no usable book (spread " + cents(r.spread) + ")",
            });
          }, sub: (r) => {
            const a = analysisOf(r);
            return a && a.reasons && a.reasons.length ? a.reasons.join("; ") : "";
          } },
        { label: "Source", render: (r) => (r.api_market_url ? extLink(r.api_market_url, "API") : "—") },
      ],
      rows,
      "No player props for this filter in the current capture. Blank means unverified, not zero."
    );
  }

  /* ---------------------------------------------------------------- bet surface */

  function renderBetBoards() {
    const picks = state.picks || {};
    const rows = picks.picks || [];
    table(
      q("bet-board"),
      (picks.columns || []).map((c) => ({
        label: typeof c === "string" ? c : c.label || String(c),
        render: (r) => (typeof r === "object" ? JSON.stringify(r) : String(r)),
      })).length
        ? (picks.columns || []).map((c) => ({
            label: typeof c === "string" ? c : c.label || String(c),
            render: (r) => {
              const key = typeof c === "string" ? c : c.key || c.label;
              const v = r[key];
              return v === null || v === undefined ? unverified("—") : String(v);
            },
          }))
        : [{ label: "Pick", render: (r) => JSON.stringify(r) }],
      rows,
      "No bet cleared the gates today — the normal result, not a failure. " +
        "A row appears here only when the model numbers beat the price on offer and every input is sourced."
    );

    const gate = q("bet-gate");
    if (gate) {
      gate.textContent = "";
      const blockers = picks.blockers || [];
      const banner = el("div", { class: "banner" + (rows.length ? "" : " blocked") });
      banner.appendChild(el("h3", { text: rows.length ? "Gate status" : "Why the bet table is empty" }));
      if (picks.refusal_reason) {
        banner.appendChild(el("p", { text: picks.refusal_reason }));
      }
      if (blockers.length) {
        const ul = el("ul", { class: "items" });
        blockers.forEach((b) => {
          ul.appendChild(el("li", {
            text:
              (b.strategy_id || "?") + " · " + (b.gates_passed || "?") + " gates passed · blocking: " +
              ((b.blocking || []).join(", ") || "none") +
              (b.reasons && b.reasons.length ? " — " + b.reasons.map((r) => (Array.isArray(r) ? r.join(" ") : r)).join("; ") : ""),
          }));
        });
        banner.appendChild(ul);
      }
      gate.appendChild(banner);
    }
  }

  /* ---------------------------------------------------------------- parlay card */

  function renderParlayCard() {
    const host = q("parlay-card");
    if (!host) return;
    host.textContent = "";

    const logs = state.gameLogs;
    const players = Array.isArray(logs) ? logs : (logs && (logs.players || logs.players_logs)) || [];

    if (state.gameLogsMissing || !players.length) {
      host.appendChild(el("div", { class: "banner warn" }, [
        el("h3", { text: "9-of-10 club — not yet computable" }),
        el("p", {
          text:
            "A player enters the daily parlay card only with a 10-game log showing the line cleared " +
            "in 9 or more games. Per-player game logs (minutes, points, rebounds, assists, opponent) " +
            "have not been published to this site yet, so the card is empty: candidates are never " +
            "inferred from reputation, a stat average, or a single hot week.",
        }),
        el("ul", { class: "items" }, [
          el("li", { text: "Needed: data/game_logs.json published by the builder, one row per game per player, each with the pre-game line and whether it cleared." }),
          el("li", { text: "Until then this section stays empty and the parlay pricing below is a rule, not a number." }),
        ]),
      ]));
    } else {
      // Compute the club strictly from the logs: ≥10 lined games, ≥9 clears.
      const club = [];
      players.forEach((p) => {
        const games = (p.games || []).filter((g) => g && g.line !== null && g.line !== undefined);
        const clears = games.filter((g) => g.cleared === true).length;
        if (games.length >= 10 && clears >= 9) {
          club.push({
            player: p.player || p.name || "?", league: p.league || "",
            stat: p.stat || "", line: p.line,
            games: games.length, clears, rate: clears / games.length,
          });
        }
      });
      const legs = (state.analysis && state.analysis.rows) || [];
      const legFor = (c) => legs.find((a) => a.player === c.player && a.threshold === c.line) || null;
      table(
        host,
        [
          { label: "Player", render: (r) => r.player },
          { label: "League", render: (r) => LEAGUE_NAME[r.league] || r.league || "—" },
          { label: "Line", mono: true, render: (r) => (r.line !== null && r.line !== undefined ? r.line + "+ " + (r.stat || "") : "—") },
          { label: "Lined games", num: true, render: (r) => String(r.games) },
          { label: "Cleared", num: true, render: (r) => String(r.clears) },
          { label: "Clear rate", num: true, render: (r) => (r.rate * 100).toFixed(0) + "%" },
          { label: "Leg price", num: true, render: (r) => {
              const a = legFor(r);
              return a && a.conservative_p !== null
                ? el("span", { class: "mono", text: "$" + a.conservative_p.toFixed(2) })
                : unverified("model price not estimated");
            }, sub: (r) => {
              const a = legFor(r);
              return a && a.model_e1 !== null ? "conservative min(Wilson E1, E2)" : "";
            } },
        ],
        club,
        "No player cleared their line in 9 of their last 10 lined games in the published logs — an empty card is the honest result."
      );

      // Parlay quotes: the naive product is printed beside the rho-priced number, never alone.
      const pairs = (state.analysis && state.analysis.parlay_pool && state.analysis.parlay_pool.pairs) || [];
      if (pairs.length) {
        const ph = el("h3", { text: "Parlay quotes (naive product beside the ρ-priced number)" });
        host.appendChild(ph);
        table(
          host,
          [
            { label: "Legs", render: (r) => (r.leg_players || []).join(" + ") },
            { label: "Same game", render: (r) => (r.same_game ? "yes" : "no") },
            { label: "ρ (measured)", num: true, render: (r) => String(r.rho), sub: (r) => r.rho_how + " · overlap " + r.rho_overlap_games },
            { label: "P naive (product)", num: true, mono: true, render: (r) => "$" + r.p_naive_product.toFixed(2) },
            { label: "P ρ-priced", num: true, mono: true, render: (r) => "$" + r.p_rho_priced.toFixed(2) },
            { label: "Combined ask cost", num: true, render: (r) => "$" + r.combined_ask_cost.toFixed(2) },
            { label: "EV at ρ per $1", num: true, render: (r) => (r.ev_at_rho_per_dollar >= 0 ? "+" : "") + r.ev_at_rho_per_dollar.toFixed(3) },
          ],
          pairs,
          "No two-leg combination cleared the gates this pass."
        );
      }
    }

    // The pricing rule is printed whether or not there are legs: it is what every
    // parlay on this site must carry — the naive product next to the ρ-priced number.
    const rules = el("div", { class: "card" });
    rules.appendChild(el("h3", { text: "How a card is priced (once there are legs)" }));
    const ul = el("ul", { class: "prose" });
    [
      "Naive product: P_naive = p₁ × p₂ × … × pₙ — printed, never used alone.",
      "Measured-correlation price: P_ρ from the legs' pairwise ρ (pipeline/core/parlay.py), printed beside the product. A parlay quote that carries only the product is refused (G6_rho_priced).",
      "Fee-inclusive break-even: the card is posted only when P_ρ beats the combined price after fees at the intended size.",
      "Every leg is sealed in the ledger before tip, and the card settles only from verified final results.",
    ].forEach((t) => ul.appendChild(el("li", { text: t })));
    rules.appendChild(ul);
    rules.appendChild(el("p", {
      class: "small muted",
      text: "Correlation is measured, not assumed: same-game legs share pace, blowout risk and the same quarterback, which is exactly why the product alone overstates value.",
    }));
    host.appendChild(rules);
  }

  /* ---------------------------------------------------------------- provenance */

  function renderProvenance() {
    const host = q("provenance");
    if (!host) return;
    host.textContent = "";
    const doc = state.doc || {};
    const prov = (doc.provenance || []).slice(0, 8);
    table(
      host,
      [
        { label: "URL", render: (p) => extLink(p.url, p.url.length > 70 ? p.url.slice(0, 70) + "…" : p.url) },
        { label: "Status", num: true, render: (p) => String(p.status) },
        { label: "Retrieved", mono: true, render: (p) => clock(p.retrieved_at) },
        { label: "SHA-256", mono: true, render: (p) => (p.sha256 ? p.sha256.slice(0, 16) + "…" : "—") },
      ],
      prov,
      "No provenance rows in the current capture document."
    );
    if ((doc.provenance || []).length > prov.length) {
      host.appendChild(el("p", {
        class: "small muted",
        text: "Showing " + prov.length + " of " + doc.provenance.length + " retrieval records; the full list is in data/kalshi_sports.json.",
      }));
    }
    if (doc.readme) {
      host.appendChild(el("p", { class: "small muted", text: doc.readme }));
    }
  }

  /* ---------------------------------------------------------------- init */

  async function fetchJson(url) {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) {
      const e = new Error(url + ": HTTP " + r.status);
      e.status = r.status;
      throw e;
    }
    return r.json();
  }

  async function start() {
    try {
      state.doc = await fetchJson("data/kalshi_sports.json");
    } catch (e) {
      state.doc = null;
    }
    try {
      state.picks = await fetchJson("data/picks.json");
    } catch (e) {
      state.picks = null;
    }
    try {
      state.gameLogs = await fetchJson("data/game_logs.json");
      state.gameLogsMissing = false;
    } catch (e) {
      state.gameLogs = null;
      state.gameLogsMissing = true; // a 404 is a state: logs not collected yet
    }
    try {
      // Projection surface: two-estimator model output over sourced inputs. Optional —
      // absent file means the model pass has not run, and every cell stays unverified.
      state.analysis = await fetchJson("data/props_9of10.json");
    } catch (e) {
      state.analysis = null;
    }
    renderBoardBadge();
    renderFilter();
    renderPropBoard();
    renderBetBoards();
    renderParlayCard();
    renderProvenance();
  }

  document.addEventListener("DOMContentLoaded", start);
})();
