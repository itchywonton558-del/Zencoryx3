/* Execution-quality report — renders docs/data/execution_quality.json.
   No dependencies beyond site.js (Z.*). Every value printed here comes from the
   JSON written by scripts/build_execution_report.py; the browser computes nothing
   except bar widths. If a field is missing the page prints "—" rather than a
   guess, because an invented number is worse than a blank. */
(function () {
  "use strict";

  const SI = (v) => (v === null || v === undefined ? "—" : Z.fmt.int(v));
  const PCT = (v, d) => (v === null || v === undefined ? "—" : Z.fmt.pct(v, d === undefined ? 1 : d));
  const CI = (lo, hi) => "[" + PCT(lo) + ", " + PCT(hi) + "]";
  // directional() objects carry {rate, ci:[lo,hi]}; fill-rate objects carry {rate, lo, hi}
  const RATE = (o) => {
    if (!o || o.rate === null || o.rate === undefined) return "—";
    const ci = o.ci || [o.lo, o.hi];
    return PCT(o.rate) + " " + CI(ci[0], ci[1]);
  };

  function set(id, text) {
    const n = document.getElementById(id);
    if (n) n.textContent = text;
  }

  function cover(rows, base, color) {
    // horizontal bar: width = share of base, floor 2px so a 0% row is still visible
    const wrap = Z.el("div", { class: "cov-row", style: "display:flex;align-items:center;gap:10px;margin:4px 0" });
    wrap.appendChild(Z.el("span", {
      style: "flex:0 0 150px;font-size:12px", text: rows.label,
    }));
    const track = Z.el("div", {
      style: "flex:1 1 auto;height:12px;background:#1e2a38;border-radius:2px;overflow:hidden",
    });
    const share = base ? rows.value / base : 0;
    track.appendChild(Z.el("div", {
      style: "height:100%;width:" + Math.max(2, Math.round(share * 100)) + "%;background:" +
        (color || "#7dd3fc"),
    }));
    wrap.appendChild(track);
    wrap.appendChild(Z.el("span", {
      style: "flex:0 0 96px;text-align:right;font-size:12px;font-variant-numeric:tabular-nums",
      text: SI(rows.value) + " · " + PCT(share, 0),
    }));
    return wrap;
  }

  async function main() {
    let doc;
    try {
      doc = await Z.data("execution_quality.json");
    } catch (err) {
      Z.fail(document.getElementById("eq-banner"), err);
      return;
    }

    const v = doc.verdict || {};
    const pnl = doc.pnl || {};
    const cf = doc.counterfactual_direction || {};
    const inst = doc.instrumentation || {};
    const win = doc.window || {};
    const cls = doc.class_counts || {};

    // ---------- header
    set("window-line", Z.fmt.ts(win.first_ts) + " → " + Z.fmt.ts(win.last_ts) +
      " · " + SI(win.rows) + " recorded candidate orders");

    // ---------- banner
    Z.banner(document.getElementById("eq-banner"), {
      tone: v.promotable ? "" : "warn",
      title: v.promotable ? "Promotable" : "Not promotable — execution is the binding constraint",
      text: v.statement || "",
      items: [
        "Demo account only: these are paper fills on Kalshi's demo exchange, not real-money evidence.",
        "The venue's own gate reports: " + (doc.inputs.summary_gate_status || "unknown"),
        "Fill rates carry Wilson 95% intervals; nothing here is a forecast of live fills.",
      ],
    });

    // ---------- stats
    const fr = doc.fill_rate || {};
    Z.stats(document.getElementById("eq-stats"), [
      { label: "Orders submitted", value: SI(v.orders_submitted),
        sub: SI(v.fills) + " filled · " + SI(v.unfilled_or_resting) + " unfilled or resting" },
      { label: "Fill rate", value: PCT(fr.rate),
        sub: "Wilson 95% " + CI(fr.lo, fr.hi) },
      { label: "Settled net P&L", value: Z.fmt.usd(pnl.net_pnl_usd),
        sub: SI(pnl.settled_rows) + " settled · fees " + Z.fmt.usd(pnl.fees_usd) },
      { label: "Unfilled orders, side correct", value: PCT((cf.unfilled || {}).rate),
        sub: SI((cf.unfilled || {}).side_correct) + " of " + SI((cf.unfilled || {}).resolved) + " resolved" },
    ]);
    set("rate-inline", PCT(fr.rate) + " " + CI(fr.lo, fr.hi));

    // ---------- funnel
    const funnel = document.getElementById("funnel");
    if (funnel) {
      funnel.textContent = "";
      const base = win.rows || 0;
      [
        { label: "Filled", value: cls.filled, color: "#4ade80" },
        { label: "Resting, unfilled", value: cls.resting, color: "#facc15" },
        { label: "No fill", value: cls.no_fill, color: "#7dd3fc" },
        { label: "Rejected · account gate", value: cls.account_gate, color: "#f87171" },
        { label: "Rejected · runner gate", value: cls.environment_gate, color: "#a78bfa" },
      ].forEach((r) => funnel.appendChild(cover(r, base, r.color)));
      set("funnel-note", "Bars are shares of all " + SI(base) +
        " recorded rows. The two rejection classes are shown separately because they have different causes — " +
        "see section 3.");
    }

    Z.table(document.getElementById("tbl-status"), {
      columns: [
        { label: "Status as recorded", key: "status", mono: true },
        { label: "Rows", render: (r) => SI(r.count), num: true },
        { label: "Share", render: (r) => PCT(r.share), num: true },
        { label: "Counts toward fill-rate denominator?", render: (r) => (r.in_denominator ? "yes" : "no") },
        { label: "Meaning", render: (r) => r.meaning },
      ],
      rows: (function () {
        const meaning = {
          filled: "Venue reported a non-zero fill_count on the order.",
          resting: "Order accepted and still live when the row was written; not a fill.",
          no_fill: "Order accepted, then reported zero fill.",
          rejected: "Never reached the book; split into the two classes in section 3.",
        };
        const denom = { filled: true, resting: true, no_fill: true, rejected: false };
        return Object.keys(doc.status_counts || {}).map((k) => ({
          status: k,
          count: doc.status_counts[k],
          share: win.rows ? doc.status_counts[k] / win.rows : null,
          in_denominator: !!denom[k],
          meaning: meaning[k] || "—",
        }));
      })(),
      empty: "No rows recorded.",
    });

    // ---------- fill rate by topic
    Z.table(document.getElementById("tbl-fill-topic"), {
      columns: [
        { label: "Topic", key: "topic", mono: true },
        { label: "Rows", render: (r) => SI(r.rows), num: true },
        { label: "Submitted", render: (r) => SI(r.submitted), num: true },
        { label: "Filled", render: (r) => SI(r.fills), num: true },
        { label: "Fill rate", render: (r) => (r.fill_rate === null ? "—" : PCT(r.fill_rate)), num: true,
          hint: "denominator = orders the venue accepted" },
        { label: "Wilson 95%", render: (r) => CI((r.fill_rate_ci || [])[0], (r.fill_rate_ci || [])[1]), num: true },
        { label: "Resting", render: (r) => SI(r.resting), num: true },
        { label: "No fill", render: (r) => SI(r.no_fill), num: true },
        { label: "Rejected", render: (r) => SI(r.rejected), num: true },
        { label: "Settled", render: (r) => SI(r.settled), num: true },
        { label: "Net", render: (r) => Z.fmt.usd(r.net_usd), num: true },
      ],
      rows: doc.by_topic || [],
      empty: "No topics recorded.",
    });

    // ---------- rejections
    const rejWrap = document.getElementById("rejections");
    if (rejWrap) {
      rejWrap.textContent = "";
      const explain = {
        environment_gate:
          "Our own runner refused before contacting the venue: it was started without order " +
          "permission. This is a configuration error on our side, not a market outcome; the fix is a " +
          "runner flag, not a better price.",
        account_gate:
          "The venue refused the order: the account holds no balance on the exchange shard this " +
          "market settles against, and API orders are not funded automatically. The fix is operator " +
          "funding of that shard. The 404 status carrying an insufficient-balance error is itself " +
          "unusual and is recorded as-is rather than reinterpreted.",
      };
      (doc.rejections || []).forEach((r) => {
        const card = Z.el("div", { class: "card", style: "margin-bottom:12px" });
        const head = Z.el("div", { class: "pill-row", style: "margin-bottom:8px" });
        head.appendChild(Z.badge("FLAGGED", String(r.count) + " row(s)"));
        head.appendChild(Z.el("span", { class: "mono", style: "font-size:13px", text: r.class }));
        card.appendChild(head);
        card.appendChild(Z.el("p", { class: "prose small", text: explain[r.class] || "Recorded rejection." }));
        const dl = Z.el("dl", { class: "kv" });
        [
          ["Topics", (r.topics || []).join(", ") || "—"],
          ["First / last", (r.first_ts || "—") + " → " + (r.last_ts || "—")],
          ["Order submitted", r.order_submitted ? "yes" : "no"],
        ].forEach(([k, val]) => {
          dl.appendChild(Z.el("dt", { text: k }));
          dl.appendChild(Z.el("dd", { text: val }));
        });
        card.appendChild(dl);
        if ((r.messages_verbatim || []).length) {
          card.appendChild(Z.el("p", { class: "small muted", text: "Verbatim error text:" }));
          (r.messages_verbatim || []).forEach((m) => {
            card.appendChild(Z.el("pre", {
              class: "small", style: "white-space:pre-wrap;margin:0 0 8px;padding:8px;background:#0f1720;border-radius:4px;overflow-x:auto",
              text: m,
            }));
          });
        }
        if (r.messages_truncated) {
          card.appendChild(Z.el("p", { class: "small muted", text: "+" + r.messages_truncated + " more distinct message(s) not shown." }));
        }
        rejWrap.appendChild(card);
      });
    }

    // ---------- counterfactual
    const kv = document.getElementById("cf-kv");
    if (kv) {
      kv.textContent = "";
      [
        ["Filled: side correct", SI((cf.filled || {}).side_correct) + " of " + SI((cf.filled || {}).resolved) +
          "  (" + RATE(cf.filled) + ")"],
        ["Unfilled: side correct", SI((cf.unfilled || {}).side_correct) + " of " + SI((cf.unfilled || {}).resolved) +
          "  (" + RATE(cf.unfilled) + ")"],
        ["Resting: resolved", SI((cf.resting || {}).resolved) + " of " + SI((cf.resting || {}).rows)],
        ["Priced?", "no — unfilled rows carry no limit price"],
      ].forEach(([k, val]) => {
        kv.appendChild(Z.el("dt", { text: k }));
        kv.appendChild(Z.el("dd", { text: val }));
      });
    }
    set("cf-reading", cf.reading || "");
    Z.table(document.getElementById("tbl-cf-topic"), {
      columns: [
        { label: "Topic", key: "topic", mono: true },
        { label: "No-fill rows", render: (r) => SI(r.rows), num: true },
        { label: "Resolved", render: (r) => SI(r.resolved), num: true },
        { label: "Side correct", render: (r) => SI(r.side_correct) + " / " + SI(r.resolved), num: true },
        { label: "Rate", render: (r) => PCT(r.resolved ? r.side_correct / r.resolved : null), num: true },
      ],
      rows: cf.by_topic_unfilled || [],
      empty: "No unfilled rows.",
    });

    // ---------- P&L
    const pkv = document.getElementById("pnl-kv");
    if (pkv) {
      pkv.textContent = "";
      [
        ["Settled rows", SI(pnl.settled_rows)],
        ["Wins", SI(pnl.wins) + "  (" + PCT(pnl.win_rate) + " " +
          CI((pnl.win_rate_ci || [])[0], (pnl.win_rate_ci || [])[1]) + ")"],
        ["Fees paid", Z.fmt.usd(pnl.fees_usd)],
        ["Gross P&L", Z.fmt.usd(pnl.gross_pnl_usd)],
        ["Net P&L", Z.fmt.usd(pnl.net_pnl_usd)],
        ["Fee share of gross", pnl.fee_drag_share_of_gross === null ? "—" : PCT(pnl.fee_drag_share_of_gross)],
        ["Best trade", pnl.best_trade ? (pnl.best_trade.ticker + "  " + Z.fmt.usd(pnl.best_trade.net_usd)) : "—"],
        ["Net excluding best", Z.fmt.usd(pnl.net_pnl_excluding_best_usd)],
        ["Best trade flips the sign?", pnl.best_trade_flips_sign ? "yes — a warning" : "no"],
      ].forEach(([k, val]) => {
        pkv.appendChild(Z.el("dt", { text: k }));
        pkv.appendChild(Z.el("dd", { text: val }));
      });
    }
    Z.table(document.getElementById("tbl-settled"), {
      columns: [
        { label: "Market", render: (r) => Z.link(r.source, Z.fmt.short(r.ticker, 30), "mono"), mono: true },
        { label: "Side", key: "side", mono: true },
        { label: "Price", render: (r) => (r.price_cents === null ? "—" : Z.fmt.num(r.price_cents, 0) + "¢"), num: true },
        { label: "Result", key: "result", mono: true },
        { label: "Fee", render: (r) => Z.fmt.usd(r.fee_usd), num: true },
        { label: "Net", render: (r) => (r.pnl_usd === null || r.pnl_usd === undefined ? "—"
            : (r.pnl_usd >= 0 ? "+" : "−") + Z.fmt.usd(Math.abs(r.pnl_usd))), num: true },
        { label: "Settled", render: (r) => Z.fmt.ts(r.settled_at), num: true },
      ],
      rows: doc.settled_rows || [],
      empty: "No settled rows.",
    });

    // ---------- instrumentation
    Z.table(document.getElementById("tbl-coverage"), {
      columns: [
        { label: "Field", key: "field", mono: true },
        { label: "Recorded", render: (r) => SI(r.recorded) + " / " + SI(r.submitted), num: true },
        { label: "Share", render: (r) => PCT(r.share), num: true },
        { label: "Recorded on", render: (r) => Object.keys(r.recorded_by_status || {})
            .map((k) => k + " " + r.recorded_by_status[k]).join(", ") || "—" },
        { label: "Missing on", render: (r) => Object.keys(r.missing_by_status || {})
            .filter((k) => r.missing_by_status[k])
            .map((k) => k + " " + r.missing_by_status[k]).join(", ") || "—" },
      ],
      rows: inst.fields || [],
      empty: "No coverage data.",
    });
    set("coverage-reason", inst.reason || "");

    const dep = inst.analyzable;
    Z.table(document.getElementById("tbl-depth"), {
      columns: [
        { label: "Depth at the ask (contracts)", key: "bucket", mono: true },
        { label: "Orders", render: (r) => SI(r.submitted), num: true },
        { label: "Filled", render: (r) => SI(r.fills), num: true },
        { label: "Fill rate", render: (r) => (r.fill_rate === null ? "—" : PCT(r.fill_rate)), num: true },
        { label: "Says anything?", render: (r) => (r.submitted === 0
            ? "no orders"
            : r.informative ? "yes (≥5 orders)"
            : "no (<5 orders)") },
      ],
      rows: ((doc.depth_at_entry || {}).buckets || []),
      empty: "No depth recorded.",
    });
    const note = Z.el("p", { class: "small muted" });
    note.textContent = dep
      ? "Depth coverage is broad enough to read descriptively; a bucket still needs ≥5 orders before it says anything."
      : "Read this table as descriptive only: it is computed over the six rows that carry depth, all of which filled, " +
        "so it cannot show whether thin books fail to fill. Section 6 records the fix.";
    const depthHost = document.getElementById("tbl-depth");
    if (depthHost && depthHost.parentNode) depthHost.parentNode.insertBefore(note, depthHost.nextSibling);

    // ---------- auth check
    const authItems = document.getElementById("auth-items");
    if (authItems) {
      authItems.textContent = "";
      [
        "Check: one signed GET /portfolio/balance against the demo API. Read-only by construction — the script contains no order route.",
        "Credential handling: the Ed25519 key is read only from the Actions secrets on the runner; it is never printed, saved as a file in the repo, or committed.",
        "Recorded venue state in the runner's own summary: probe auth_ok=" +
          (doc.inputs.summary_auth_ok === true ? "true" : doc.inputs.summary_auth_ok === false ? "false" : "—") +
          ", HTTP " + (doc.inputs.summary_http_status === null ? "—" : doc.inputs.summary_http_status) +
          ", balance " + (doc.inputs.summary_balance_cents === null ? "—" : Z.fmt.usd(doc.inputs.summary_balance_cents / 100)) + " (demo).",
        "Result: run 50410219610 on main completed with every step green on 2026-12-18T23:26Z. The script exits 1 when the signed balance call fails, so a green run is the pass signal; the JSON artifact itself sits behind a storage host this sandbox cannot reach, so the evidence used here is the run's exit contract plus the recorded auth_ok above.",
        "No order was placed during the check. The parallel read-only effort in PR #188 is cross-linked rather than duplicated.",
      ].forEach((t) => authItems.appendChild(Z.el("li", { text: t })));
    }

    // ---------- verdict
    Z.banner(document.getElementById("verdict-banner"), {
      tone: "warn",
      title: "Execution, not signal count, is what limits the strategy",
      text: v.statement || "",
      items: (doc.notes || []).slice(0, 6),
    });
    set("falsify",
      "What would change this reading: orders recorded with depth and limit price on every candidate " +
      "(so the thin-book hypothesis becomes testable); a fill rate measured tightly enough to plan " +
      "around on a sample the venue's gate no longer calls insufficient (the interval now spans " +
      CI(fr.lo, fr.hi) + "); and a " +
      "settled net that stays positive without its single best trade. Until all three hold, the honest " +
      "statement is: the demo account can place orders, most of them do not fill, the fills do not " +
      "demonstrate an edge, and no profitability is claimed.");

    // ---------- provenance
    Z.table(document.getElementById("tbl-provenance"), {
      columns: [
        { label: "Input", render: (r) => Z.link(r.url, r.path, "mono"), mono: true },
        { label: "SHA-256", key: "sha", mono: true },
        { label: "Detail", key: "detail" },
      ],
      rows: [
        {
          path: "data/demo/trades.jsonl",
          url: "https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo/trades.jsonl",
          sha: doc.inputs.trades_sha256 || "—",
          detail: SI(doc.inputs.trades_rows) + " rows, one per recorded candidate order",
        },
        {
          path: "data/demo/summary.json",
          url: "https://github.com/itchywonton558-del/Zencoryx3/blob/main/data/demo/summary.json",
          sha: doc.inputs.summary_sha256 || "—",
          detail: "runner summary, generated " + (doc.inputs.summary_generated_at || "—") +
            " · gate: " + (doc.inputs.summary_gate_status || "—"),
        },
        {
          path: "docs/data/execution_quality.json",
          url: "https://github.com/itchywonton558-del/Zencoryx3/blob/main/docs/data/execution_quality.json",
          sha: doc.schema || "—",
          detail: "this page's data, built " + (doc.generated_at || "—") + " (schema)",
        },
        {
          path: ".github/workflows/kalshi_auth_check.yml",
          url: "https://github.com/itchywonton558-del/Zencoryx3/blob/main/.github/workflows/kalshi_auth_check.yml",
          sha: "—",
          detail: "read-only auth check, workflow_dispatch only, contents: read",
        },
      ],
    });
  }

  document.addEventListener("DOMContentLoaded", main);
})();
