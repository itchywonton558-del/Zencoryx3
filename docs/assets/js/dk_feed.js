/* DraftKings price feed renderer (session arena-1242aca9).
 *
 * Reads ONE document — data/dk_feed.json, written by scripts/build_dk_feed.py — and
 * renders it. The page computes no price: every number is read from the document, and
 * a value the document does not carry renders as "—" rather than zero.
 */
(function () {
  "use strict";

  const LEAGUE_LABELS = {
    nba: "NBA",
    nfl: "NFL",
    ncaaf: "NCAA football",
    ncaab_m: "NCAA men's basketball",
    ncaab_w: "NCAA women's basketball",
  };

  let activeLeague = "all";

  const num = (v, d = 3) => (v === null || v === undefined || Number.isNaN(Number(v))
    ? "—" : Number(v).toFixed(d));

  const american = (v) => {
    if (v === null || v === undefined) return "—";
    const n = Number(v);
    if (Number.isNaN(n)) return "—";
    return n > 0 ? "+" + n : String(n);
  };

  const line = (points, market) => {
    if (points === null || points === undefined) return "—";
    const n = Number(points);
    if (Number.isNaN(n)) return "—";
    if (market === "Total") return String(n);
    return (n > 0 ? "+" : "") + n;
  };

  function freshnessBanner(doc) {
    const f = doc.freshness || {};
    const unobs = doc.unobserved || [];
    const rows = (doc.rows || []).length;
    if (!rows) {
      Z.banner(Z.q("dk-banner"), {
        tone: "blocked",
        title: "No committed capture yet — this page is deliberately empty",
        text: unobs.length
          ? "Every requested league is unobserved: " + unobs.map((u) => u.league).join(", ") +
            ". Blank means not measured, never zero."
          : "No rows were published from the latest capture.",
        items: (unobs || []).map((u) => u.league + ": " + (u.reason || "no reason recorded")),
      });
      return;
    }
    const fresh = f.fresh;
    Z.banner(Z.q("dk-banner"), {
      tone: fresh ? "" : "stale",
      title: fresh
        ? "Observed " + f.age_minutes + " min ago — prices have almost certainly moved"
        : "Capture is " + f.age_minutes + " min old (threshold " + f.threshold_minutes + " min)",
      text: "Captured at " + (f.captured_at || "—") + " UTC from " +
        (doc.source ? doc.source.host : "the official endpoint") +
        ". Every row below carries its own source link and retrieval time; re-fetch before acting.",
    });
  }

  function renderStats(doc) {
    const c = doc.counts || {};
    const h = doc.history || [];
    const changes = h.reduce((s, x) => s + (x.changes_last_window || 0), 0);
    Z.stats(Z.q("dk-stats"), [
      { label: "Rows published", value: String(c.rows || 0), sub: c.game_line_rows + " game-line rows" },
      { label: "Leagues observed", value: String(c.leagues || 0), sub: "of 5 requested" },
      { label: "Events", value: String(c.events || 0), sub: "distinct matchups" },
      { label: "Price moves (24h)", value: String(changes), sub: "from the change log" },
    ]);
  }

  function renderFilter(doc) {
    const host = Z.q("dk-filter");
    if (!host) return;
    host.textContent = "";
    const present = new Set((doc.rows || []).map((r) => r.league));
    const opts = [["all", "All leagues"]].concat(
      Object.keys(LEAGUE_LABELS).filter((k) => present.has(k)).map((k) => [k, LEAGUE_LABELS[k]])
    );
    const bar = Z.el("div", { class: "badge-row" });
    opts.forEach(([key, label]) => {
      const b = Z.el("button", {
        type: "button",
        class: "badge " + (key === activeLeague ? "verified" : "neutral"),
        text: label,
        onclick: () => { activeLeague = key; renderRows(window.__dkDoc); },
      });
      bar.appendChild(b);
    });
    host.appendChild(bar);
  }

  function renderRows(doc) {
    if (!doc) return;
    const all = doc.rows || [];
    const rows = activeLeague === "all" ? all : all.filter((r) => r.league === activeLeague);
    const LIMIT = 500;
    const shown = rows.slice(0, LIMIT);
    Z.table(Z.q("dk-rows"), {
      empty: "No rows for this filter in the latest capture.",
      columns: [
        { label: "League", render: (r) => LEAGUE_LABELS[r.league] || r.league },
        { label: "Matchup", render: (r) => r.event || "—" },
        { label: "Start (UTC)", render: (r) => Z.fmt.ts(r.start), hint: "scheduled tip/kick, as published" },
        { label: "Status", render: (r) => (r.status === "NOT_STARTED" ? "pre-game" : String(r.status || "—").toLowerCase()) },
        { label: "Market", render: (r) => r.market || "—" },
        { label: "Selection", render: (r) => r.selection || "—" },
        { label: "Line", num: true, render: (r) => line(r.points, r.market) },
        { label: "American", num: true, render: (r) => american(r.american) },
        { label: "Decimal (display)", num: true, render: (r) => r.decimal_display || "—" },
        { label: "True odds", num: true, hint: "unrounded decimal price published by DraftKings",
          render: (r) => num(r.true_odds, 4) },
        { label: "Source", render: (r) => r.source_url
          ? Z.link(r.source_url, "doc", "mono") : "—" },
      ],
      rows: shown,
    });
    const host = Z.q("dk-rows");
    if (host && rows.length > LIMIT) {
      host.appendChild(Z.el("p", {
        class: "small muted",
        text: "Showing the first " + LIMIT + " of " + rows.length +
          " rows in this capture (sorted by league, start, matchup).",
      }));
    }
  }

  function renderHistory(doc) {
    const events = doc.history_events || [];
    const stats = doc.history || [];
    Z.table(Z.q("dk-history"), {
      empty: "No price changes recorded yet — the change log starts with the first capture.",
      columns: [
        { label: "Observed at (UTC)", render: (e) => Z.fmt.ts(e.captured_at) },
        { label: "League", render: (e) => LEAGUE_LABELS[e.league] || e.league || "—" },
        { label: "Matchup", render: (e) => e.event || "—" },
        { label: "Market", render: (e) => e.market || "—" },
        { label: "Selection", render: (e) => e.selection || "—" },
        { label: "Line", num: true, render: (e) => line(e.points, e.market) },
        { label: "Prev → new", num: true,
          render: (e) => num(e.prev_true_odds, 3) + " → " + num(e.true_odds, 3) },
        { label: "Δ true odds", num: true,
          render: (e) => (e.delta_true_odds === null || e.delta_true_odds === undefined
            ? "—" : (e.delta_true_odds >= 0 ? "+" : "") + num(e.delta_true_odds, 3)) },
        { label: "Source", render: (e) => e.source_url ? Z.link(e.source_url, "doc", "mono") : "—" },
      ],
      rows: events.slice(0, 100),
    });
    const host = Z.q("dk-history");
    if (host && stats.length) {
      const worst = stats
        .filter((s) => s.max_delta_row)
        .sort((a, b) => Math.abs(b.max_abs_delta_last_window) - Math.abs(a.max_abs_delta_last_window))[0];
      if (worst && worst.max_delta_row) {
        host.appendChild(Z.el("p", {
          class: "small muted",
          text: "Largest move in the last " + worst.window_hours + "h: " +
            (LEAGUE_LABELS[worst.league] || worst.league) + " · " +
            (worst.max_delta_row.event || "") + " · " +
            (worst.max_delta_row.selection || "") + " moved " +
            (worst.max_delta_row.delta_true_odds >= 0 ? "+" : "") +
            Number(worst.max_delta_row.delta_true_odds).toFixed(3) +
            " true odds at " + Z.fmt.ts(worst.max_delta_row.captured_at) + ".",
        }));
      }
    }
  }

  function renderLeagues(doc) {
    Z.table(Z.q("dk-leagues"), {
      empty: "No league capture committed yet.",
      columns: [
        { label: "League", render: (l) => LEAGUE_LABELS[l.league] || l.league_name || l.league },
        { label: "DK league id", mono: true, render: (l) => l.league_id || "—" },
        { label: "Events", num: true, render: (l) => (l.counts && l.counts.events) || "—" },
        { label: "Selections", num: true, render: (l) => (l.counts && l.counts.selections) || "—" },
        { label: "Rows", num: true, render: (l) => l.rows || "—" },
        { label: "Retrieved at (UTC)", render: (l) => Z.fmt.ts(l.retrieved_at) },
        { label: "Document sha256", mono: true, render: (l) => l.doc_sha256
          ? l.doc_sha256.slice(0, 16) + "…" : "—" },
        { label: "Source", render: (l) => l.source_url ? Z.link(l.source_url, "endpoint") : "—" },
      ],
      rows: doc.leagues || [],
    });
  }

  function renderUnobserved(doc) {
    const unobs = doc.unobserved || [];
    Z.table(Z.q("dk-unobserved"), {
      empty: "All five requested leagues were present in the latest capture.",
      columns: [
        { label: "League", render: (u) => LEAGUE_LABELS[u.league] || u.league },
        { label: "Status", render: () => Z.badge("UNVERIFIED", "not observed") },
        { label: "Reason", render: (u) => u.reason || "no reason recorded" },
      ],
      rows: unobs,
    });
  }

  function renderSources(doc) {
    const src = doc.source || {};
    const rows = (doc.leagues || []).filter((l) => l.source_url).map((l) => ({
      name: (LEAGUE_LABELS[l.league] || l.league) + " league document",
      url: l.source_url,
      retrieved_at: l.retrieved_at,
      sha: l.doc_sha256,
    }));
    Z.table(Z.q("dk-sources"), {
      empty: "No source recorded yet.",
      columns: [
        { label: "Document", render: (r) => r.name },
        { label: "URL", render: (r) => Z.link(r.url, r.url, "mono") },
        { label: "Retrieved at (UTC)", render: (r) => Z.fmt.ts(r.retrieved_at) },
        { label: "sha256", mono: true, render: (r) => r.sha ? r.sha.slice(0, 16) + "…" : "—" },
      ],
      rows,
    });
    const host = Z.q("dk-sources");
    if (host && src.document) {
      host.appendChild(Z.el("p", { class: "small muted", text: src.document + (src.region_note ? " " + src.region_note : "") }));
    }
  }

  function renderLimits(doc) {
    const ul = Z.q("dk-limits");
    if (!ul) return;
    ul.textContent = "";
    (doc.limitations || []).forEach((t) => ul.appendChild(Z.el("li", { text: t })));
    const trunc = doc.truncation;
    if (trunc && trunc.truncated) {
      ul.appendChild(Z.el("li", {
        text: "Truncated: " + (trunc.truncation_reason || "row cap applied") +
          " (" + trunc.rows_observed + " observed, " + trunc.rows_published + " published).",
      }));
    }
  }

  async function main() {
    try {
      const doc = await Z.data("dk_feed.json");
      window.__dkDoc = doc;
      freshnessBanner(doc);
      renderStats(doc);
      renderFilter(doc);
      renderRows(doc);
      renderHistory(doc);
      renderLeagues(doc);
      renderUnobserved(doc);
      renderSources(doc);
      renderLimits(doc);
    } catch (err) {
      Z.fail(Z.q("dk-banner"), err);
    }
  }

  document.addEventListener("DOMContentLoaded", main);
})();
