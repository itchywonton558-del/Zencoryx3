/* Cross-venue price check renderer.
 *
 * Reads ONE document — data/cross_venue.json, written by scripts/build_cross_venue.py — and
 * renders it. The page computes nothing that matters: every number shown is read from the
 * document, and a value the document does not carry renders as "—" rather than zero.
 */
(function () {
  "use strict";

  const cents = (v, d = 2) => (v === null || v === undefined || Number.isNaN(v)
    ? "—"
    : (v >= 0 ? "+" : "−") + Math.abs(v * 100).toFixed(d) + "¢");

  const price = (v) => (v === null || v === undefined ? "—" : "$" + Number(v).toFixed(2));

  const american = (v) => {
    if (v === null || v === undefined) return "—";
    const n = Number(v);
    return n > 0 ? "+" + n : "−" + Math.abs(n);
  };

  const pct = (v, d = 1) => (v === null || v === undefined ? "—" : (Number(v) * 100).toFixed(d) + "%");

  const size = (v) => (v === null || v === undefined
    ? "—"
    : Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 }));

  const link = (url, label) => Z.el("a", {
    href: url, target: "_blank", rel: "noopener", text: label,
  });

  function verdictBadge(v) {
    const t = String(v || "");
    if (t === "CANDIDATE") return Z.badge("VERIFIED", t);
    if (t === "NO EDGE") return Z.badge("MIXED", t);
    if (t.startsWith("NOT COMPARABLE")) return Z.badge("UNVERIFIED", t);
    return Z.badge("BLOCKED", t);
  }

  function render(doc) {
    const head = doc.headline || {};
    const th = doc.thresholds || {};

    Z.banner(Z.q("cv-banner"), {
      tone: "sim",
      title: head.candidates
        ? head.candidates + " row(s) cleared the edge gate at capture time"
        : "Zero rows cleared the gate — that is the finding, not a failure",
      text:
        "Both sides are observed prices, but the Kalshi side is the DEMO exchange (play money). " +
        "The comparison is a measurement of how far apart the two venues are, after sportsbook " +
        "vig and the exchange taker fee. It is not a pick, not an order, and not evidence that " +
        "money can be made.",
      items: [
        "Capture time: " + Z.fmt.ts(doc.method && doc.method.retrieval && doc.method.retrieval.draftkings) +
          " (DraftKings) and " + Z.fmt.ts(doc.method && doc.method.retrieval && doc.method.retrieval.kalshi) +
          " (Kalshi). Re-fetch before acting on any number.",
        "Fee model: ceil(" + th.fee_coefficient + " × C × P × (1−P)) per order, rounded up to the cent " +
          "(coefficient marked unverified from this environment).",
        "De-vig: multiplicative. Raw implied probability is printed beside the fair value so the vig is visible.",
      ],
    });

    Z.stats(Z.q("cv-stats"), [
      { label: "Rows measured", value: String(head.measured_rows ?? "—"), sub: "both sides observed" },
      { label: "Candidates", value: String(head.candidates ?? "—"),
        sub: "≥ " + (th.edge_gate_after_fee * 100).toFixed(0) + "¢ after fee", tone: head.candidates ? "good" : null },
      { label: "Best edge after fee", value: cents(head.best_edge_after_fee),
        sub: head.best_row || "no measured rows" },
      { label: "Not comparable", value: String(head.not_comparable_rows ?? "—"),
        sub: "omitted, never estimated" },
    ]);

    Z.q("cv-conclusion").textContent = head.conclusion || "";

    Z.table(Z.q("cv-rows"), {
      columns: [
        { key: "game", label: "Game", sub: (r) => Z.fmt.ts(r.start) + " · " + (r.venue_role || "") },
        { key: "team", label: "Side" },
        { key: "dk_american", label: "DK price", num: true, mono: true, render: (r) => american(r.dk_american) },
        { key: "dk_implied_raw", label: "DK implied", num: true, render: (r) => pct(r.dk_implied_raw, 2),
          hint: "raw 1/decimal, before de-vig" },
        { key: "dk_fair_devig", label: "DK fair", num: true, render: (r) => pct(r.dk_fair_devig, 2),
          hint: "multiplicative de-vig of the two-way book" },
        { key: "kalshi_ask", label: "Kalshi ask", num: true, render: (r) => price(r.kalshi_ask),
          sub: (r) => r.kalshi_ask_size === null ? "size —" : size(r.kalshi_ask_size) + " contracts" },
        { key: "kalshi_bid", label: "Kalshi bid", num: true, render: (r) => price(r.kalshi_bid),
          sub: (r) => r.kalshi_bid_size === null ? "size —" : size(r.kalshi_bid_size) + " contracts" },
        { key: "fee_buy_yes", label: "Fee", num: true, render: (r) => r.fee_buy_yes === null ? "—" : "$" + r.fee_buy_yes.toFixed(2),
          hint: "taker fee per contract at the YES ask" },
        { key: "edge_buy_yes", label: "Edge buy YES", num: true, render: (r) => cents(r.edge_buy_yes) },
        { key: "edge_sell_yes", label: "Edge sell YES", num: true, render: (r) => cents(r.edge_sell_yes) },
        { key: "verdict", label: "Verdict", render: (r) => verdictBadge(r.verdict),
          sub: (r) => r.verdict_reason || "" },
        { key: "source_url", label: "Sources", render: (r) => {
          const wrap = Z.el("span", {});
          if (r.source_url) wrap.appendChild(link(r.source_url, "Kalshi"));
          if (r.dk_source_url) {
            if (r.source_url) wrap.appendChild(document.createTextNode(" · "));
            wrap.appendChild(link(r.dk_source_url, "DraftKings"));
          }
          return wrap;
        } },
      ],
      rows: doc.rows || [],
      empty: "No rows in the capture.",
      rowClass: (r) => (r.verdict === "CANDIDATE" ? "row-warn" : ""),
    });

    Z.table(Z.q("cv-games"), {
      columns: [
        { key: "game", label: "Fixture", sub: (r) => Z.fmt.ts(r.start) },
        { key: "kalshi_event_ticker", label: "Kalshi event", mono: true },
        { key: "dk_overround", label: "DK overround", num: true, render: (r) => r.dk_overround === null ? "—" : r.dk_overround.toFixed(4) },
        { key: "kalshi_implied_sum_ask", label: "Kalshi ask sum", num: true, render: (r) => r.kalshi_implied_sum_ask === null ? "—" : r.kalshi_implied_sum_ask.toFixed(3) },
        { key: "kalshi_implied_sum_bid", label: "Kalshi bid sum", num: true, render: (r) => r.kalshi_implied_sum_bid === null ? "—" : r.kalshi_implied_sum_bid.toFixed(3) },
        { key: "comparable", label: "Comparable", render: (r) => Z.passBadge(!!r.comparable) },
        { key: "dk_event_url", label: "DraftKings", render: (r) => link(r.dk_event_url, "event page") },
        { key: "kalshi_source_url", label: "Kalshi", render: (r) => r.kalshi_source_url ? link(r.kalshi_source_url, "API record") : "—" },
      ],
      rows: doc.games || [],
      empty: "No fixtures in the capture.",
    });

    Z.table(Z.q("cv-unobserved"), {
      columns: [
        { key: "game", label: "Game" },
        { key: "team", label: "Side" },
        { key: "ticker", label: "Kalshi ticker", mono: true },
        { key: "reason", label: "Why it is not a row" },
      ],
      rows: doc.unobserved || [],
      empty: "Every observed market was comparable this time.",
    });

    const gates = Z.q("cv-gates");
    gates.textContent = "";
    [
      "Both sides observed — a truncated quote is excluded, never inferred from the opposite side of the book.",
      "Sportsbook two-way overround inside [" + th.dk_overround_band[0].toFixed(2) + ", " +
        th.dk_overround_band[1].toFixed(2) + "].",
      "Game had not started at capture time (pre-game only).",
      "Resting size at the quoted price ≥ " + th.min_resting_size_contracts + " contracts.",
      "Measured edge on the better side ≥ " + (th.edge_gate_after_fee * 100).toFixed(0) +
        "¢ after the taker fee. Below that, the row says NO EDGE.",
    ].forEach((t) => gates.appendChild(Z.el("li", { text: t })));

    const method = Z.q("cv-method");
    method.textContent = "";
    const m = doc.method || {};
    [
      "Join key: " + (m.join_key || "—"),
      "De-vig: " + (m.de_vig || "—"),
      "Edge definition: " + (th.edge_definition || "—"),
      "Fee: " + (th.fee_formula || "—") + " — coefficient verified from the PDF: " +
        (th.fee_verified_from_pdf ? "yes" : "no"),
      "DraftKings document: " + (m.sportsbook_source || "—"),
      "Kalshi document: " + (m.exchange_source || "—"),
    ].forEach((t) => method.appendChild(Z.el("li", { text: t })));

    const eng = Z.q("cv-engine");
    if (eng) {
      eng.textContent = "";
      const p = doc.engine_probe;
      if (!p) {
        Z.banner(eng, {
          tone: "warn",
          title: "No probe recorded yet",
          text: "No dry-run probe evidence file exists for this build, so nothing is claimed about the engine's state.",
        });
      } else {
        const g = p.gates || {};
        const card = Z.el("div", { class: "card" });
        card.appendChild(Z.el("h3", { text: "Engine state — captured " + Z.fmt.ts(p.captured_at) }));
        card.appendChild(Z.el("p", { class: "card-sub", text: p.reading || "" }));
        const stats = Z.el("div", { class: "grid cols-4", style: "margin:12px 0" });
        [
          { label: "Trades enabled", value: p.trades_enabled ? "yes" : "no" },
          { label: "Dry run", value: p.dry_run ? "yes" : "no" },
          { label: "Signal present", value: g.signal_present ? "yes" : "no" },
          { label: "Orders placed", value: p.orders_placed ? "1" : "0" },
        ].forEach((it) => {
          const c = Z.el("div", { class: "card stat" });
          c.appendChild(Z.el("span", { class: "label", text: it.label }));
          c.appendChild(Z.el("span", { class: "value", text: it.value }));
          stats.appendChild(c);
        });
        card.appendChild(stats);

        const gateList = Z.el("ul", { class: "prose" });
        Object.keys(g).forEach((k) => {
          const v = g[k];
          gateList.appendChild(Z.el("li", { text: k + ": " + (v === true ? "true" : v === false ? "false" : String(v)) }));
        });
        card.appendChild(Z.el("h4", { text: "Gates reported" }));
        card.appendChild(gateList);

        if ((p.refusals || []).length) {
          card.appendChild(Z.el("h4", { text: "Refusals" }));
          const rl = Z.el("ul", { class: "prose" });
          p.refusals.forEach((r) => rl.appendChild(Z.el("li", { text: r })));
          card.appendChild(rl);
        }
        if ((p.dk_attempts || []).length) {
          card.appendChild(Z.el("h4", { text: "DraftKings reader attempts" }));
          const dl = Z.el("ul", { class: "prose" });
          p.dk_attempts.forEach((d) => {
            const tries = (d.attempts || []).map((a) => {
              if (a.http) return "HTTP " + a.http;
              if (a.parsed === false) return "rendered, no odds parsed";
              if (a.ok) return "rendered";
              return a.error || "no result";
            }).join("; ");
            dl.appendChild(Z.el("li", { text: (d.event || "event") + " — " + (d.result || "") + " — " + tries }));
          });
          card.appendChild(dl);
        }

        const foot = Z.el("p", { class: "small muted" });
        foot.appendChild(document.createTextNode("Evidence: "));
        foot.appendChild(link("../" + p.evidence_path, p.evidence_path));
        foot.appendChild(document.createTextNode(" · relay: "));
        foot.appendChild(link(p.relay_url + "?action=health", "health endpoint"));
        foot.appendChild(document.createTextNode(" · strategy: " + (p.strategy || "—")));
        card.appendChild(foot);
        eng.appendChild(card);
      }
    }

    const lim = Z.q("cv-limitations");
    lim.textContent = "";
    (doc.limitations || []).forEach((t) => lim.appendChild(Z.el("li", { text: t })));

    Z.table(Z.q("cv-sources"), {
      columns: [
        { key: "name", label: "Source" },
        { key: "url", label: "Link", render: (r) => link(r.url, "open") },
        { key: "retrieved_at", label: "Retrieved", render: (r) => r.retrieved_at ? Z.fmt.ts(r.retrieved_at) : "—" },
      ],
      rows: doc.sources || [],
      empty: "No sources recorded.",
    });
  }

  (async function () {
    try {
      const doc = await Z.data("cross_venue.json");
      render(doc);
    } catch (err) {
      Z.fail(Z.q("cv-rows"), err);
    }
  }());
}());
