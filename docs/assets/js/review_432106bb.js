/* Session arena-432106bb — time-price study renderer.
 *
 * Renders docs/data/review_432106bb.json (the frozen analyzer's output) into
 * the standalone page docs/review-432106bb.html. Never invents a value: a null
 * renders as an em dash with a "not available" title. Links are only those the
 * data itself carries.
 */
(function () {
  "use strict";

  var $ = function (sel) { return document.querySelector(sel); };
  var esc = function (s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  };
  var num = function (v, dp) {
    if (v === null || v === undefined || v === "") return '<span class="num" title="not available">—</span>';
    if (typeof v === "number") return '<span class="num">' + v.toFixed(dp === undefined ? 4 : dp) + "</span>";
    return '<span class="num">' + esc(v) + "</span>";
  };
  var usd = function (v) {
    if (v === null || v === undefined) return '<span class="num" title="not available">—</span>';
    return '<span class="num">$' + Number(v).toFixed(2) + "</span>";
  };
  var statusBadge = function (s) {
    if (s === "evaluated") return '<span class="badge b-neutral">evaluated</span>';
    if (s === "insufficient") return '<span class="badge b-warn">insufficient sample</span>';
    if (s === "agree") return '<span class="badge b-ok">agree</span>';
    if (s === "disagree") return '<span class="badge b-bad">DISAGREE</span>';
    if (s === "unmatched") return '<span class="badge b-warn">unmatched</span>';
    return '<span class="badge b-neutral">' + esc(s) + "</span>";
  };
  var gateBadge = function (g) {
    if (!g) return "";
    return g.pass ? '<span class="badge b-ok">pass</span>' : '<span class="badge b-bad">fail</span>';
  };
  var ci = function (c) {
    if (!c) return '<span class="num" title="not computable">—</span>';
    return '<span class="num">[' + c[0] + ", " + c[1] + "]</span>";
  };

  // ---- tabs -----------------------------------------------------------------
  document.querySelectorAll(".rp-tabs button").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.querySelectorAll(".rp-tabs button").forEach(function (b) { b.classList.remove("active"); });
      document.querySelectorAll(".rp-panel").forEach(function (p) { p.classList.remove("active"); });
      btn.classList.add("active");
      var panel = document.getElementById("tab-" + btn.dataset.tab);
      if (panel) panel.classList.add("active");
    });
  });

  fetch("data/review_432106bb.json")
    .then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    })
    .then(render)
    .catch(function (e) {
      $("#rp-meta").textContent = "review data unavailable: " + e.message;
    });

  function render(d) {
    $("#rp-meta").innerHTML =
      "generated " + esc(d.generated_at) +
      " · data class " + esc(d.data_class) +
      ' · prereg <code>research_432106bb/PREREG_432106bb.json</code> sha256 <code>' +
      esc((d.prereg.sha256 || "").slice(0, 16)) + "…</code>" +
      ' · amendment A1 sha256 <code>' + esc((d.prereg.amendment_sha256 || "").slice(0, 16)) +
      "…</code>" +
      ' · fee model <a href="' + esc(d.fee_model.source_url) + '">official Kalshi fee schedule</a>' +
      " (" + esc(d.fee_model.formula) + ")";

    renderHypotheses(d);
    renderStrategies(d);
    renderAudit(d);
    renderData(d);
    renderLimits(d);
  }

  // ---- hypotheses -----------------------------------------------------------
  function renderHypotheses(d) {
    var h = d.hypotheses;
    var cards = [
      { k: "H1 convergence", v: h.H1_convergence },
      { k: "H2 volatility decay", v: h.H2_volatility_decay },
      { k: "H3 spread vs time", v: h.H3_spread_time },
      { k: "H4 jump timing", v: h.H4_jump_timing }
    ];
    $("#hyp-cards").innerHTML = cards.map(function (c) {
      var detail = c.v.status === "insufficient"
        ? esc(c.v.reason || "")
        : (c.v.supported === true ? "direction supported at Bonferroni α"
          : c.v.supported === false ? "direction NOT supported at Bonferroni α" : "descriptive");
      return '<div class="rp-card"><h4>' + esc(c.k) + "</h4>" +
        '<div class="v">' + statusBadge(c.v.status) + "</div>" +
        '<div class="rp-note">' + detail + "</div></div>";
    }).join("");

    var t = "";
    // H1
    t += tableFor("H1 — |mid − result| shrinks near resolution (convergence)", h.H1_convergence, [
      ["status", function (v) { return statusBadge(v.status); }],
      ["tickers qualifying (need ≥ " + (h.H1_convergence.min_tickers || 10) + ")",
        function (v) { return num(v.tickers_qualifying, 0); }],
      ["mean paired diff (near − far)", function (v) { return num(v.mean_paired_diff); }],
      ["95% CI", function (v) { return ci(v.ci95); }],
      ["99% CI (Bonferroni)", function (v) { return ci(v.ci99_bonferroni); }],
      ["windows", function (v) { return esc("near " + JSON.stringify(v.window_near) + " vs far " + JSON.stringify(v.window_far_amended)); }],
      ["reason / verdict", function (v) {
        if (v.status === "insufficient") return esc(v.reason || "");
        return v.supported ? "supported" : "not supported";
      }]
    ]);
    // H2
    t += tableFor("H2 — |Δmid| over 1h steps shrinks near resolution (volatility decay)", h.H2_volatility_decay, [
      ["status", function (v) { return statusBadge(v.status); }],
      ["tickers qualifying", function (v) { return num(v.tickers_qualifying, 0); }],
      ["mean paired diff (near − far)", function (v) { return num(v.mean_paired_diff); }],
      ["95% CI", function (v) { return ci(v.ci95); }],
      ["99% CI (Bonferroni)", function (v) { return ci(v.ci99_bonferroni); }],
      ["reason / verdict", function (v) {
        if (v.status === "insufficient") return esc(v.reason || "");
        return v.supported ? "supported" : "not supported";
      }]
    ]);
    // H3
    var h3 = h.H3_spread_time;
    if (h3 && h3.panel_points) {
      t += "<h3>H3 — spread &amp; depth by hours-to-close (descriptive)</h3>" +
        '<table class="rp"><tr><th>bin</th><th>panel points</th><th>median spread ($)</th>' +
        "<th>median rel. spread</th><th>snapshot n</th><th>snapshot median spread ($)</th>" +
        "<th>snapshot median depth (YES)</th></tr>" +
        Object.keys(h3.panel_points).map(function (b) {
          var p = h3.panel_points[b] || {};
          var s = (h3.capture_snapshots || {})[b] || {};
          return "<tr><td>" + esc(b) + "h</td><td>" + num(p.n, 0) + "</td>" +
            "<td>" + num(p.median_spread_usd) + "</td><td>" + num(p.median_rel_spread) + "</td>" +
            "<td>" + num(s.n, 0) + "</td><td>" + num(s.median_spread_usd) + "</td>" +
            "<td>" + num(s.median_depth_yes, 0) + "</td></tr>";
        }).join("") + "</table>" +
        '<p class="rp-note">Leave-one-capture-out max deviation of snapshot medians: ' +
        esc(JSON.stringify(h3.leave_one_capture_out || {})) + "</p>";
    }
    // H4
    t += tableFor("H4 — ≥$0.10 jump density near vs far from expiration", h.H4_jump_timing, [
      ["status", function (v) { return statusBadge(v.status); }],
      ["tickers covering both windows", function (v) { return num(v.tickers_both_windows, 0); }],
      ["jumps near / far", function (v) { return num(v.near_jumps, 0) + " / " + num(v.far_jumps, 0); }],
      ["ticker-hours near / far", function (v) { return num(v.near_ticker_hours, 0) + " / " + num(v.far_ticker_hours, 0); }],
      ["rate ratio", function (v) { return num(v.rate_ratio, 3); }],
      ["99% CI (Bonferroni)", function (v) { return ci(v.ci99_bonferroni); }],
      ["reason / verdict", function (v) {
        if (v.status === "insufficient") return esc(v.reason || "");
        return (v.supported ? "supported" : "not supported") +
          (v.caveat ? " — " + esc(v.caveat) : "");
      }]
    ]);
    $("#hyp-tables").innerHTML = t;
  }

  function tableFor(title, obj, rows) {
    if (!obj) return "";
    return "<h3>" + esc(title) + "</h3>" +
      '<table class="rp"><tr><th>field</th><th>value</th></tr>' +
      rows.map(function (r) {
        var val;
        try { val = r[1](obj); } catch (e) { val = "—"; }
        return "<tr><td>" + esc(r[0]) + "</td><td>" + val + "</td></tr>";
      }).join("") + "</table>";
  }

  // ---- strategies -----------------------------------------------------------
  function renderStrategies(d) {
    var out = "";
    ["ST1_late_drift", "ST2_event_pair_arb"].forEach(function (key) {
      var s = d.strategies[key];
      if (!s) return;
      var gates = Object.keys(s.gates).map(function (g) {
        var gate = s.gates[g];
        return "<tr><td>" + esc(g) + "</td><td>" + gateBadge(gate) + "</td>" +
          "<td>" + esc(gate.need) + "</td><td>" +
          (typeof gate.value === "object" ? esc(JSON.stringify(gate.value)) : esc(String(gate.value))) +
          "</td></tr>";
      }).join("");
      out += "<h3>" + esc(key) + " — " + (s.promotable
        ? '<span class="badge b-ok">PROMOTABLE</span>'
        : '<span class="badge b-bad">tested — not promoted</span>') + "</h3>" +
        "<p>" + esc(s.statement) + "</p>" +
        '<div class="rp-grid">' +
        card("graded trades", s.n_graded != null ? s.n_graded : s.n_trades) +
        card("net PnL after fees", usd(s.net_pnl_usd)) +
        card("rule fired / candidates", s.rule_fired != null ? s.rule_fired
          : (s.candidates != null ? s.candidates : "—")) +
        card("promotable", s.promotable ? "yes" : "no") +
        "</div>" +
        (s.min_cost_with_fees_observed != null
          ? '<p class="rp-note">Pair-snapshots evaluated: ' + s.pair_snapshots_evaluated +
            " · threshold " + s.threshold + " · minimum cost with fees observed: " +
            num(s.min_cost_with_fees_observed) + " — the rule requires cost ≤ threshold; " +
            "no snapshot reached it in this capture window.</p>"
          : "") +
        (s.promotion_note ? '<p class="rp-note">' + esc(s.promotion_note) + "</p>" : "") +
        '<table class="rp"><tr><th>gate</th><th>result</th><th>frozen requirement</th><th>value</th></tr>' +
        gates + "</table>";
      if (s.skips && Object.keys(s.skips).length) {
        out += '<p class="rp-note">signal accounting (fail-closed): ' + esc(JSON.stringify(s.skips)) + "</p>";
      }
      if (s.trades && s.trades.length) {
        out += '<table class="rp"><tr><th>ticker</th><th>league</th><th>signal time (UTC)</th>' +
          "<th>side</th><th>entry</th><th>mid</th><th>drift</th><th>fee</th><th>result</th><th>PnL</th></tr>" +
          s.trades.map(function (t) {
            var ts = t.signal_ts ? new Date(t.signal_ts * 1000).toISOString().replace("T", " ").slice(0, 19) : "—";
            return "<tr><td>" + esc(t.ticker) + "</td><td>" + esc(t.league || "—") + "</td>" +
              "<td>" + esc(ts) + "</td><td>" + esc(t.side) + "</td>" +
              "<td>" + num(t.entry) + "</td><td>" + num(t.mid) + "</td><td>" + num(t.drift) + "</td>" +
              "<td>" + num(t.fee) + "</td><td>" + esc(t.result) + "</td>" +
              "<td>" + usd(t.pnl) + (t.size_unverified ? ' <span class="badge b-warn" title="candles carry no book size">size unverified</span>' : "") +
              "</td></tr>";
          }).join("") + "</table>";
      }
      if (s.open_trades && s.open_trades.length) {
        out += '<p class="rp-note">open (unsettled) candidates: ' + s.open_trades.length + "</p>";
      }
    });
    $("#strat-body").innerHTML = out;
  }

  function card(label, value) {
    return '<div class="rp-card"><h4>' + esc(label) + '</h4><div class="v">' +
      (typeof value === "number" ? value : esc(String(value))) + "</div></div>";
  }

  // ---- audit ----------------------------------------------------------------
  function renderAudit(d) {
    var a = d.audit.A5_resolution_crosscheck;
    var head = '<div class="rp-grid">' +
      card("events in scope", a.events_total) +
      card("agree with official", a.events_agree) +
      card("DISAGREE", a.events_disagree) +
      card("unmatched (flagged)", a.events_unmatched) +
      "</div>" +
      '<p class="rp-note">' + esc(a.statement) + "</p>";
    var rows = (a.rows || []).map(function (r) {
      var official = r.official_row
        ? esc((r.official_row.teams || []).join(" vs ")) + " — winner <strong>" +
          esc(r.official_row.winner) + "</strong><br>" +
          '<a href="' + esc(r.official_row.source) + '">' + esc(r.official_row.file) + "</a>" +
          " · retrieved " + esc(r.official_row.retrieved_at || "—") +
          " · sha256 " + esc(String(r.official_row.sha256 || "—").slice(0, 12)) + "…"
        : '<span class="rp-note">' + esc(r.reason || "—") + "</span>";
      var legs = (r.legs || []).map(function (l) {
        return esc(l.title) + ": exchange <strong>" + esc(l.kalshi_result) +
          "</strong> vs official-expected <strong>" + esc(l.expected_result) + "</strong> " +
          (l.agree ? "✓" : "✗") +
          (l.api_market_url ? ' · <a href="' + esc(l.api_market_url) + '">market</a>' : "");
      }).join("<br>");
      return "<tr><td>" + esc(r.event_ticker) + "</td><td>" + esc(r.date || "—") + "</td>" +
        "<td>" + esc((r.kalshi_teams || []).join(" / ")) + "</td>" +
        "<td>" + statusBadge(r.status) + "</td>" +
        "<td>" + legs + "</td><td>" + official + "</td></tr>";
    }).join("");
    $("#audit-body").innerHTML = head +
      '<table class="rp"><tr><th>event</th><th>date</th><th>Kalshi teams</th><th>status</th>' +
      "<th>legs</th><th>official row</th></tr>" + rows + "</table>" +
      '<p class="rp-note">Sources: ' + (a.sources || []).map(esc).join(" · ") + "</p>";
  }

  // ---- data -----------------------------------------------------------------
  function renderData(d) {
    var p = d.panel;
    var cards = '<div class="rp-grid">' +
      card("captures merged", p.captures_used) +
      card("unique price points", p.panel_points_unique) +
      card("tickers in panel", p.tickers_in_panel) +
      card("tickers with result", p.tickers_with_result) +
      card("fetched candle points", p.fetched_points || 0) +
      card("order-book snapshots", p.liquidity_snapshots) +
      "</div>";
    var prov = (d.sources || []).map(function (s) {
      var link = s.url ? '<a href="' + esc(s.url) + '">' + esc(s.name) + "</a>" : esc(s.name);
      return "<tr><td>" + link + "</td><td>" + esc(s.path || (s.paths || []).join(", ")) + "</td>" +
        "<td>" + esc(s.data_class || "—") + "</td>" +
        '<td class="rp-note">' + esc(s.generated_at || s.retrieved_window || "—") + "</td></tr>";
    }).join("");
    $("#data-body").innerHTML = cards +
      '<table class="rp"><tr><th>source</th><th>path</th><th>data class</th><th>generated / retrieved</th></tr>' +
      prov + "</table>" +
      '<p class="rp-note">Merge rule: capture panel &gt; A1-U2 fetched candles &gt; marketlab backfill, ' +
      "conflicts counted in <code>panel.merge_stats</code>. Panel window: " +
      esc(new Date(p.panel_t_min * 1000).toISOString()) + " → " +
      esc(new Date(p.panel_t_max * 1000).toISOString()) + ".</p>" +
      '<p class="rp-note">Statistics: ' + esc(JSON.stringify(d.statistics)) + "</p>";
  }

  // ---- limits ---------------------------------------------------------------
  function renderLimits(d) {
    $("#limits-list").innerHTML = (d.limitations || []).map(function (l) {
      return "<li>" + esc(l) + "</li>";
    }).join("");
    $("#promo-note").textContent = d.promotion_rule_note || "";
  }
})();
