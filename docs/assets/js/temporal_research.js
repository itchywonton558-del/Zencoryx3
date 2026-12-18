(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const cell = (tag, text) => {
    const node = document.createElement(tag);
    node.textContent = text == null ? "—" : String(text);
    return node;
  };
  const table = (host, headers, rows) => {
    host.textContent = "";
    if (!rows.length) {
      host.appendChild(cell("p", "No qualifying records in the current capture. This is an empty evidence set, not a zero-return result."));
      return;
    }
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    const tbl = document.createElement("table");
    const thead = document.createElement("thead");
    const head = document.createElement("tr");
    headers.forEach((label) => head.appendChild(cell("th", label)));
    thead.appendChild(head);
    tbl.appendChild(thead);
    const body = document.createElement("tbody");
    rows.forEach((row) => {
      const tr = document.createElement("tr");
      row.forEach((value) => {
        const td = document.createElement("td");
        if (value && typeof value === "object" && value.href) {
          const a = cell("a", value.label || "source");
          a.href = value.href;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          td.appendChild(a);
        } else td.textContent = value == null ? "—" : String(value);
        tr.appendChild(td);
      });
      body.appendChild(tr);
    });
    tbl.appendChild(body);
    wrap.appendChild(tbl);
    host.appendChild(wrap);
  };
  const fmt = (value, digits) => value == null || !Number.isFinite(Number(value)) ? "—" : Number(value).toFixed(digits);
  const stats = (report) => {
    const c = report.counts || {};
    const m = report.heldout_metrics || {};
    const rows = [
      ["Settled markets", c.resolved_markets || 0],
      ["Matched quote histories", c.same_ticker_quote_histories || 0],
      ["Candidate trades", c.candidate_trades || 0],
      ["Held-out trades", c.heldout_trades || 0],
    ];
    const host = $("temporal-stats");
    host.textContent = "";
    rows.forEach(([label, value]) => {
      const card = document.createElement("div");
      card.className = "stat";
      card.appendChild(Object.assign(cell("div", label), { className: "label" }));
      card.appendChild(Object.assign(cell("div", value), { className: "value" }));
      host.appendChild(card);
    });
    const status = $("temporal-status");
    status.textContent = `${report.status || "UNKNOWN"} · held-out gross ROI ${fmt(m.gross_roi, 4)} · event-cluster lower 95% bound ${fmt(m.event_cluster_bootstrap_roi_lower_95, 4)} · fees included: ${m.fees_included ? "yes" : "no"}. Gross ROI is not net performance.`;
    status.className = "small " + (report.status === "BLOCKED" ? "unverified" : "verified");
  };
  async function load() {
    const gateHost = $("temporal-gates");
    const tradeHost = $("temporal-trades");
    const limitationHost = $("temporal-limitations");
    try {
      const res = await fetch("data/temporal_research.json", { cache: "no-store" });
      if (!res.ok) throw new Error(`audit file HTTP ${res.status}`);
      const report = await res.json();
      stats(report);
      table(gateHost, ["Gate", "Status", "Reason"], (report.gates || []).map((g) => [g.id, g.pass ? "PASS" : "BLOCKED", g.detail]));
      const start = report.counts?.development_trades || 0;
      const trades = (report.trades || []).slice(start);
      table(tradeHost, ["Market", "League", "Side", "Signal move", "Entry", "Outcome", "Gross P&L / contract", "Exchange source"], trades.map((t) => [
        t.title || t.ticker, t.league, t.side, `$${fmt(t.signal_move, 2)}`, `$${fmt(t.entry_price, 2)}`, t.result,
        `$${fmt(t.gross_pnl_per_contract, 2)}`, { href: t.source_url, label: "market record" },
      ]));
      const list = document.createElement("ul");
      list.className = "prose";
      (report.limitations || []).forEach((item) => list.appendChild(cell("li", item)));
      limitationHost.textContent = "";
      limitationHost.appendChild(list);
      const meta = document.createElement("p");
      meta.className = "small muted";
      meta.textContent = `Audit generated ${report.generated_at || "—"}; capture ${report.input?.source_generated_at || "—"}; SHA-256 ${report.input?.sha256 || "—"}.`;
      limitationHost.appendChild(meta);
    } catch (error) {
      $("temporal-status").textContent = `Audit unavailable: ${error.message}. No result has been inferred.`;
      table(gateHost, ["Gate", "Status", "Reason"], []);
      table(tradeHost, ["Market"], []);
    }
  }
  document.addEventListener("DOMContentLoaded", load);
})();
