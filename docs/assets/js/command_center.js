/* Zencoryx3 — Command Center landing dashboard renderer (no dependencies).
 * Reads docs/data/command_center.json plus docs/data/slate.json strictly read-only.
 * Keeps OBSERVED Kalshi demo, SIMULATED paper, RECORDED-REPLAY, and GATED bet
 * surfaces strictly separated.
 */
(function () {
  "use strict";

  function ageLabel(mins) {
    if (mins === null || mins === undefined || Number.isNaN(mins)) return "—";
    if (mins < 1) return "<1m";
    if (mins < 120) return Math.round(mins) + "m";
    const h = mins / 60;
    return h < 48 ? h.toFixed(1) + "h" : (h / 24).toFixed(1) + "d";
  }

  function freshnessBadge(state) {
    const map = {
      fresh: ["verified", "fresh"],
      aging: ["stale", "aging"],
      stale: ["blocked", "stale"],
      missing: ["danger", "missing"],
      unknown: ["neutral", "unknown"],
    };
    const pair = map[state] || ["neutral", String(state || "—")];
    return Z.el("span", { class: "badge " + pair[0], text: pair[1] });
  }

  function bindShortcuts() {
    const map = {
      "1": "index.html",
      "2": "kalshi.html",
      "3": "live-sports.html",
      "4": "morning-props.html",
      "5": "trade-analytics.html",
      "6": "flagged.html",
    };
    document.addEventListener("keydown", (ev) => {
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      const tag = (ev.target && ev.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select" || (ev.target && ev.target.isContentEditable)) return;
      const dest = map[ev.key];
      if (dest && !window.location.pathname.endsWith("/" + dest)) {
        window.location.href = dest;
      }
    });
  }

  function renderDirectory(cc) {
    const host = Z.q("site-directory");
    if (!host) return;
    host.textContent = "";
    const pages = (cc.directory && cc.directory.pages) || [];
    const order = (cc.directory && cc.directory.categories) || [];
    const groups = new Map();
    pages.forEach((p) => {
      if (!groups.has(p.category)) groups.set(p.category, []);
      groups.get(p.category).push(p);
    });
    const grid = Z.el("div", { class: "grid cols-2" });
    order.forEach((cat) => {
      const list = groups.get(cat);
      if (!list || !list.length) return;
      const card = Z.el("div", { class: "card" });
      card.appendChild(Z.el("h3", { text: cat + " (" + list.length + ")" }));
      const ul = Z.el("ul", { class: "items", style: "margin:8px 0 0;padding-left:18px" });
      list.forEach((p) => {
        const li = Z.el("li", { class: "small", style: "margin-bottom:4px" });
        li.appendChild(Z.el("a", { href: p.file, text: p.title }));
        if (!p.in_shared_nav) {
          li.appendChild(document.createTextNode(" "));
          li.appendChild(Z.el("span", { class: "badge neutral", text: "index-linked" }));
        }
        if (p.description) {
          li.appendChild(document.createTextNode(" — " + p.description));
        }
        ul.appendChild(li);
      });
      card.appendChild(ul);
      grid.appendChild(card);
    });
    host.appendChild(grid);
  }

  async function init() {
    bindShortcuts();
    try {
      const [cc, slate] = await Promise.all([
        Z.data("command_center.json"),
        Z.data("slate.json"),
      ]);

      const demo = cc.demo || {};
      const paper = cc.paper || {};
      const cont = paper.continuous || {};
      const surf = cc.surfaces || {};
      const sp = cc.sports || {};
      const res = cc.research || {};
      const fc = cc.freshness_counts || {};
      const kc = sp.kalshi_capture || {};
      const mp = sp.morning_props || {};
      const p9 = sp.props_9of10 || {};
      const inj = sp.injuries || {};

      // Top KPIs (8 cards across two cols-4 rows)
      const demoBal = demo.balance_dollars !== null && demo.balance_dollars !== undefined
        ? Z.fmt.usd(Number(demo.balance_dollars))
        : (demo.balance_cents !== null && demo.balance_cents !== undefined ? Z.fmt.usd(demo.balance_cents / 100) : "—");
      const pv = demo.portfolio_value_cents !== null && demo.portfolio_value_cents !== undefined
        ? Z.fmt.usd(demo.portfolio_value_cents / 100) : "—";
      const ledOk = demo.ledger && demo.ledger.verifies === true;
      const netDemo = demo.net_pnl_usd_settled;
      const sev = surf.flagged_by_severity || {};

      Z.stats(Z.q("top-stats"), [
        {
          label: "Demo balance (OBSERVED)",
          value: demoBal,
          sub: (demo.positions_count ?? "—") + " pos · " + pv + " value · HTTP " + (demo.auth_status ?? "—"),
          tone: demo.auth_ok ? "ok" : "warn",
        },
        {
          label: "Demo settled P&L",
          value: netDemo === null || netDemo === undefined ? "—" : (netDemo >= 0 ? "+" : "-") + Z.fmt.usd(Math.abs(netDemo)),
          sub: (demo.gate_status || "—") + " · ledger " + (ledOk ? "ok (" + demo.ledger.entries + ")" : "check"),
          tone: "warn",
        },
        {
          label: "Picks published (GATED)",
          value: surf.picks_published ?? "—",
          sub: "DK odds " + (mp.dk_odds_captured ? "captured" : "unverified on main"),
          tone: (surf.picks_published || 0) > 0 ? "ok" : "warn",
        },
        {
          label: "5-league game logs",
          value: sp.total_game_log_rows !== null && sp.total_game_log_rows !== undefined ? sp.total_game_log_rows.toLocaleString("en-US") : "—",
          sub: (sp.leagues_with_logs || []).length + "/5 leagues · " + (sp.matched_prop_players ?? "—") + " matched players",
          tone: sp.total_game_log_rows ? "ok" : "bad",
        },
        {
          label: "Morning props",
          value: mp.counts ? mp.counts.rows : "—",
          sub: mp.counts ? (mp.counts.bets + " bets · " + mp.counts.conditional + " cond · " + mp.counts.parlays + " parlays") : "—",
          tone: "warn",
        },
        {
          label: "Sources validated",
          value: (surf.sources_validated ?? "—") + " / " + (surf.sources_registered ?? "—"),
          sub: "probe " + (surf.sources_probe_reachable ?? "—") + "/" + (surf.sources_probe_probed ?? "—") + " reachable",
          tone: surf.sources_validated ? "ok" : "bad",
        },
        {
          label: "Kalshi sports capture",
          value: (kc.markets_count ?? "—") + " mkts",
          sub: (kc.jumps_count ?? "—") + " jumps ≥$0.10 · " + (kc.data_class || "—"),
          tone: kc.data_class === "LIVE" ? "ok" : "warn",
        },
        {
          label: "Flagged for review",
          value: surf.flagged_count ?? "—",
          sub: (sev.high ?? 0) + " high · " + (sev.medium ?? 0) + " med · " + (sev.low ?? 0) + " low",
          tone: (sev.high || 0) > 0 ? "bad" : "warn",
        },
      ]);

      // Gate & freshness banner
      const unverified = (slate.gates || []).filter((g) => !g.publishable);
      Z.banner(Z.q("gate-banner"), {
        tone: "blocked",
        title: "BET surface remains gated (0 picks) while live data & demo execution run — "
          + (fc.fresh || 0) + " fresh · " + (fc.aging || 0) + " aging · " + (fc.stale || 0) + " stale feeds",
        text: "Kalshi demo authentication (HTTP " + (demo.auth_status ?? "—") + "), 5-league game logs ("
          + (sp.total_game_log_rows ?? 0).toLocaleString("en-US") + " rows), and LIVE public captures are verified. "
          + "DraftKings odds are not yet merged on main (" + (mp.dk_odds_flag || "IRR-DK-ODDS") + "), demo sample is "
          + (demo.gate_status || "unverified") + ", and " + unverified.length + "/" + (slate.gates || []).length
          + " legacy slate.json gates remain blocked.",
        items: [
          "Command Center snapshot built at " + Z.fmt.ts(cc.generated_at) + " from committed artifacts only (no fabricated values).",
          "Legacy docs/data/status.json is from " + Z.fmt.ts(surf.legacy_status_generated_at) + " — tracked in cadence table below.",
          "Demo trading uses Kalshi demo funds only; simulated paper and recorded-replay results are kept in separate cards.",
        ],
      });

      // Cadence badges (D16)
      const cadSummary = Z.q("cadence-summary");
      if (cadSummary) {
        cadSummary.textContent = (cc.cadence || []).length + " tracked feeds — "
          + (fc.fresh || 0) + " fresh, " + (fc.aging || 0) + " aging, "
          + (fc.stale || 0) + " stale, " + (fc.missing || 0) + " missing (evaluated at "
          + Z.fmt.ts(cc.generated_at) + ").";
      }
      Z.table(Z.q("cadence-table"), {
        rows: cc.cadence || [],
        empty: "No feeds registered.",
        rowClass: (r) => (r.freshness === "fresh" ? "row-ok" : (r.freshness === "stale" || r.freshness === "missing" ? "row-bad" : "row-warn")),
        columns: [
          { key: "label", label: "Feed" },
          { label: "Class", render: (r) => Z.badge(r.data_class) },
          { label: "Status", render: (r) => freshnessBadge(r.freshness) },
          { label: "Age", num: true, render: (r) => ageLabel(r.age_minutes) },
          { label: "Window", num: true, render: (r) => ageLabel(r.max_age_minutes) },
          { label: "Timestamp (UTC)", mono: true, render: (r) => Z.fmt.ts(r.timestamp) },
          { key: "path", label: "Artifact", mono: true },
          { label: "Page", render: (r) => r.page ? Z.el("a", { href: r.page, text: "Open →" }) : "—" },
        ],
      });

      // D17: Observed Kalshi Demo card
      const demoKv = Z.q("demo-kv");
      if (demoKv) {
        demoKv.textContent = "";
        [
          ["Exchange host", demo.base || "—"],
          ["Probe", (demo.auth_ok ? "OK" : "FAIL") + " · HTTP " + (demo.auth_status ?? "—") + " · " + Z.fmt.ts(demo.probe_ts)],
          ["Cash balance", demoBal + " (demo funds)"],
          ["Portfolio value", pv],
          ["Open positions on exchange", String(demo.positions_count ?? "—") + (demo.positions_error ? " (err: " + demo.positions_error + ")" : "")],
          ["Runner filled/open · rejected", String(demo.filled_or_open ?? "—") + " · " + String(demo.rejected ?? "—")],
          ["Fees paid (settled)", demo.fees_usd === null || demo.fees_usd === undefined ? "—" : Z.fmt.usd(demo.fees_usd)],
          ["Promotion gate", demo.gate_status || "—"],
          ["Hash-chained ledger", demo.ledger ? ((demo.ledger.verifies ? "verified" : "BROKEN") + " · " + demo.ledger.entries + " entries · " + Z.fmt.short(demo.ledger.head, 12)) : "—"],
          ["Analytics rows", demo.analytics_rows !== null && demo.analytics_rows !== undefined ? (demo.analytics_rows + " rows") : "—"],
        ].forEach(([k, v]) => {
          demoKv.appendChild(Z.el("dt", { text: k }));
          demoKv.appendChild(Z.el("dd", { class: (k === "Exchange host" || k === "Hash-chained ledger") ? "mono small" : "", text: v }));
        });
      }
      const topicRows = Object.entries(demo.by_topic || {}).map(([topic, d]) => ({
        topic,
        n: d.n,
        won: d.won,
        pnl_usd: d.pnl_usd,
      }));
      Z.table(Z.q("demo-topic-table"), {
        rows: topicRows,
        empty: "No settled demo trades yet.",
        columns: [
          { key: "topic", label: "Topic", mono: true },
          { key: "n", label: "Settled", num: true },
          { key: "won", label: "Wins", num: true },
          { label: "Net P&L (demo)", num: true, render: (r) => r.pnl_usd === null || r.pnl_usd === undefined ? "—" : ((r.pnl_usd >= 0 ? "+" : "-") + Z.fmt.usd(Math.abs(r.pnl_usd))) },
        ],
      });
      const demoDisc = Z.q("demo-disclaimer");
      if (demoDisc) demoDisc.textContent = demo.disclaimer || "Observed Kalshi demo data — demo funds only.";

      Z.table(Z.q("demo-positions-table"), {
        rows: demo.positions || [],
        empty: "No open positions recorded in data/demo/portfolio.json.",
        columns: [
          { key: "ticker", label: "Ticker", mono: true },
          { key: "position_fp", label: "Position", num: true },
          { label: "Exposure ($)", num: true, render: (r) => r.market_exposure_dollars ? Z.fmt.usd(Number(r.market_exposure_dollars)) : "—" },
          { label: "Fees ($)", num: true, render: (r) => r.fees_paid_dollars ? Z.fmt.usd(Number(r.fees_paid_dollars), 4) : "—" },
          { label: "Realized ($)", num: true, render: (r) => r.realized_pnl_dollars ? Z.fmt.usd(Number(r.realized_pnl_dollars)) : "—" },
          { label: "Updated", mono: true, render: (r) => Z.fmt.ts(r.last_updated_ts) },
        ],
      });

      // Simulated paper card (strictly separate!)
      const paperKv = Z.q("paper-kv");
      const fix = (paper.baseline_fixture && paper.baseline_fixture.report) || {};
      const pled = paper.pipeline_ledger || {};
      const mlabTot = (res.market_lab && res.market_lab.totals) || {};
      if (paperKv) {
        paperKv.textContent = "";
        [
          ["Continuous tracker (paper_summary.json)", (cont.strategy_id || "—") + " · " + Z.fmt.ts(cont.generated_at)],
          ["Markets seen / entries", (cont.markets_seen ?? "—") + " seen · " + (cont.entries_total ?? "—") + " entries (" + (cont.settled_total ?? "—") + " settled, " + (cont.open_total ?? "—") + " open)"],
          ["Settled P&L (cents, sim)", cont.net_pnl_cents_settled !== null && cont.net_pnl_cents_settled !== undefined ? (cont.net_pnl_cents_settled.toFixed(2) + "¢ ($" + (cont.net_pnl_cents_settled / 100).toFixed(2) + ")") : "—"],
          ["Baseline fixture (paper.json)", fix.equity !== undefined ? (Z.fmt.usd(fix.equity) + " · " + fix.trades + " trades · ROI " + Z.fmt.pct(fix.roi) + " · luck z " + Z.fmt.num(fix.luck ? fix.luck.z : 0, 2)) : "—"],
          ["Pipeline ledger (ledger.json)", pled.verification ? ((pled.verification.ok ? "verified" : "BROKEN") + " · " + pled.entry_count + " entries · " + Z.fmt.short(pled.verification.head, 12)) : "—"],
          ["Market lab replay", mlabTot.trades !== undefined ? (mlabTot.trades + " trades (" + mlabTot.graded + " graded) · ROI " + Z.fmt.pct(mlabTot.roi) + " · " + mlabTot.robust + " robust") : "—"],
        ].forEach(([k, v]) => {
          paperKv.appendChild(Z.el("dt", { text: k }));
          paperKv.appendChild(Z.el("dd", { class: "small", text: v }));
        });
      }
      const paperNote = Z.q("paper-summary-note");
      if (paperNote) paperNote.textContent = cont.disclaimer || "Simulated fills only — never mixed with demo account P&L.";

      // 5-league matrix
      Z.table(Z.q("league-table"), {
        rows: sp.leagues || [],
        empty: "No league rows.",
        rowClass: (r) => (r.edge_status === "OBSERVED" ? "row-ok" : (r.edge_status === "UNVERIFIED" ? "row-warn" : "")),
        columns: [
          { key: "label", label: "League" },
          { label: "Game log rows", num: true, render: (r) => r.game_log_rows !== null && r.game_log_rows !== undefined ? r.game_log_rows.toLocaleString("en-US") : Z.badge("BLANK", "blank") },
          { label: "Kalshi mkts (edge)", num: true, render: (r) => r.kalshi_capture_markets !== null && r.kalshi_capture_markets !== undefined ? String(r.kalshi_capture_markets) : "—" },
          { label: "Selected", num: true, render: (r) => r.edge_selected_markets !== null && r.edge_selected_markets !== undefined ? String(r.edge_selected_markets) : "—" },
          { label: "Series live", mono: true, render: (r) => r.series_live || "—" },
          { label: "Edge status", render: (r) => r.edge_status ? Z.badge(r.edge_status) : Z.badge("UNVERIFIED", "blank") },
          { label: "Flag", mono: true, render: (r) => r.edge_flag || "—" },
          { label: "Source", render: (r) => r.source_url ? Z.link(r.source_url, "Kalshi market") : "—" },
        ],
      });

      // Props & injuries summaries
      const propsNote = Z.q("props-summary");
      if (propsNote) {
        const p9c = p9.counts || {};
        const mpc = mp.counts || {};
        propsNote.textContent =
          "9-of-10 evidence board: " + (p9c.markets_scanned ?? "—") + " markets scanned, "
          + (p9c.nine_of_ten ?? "—") + " hit 9/10, " + (p9.parlay_pool_count ?? "—")
          + " parlay pool (verified=" + String(p9.verified) + "). "
          + "Morning props (" + (mp.date || "—") + "): " + (mpc.rows ?? "—") + " projection rows, "
          + (mpc.bets ?? "—") + " bets published, " + (mpc.conditional ?? "—") + " conditional, "
          + (mpc.parlays ?? "—") + " parlays. DraftKings odds captured: " + String(mp.dk_odds_captured)
          + " (" + (mp.dk_odds_flag || "—") + ").";
      }

      const injBox = Z.q("injuries-summary");
      if (injBox) {
        injBox.textContent = "";
        injBox.appendChild(Z.el("p", {
          class: "card-sub",
          text: "Status: " + (inj.status || "—")
            + " · Report revision: " + (inj.report_revision_time || "—")
            + " · Retrieved: " + Z.fmt.ts(inj.retrieval_time)
            + " · Archived PDFs: " + (inj.reports_archived ?? "—")
            + " · Players: " + (inj.latest_rows ?? "—")
            + " · Status changes: " + (inj.status_changes ?? "—"),
        }));
        const links = Z.el("p", { class: "small", style: "margin:6px 0 0" });
        if (inj.pdf_url) {
          links.appendChild(Z.link(inj.pdf_url, "Official PDF →"));
          links.appendChild(document.createTextNode(" · "));
        }
        if (inj.hub_url) {
          links.appendChild(Z.link(inj.hub_url, "NBA Injury Hub →"));
          links.appendChild(document.createTextNode(" · "));
        }
        links.appendChild(Z.el("a", { href: "injuries.html", text: "Open Injuries page →" }));
        injBox.appendChild(links);
      }

      // Research cards
      const tpInv = (res.time_price && res.time_price.inventory) || {};
      const tprCov = (res.time_price_robustness && res.time_price_robustness.coverage) || {};
      const tpSum = Z.q("tp-summary");
      if (tpSum) {
        tpSum.textContent = (tpInv.tickers ?? "—").toLocaleString("en-US") + " tickers · "
          + (tpInv.points_total ?? "—").toLocaleString("en-US") + " points · "
          + (tpInv.resolved_markets_used ?? "—") + " resolved markets ("
          + (tpInv.resolved_observations ?? "—") + " obs). Robustness: "
          + (tprCov.capture_waves ?? "—") + " capture waves, "
          + (tprCov.observations ?? "—").toLocaleString("en-US") + " observations, liquidity verified="
          + String(tprCov.liquidity_field_verified) + ".";
      }

      const ranked = res.strategies || {};
      const labSum = Z.q("lab-summary");
      if (labSum) {
        labSum.textContent = (ranked.leaderboard_count ?? "—") + " strategies graded, "
          + (ranked.prereg_verified ?? "—") + " pre-registrations verified"
          + (ranked.s0_null_control ? ("; null control rejected by G2 = " + String(ranked.s0_null_control.rejected_by_g2)) : "")
          + ". Market lab replay: " + (mlabTot.trades ?? "—") + " trades, "
          + (mlabTot.promising ?? "—") + " promising, " + (mlabTot.robust ?? "—") + " robust.";
      }

      const cal = (res.validation && res.validation.gate_calibration) || {};
      const valSum = Z.q("val-summary");
      if (valSum) {
        valSum.textContent = "Estimator disagreement headline, ρ-priced parlays, and "
          + ((res.validation && res.validation.robustness_attacks_count) ?? "—")
          + "-attack robustness review. Null rejected = " + String(cal.null_control_rejected_by_edge_gate)
          + ", false negatives = " + String(cal.false_negative_count) + ".";
      }

      const fh = (res.falsification && res.falsification.headline) || {};
      const falSum = Z.q("fal-summary");
      if (falSum) {
        falSum.textContent = (res.falsification && res.falsification.status === "run")
          ? ("On a calibrated null the gates accepted " + Z.fmt.pct(fh.null_false_positive_rate ?? 0, 1)
             + " across " + fh.seeds + " seeds (expected: 0). On a planted edge they accepted "
             + Z.fmt.pct(fh.planted_detection_rate, 1) + " — fail-closed, underpowered at small n.")
          : "The harness has not been run in this build.";
      }

      // Legacy slate.json gate table
      const slateSub = Z.q("slate-table-note");
      if (slateSub) {
        slateSub.textContent = "Source: docs/data/slate.json (built " + Z.fmt.ts(surf.slate_generated_at)
          + "). Kept visible verbatim until pipeline/build/build_site.py regenerates against the live collectors.";
      }
      Z.table(Z.q("gate-table"), {
        rows: slate.gates || [],
        empty: "No datasets registered.",
        rowClass: (r) => (r.publishable ? "row-ok" : "row-bad"),
        columns: [
          { key: "dataset", label: "Dataset", mono: true },
          { key: "purpose", label: "Needed for" },
          { key: "window_hours", label: "Window", num: true, render: (r) => r.window_hours + " h" },
          { label: "Gate", render: (r) => Z.passBadge(r.publishable) },
          { key: "value", label: "Value", render: (r) => (r.value === null ? Z.badge("UNVERIFIED", "blank") : String(r.value)) },
          { key: "reason", label: "Reason it is blank" },
          { label: "Source", render: (r) => r.source_url ? Z.link(r.source_url, Z.fmt.short(new URL(r.source_url).host, 22)) : "—" },
        ],
      });

      // Full 40-page directory
      const dirNote = Z.q("dir-summary");
      if (dirNote && cc.directory) {
        dirNote.textContent = cc.directory.page_count + " HTML pages indexed from docs/. "
          + (cc.directory.missing_from_shared_nav || []).length
          + " pages are not yet in shared site.js navigation and are tagged index-linked below.";
      }
      renderDirectory(cc);

      // Build KV
      const kv = Z.q("build-kv");
      if (kv) {
        kv.textContent = "";
        [
          ["Command Center built at", Z.fmt.ts(cc.generated_at)],
          ["Pages indexed", String(cc.directory ? cc.directory.page_count : 0)],
          ["Legacy status.json built at", Z.fmt.ts(surf.legacy_status_generated_at)],
          ["Legacy build hash", surf.legacy_status_build_hash || "—"],
          ["Source verification rows", surf.verification_summary ? (surf.verification_summary.data_rows + " rows (" + surf.verification_summary.broken_links + " broken links, " + surf.verification_summary.rows_off_allowlist + " off-allowlist)") : "—"],
          ["Collector errors", (cc.errors && cc.errors.length) ? cc.errors.join("; ") : "0"],
          ["Repository", "github.com/itchywonton558-del/Zencoryx3"],
        ].forEach(([k, v]) => {
          kv.appendChild(Z.el("dt", { text: k }));
          kv.appendChild(Z.el("dd", { class: k.includes("hash") ? "mono" : "", text: v }));
        });
      }
    } catch (e) {
      Z.fail(Z.q("gate-banner"), e);
    }
  }

  init();
})();
