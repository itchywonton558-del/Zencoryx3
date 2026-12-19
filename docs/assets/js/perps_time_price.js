/* Perps × time page renderer — reads docs/data/perps_time_price.json (schema perps_time_price/1).
   Static, no inference: every cell comes from the JSON; missing renders as Z's em dash. */
(async () => {
  try {
    const d = await Z.data("perps_time_price.json");

    const usable = Object.values(d.families).reduce((a, f) => a + (f.rows_usable || 0), 0);
    const total = Object.values(d.families).reduce((a, f) => a + (f.rows_total || 0), 0);
    Z.banner(Z.q("pp-banner"), {
      tone: "sim",
      title: `${total.toLocaleString()} perp-family rows recorded · ${usable.toLocaleString()} usable · ${d.annotated_jumps_perp_families.length} annotated ≥10¢ jumps`,
      text: "Descriptive research on recorded public snapshots of the Kalshi demo exchange. " + d.note,
      items: [
        "Usable = two-sided mid or last trade AND a close_time; unusable rows are counted, never filled (F-PP-3).",
        "No resolution outcomes exist in the corpus (F-PP-1) — convergence-to-settlement is NOT measured.",
        "Position marks are last observed quotes, not settlements; account_verified=false.",
      ],
    });

    Z.stats(Z.q("pp-stats"), [
      { label: "index S&P at-hour", value: d.families.index_sp_at_hour ? d.families.index_sp_at_hour.rows_usable : "—", sub: "usable rows / " + (d.families.index_sp_at_hour ? d.families.index_sp_at_hour.rows_total : "—") },
      { label: "FX at-hour", value: d.families.fx_at_hour ? d.families.fx_at_hour.rows_usable : "—", sub: "usable rows / " + (d.families.fx_at_hour ? d.families.fx_at_hour.rows_total : "—") },
      { label: "hourly demo BTC futures", value: d.families.demo_btc_hourly ? d.families.demo_btc_hourly.rows_usable : "—", sub: "usable rows / " + (d.families.demo_btc_hourly ? d.families.demo_btc_hourly.rows_total : "—") },
      { label: "weather + gas", value: (d.families.weather_daily_high ? d.families.weather_daily_high.rows_usable : 0) + (d.families.weather_hourly_temp ? d.families.weather_hourly_temp.rows_usable : 0) + (d.families.gas_daily ? d.families.gas_daily.rows_usable : 0), sub: "usable rows (daily highs + hourly temp + gas)" },
    ]);

    const ttbOrder = ["0-15m", "15m-1h", "1h-6h", "6h-24h", "24h-72h", "72h+"];
    Z.table(Z.q("pp-q1"), {
      columns: [
        { label: "Time to close", key: "bucket" },
        { label: "Median quoted spread", key: "spread", num: true, hint: "yes_ask − yes_bid, two-sided rows only" },
        { label: "n (spread)", key: "nsp", num: true },
        { label: "Median top-of-book size", key: "depth", num: true, hint: "contracts available at the ask" },
        { label: "n (depth)", key: "ndepth", num: true },
      ],
      rows: ttbOrder.map((b) => ({
        bucket: b,
        spread: d.q1_spread_by_time_to_close[b] ? d.q1_spread_by_time_to_close[b].value : null,
        nsp: d.q1_spread_by_time_to_close[b] ? d.q1_spread_by_time_to_close[b].n_obs : null,
        depth: d.q1_depth_by_time_to_close[b] ? d.q1_depth_by_time_to_close[b].value : null,
        ndepth: d.q1_depth_by_time_to_close[b] ? d.q1_depth_by_time_to_close[b].n_obs : null,
      })),
    });

    Z.table(Z.q("pp-q2"), {
      columns: [
        { label: "Time to close", key: "bucket" },
        { label: "Mean |Δprice| per hour", key: "rate", num: true },
        { label: "n pairs", key: "np", num: true },
        { label: "≥10¢ jumps up", key: "up", num: true },
        { label: "≥10¢ jumps down", key: "down", num: true },
      ],
      rows: ttbOrder.map((b) => ({
        bucket: b,
        rate: d.q2_absdiff_rate_by_time_to_close[b] ? d.q2_absdiff_rate_by_time_to_close[b].mean_abs_diff_per_hour : null,
        np: d.q2_absdiff_rate_by_time_to_close[b] ? d.q2_absdiff_rate_by_time_to_close[b].n_pairs : null,
        up: d.q2_jumps_by_time_to_close[b] ? d.q2_jumps_by_time_to_close[b].up : null,
        down: d.q2_jumps_by_time_to_close[b] ? d.q2_jumps_by_time_to_close[b].down : null,
      })),
    });

    Z.table(Z.q("pp-q3"), {
      columns: [
        { label: "Family", key: "fam" },
        { label: "lag-1 ρ of Δprice", key: "rho", num: true },
        { label: "n deltas", key: "n", num: true },
        { label: "Reading", key: "read" },
      ],
      rows: Object.entries(d.q3_lag1_autocorr_by_family).map(([fam, v]) => ({
        fam,
        rho: v.rho,
        n: v.n_deltas,
        read: v.rho === null ? v.status : (v.rho > 0 ? "momentum-leaning (descriptive)" : "reversion-leaning (descriptive)"),
      })),
    });

    // Q4: compact — top 4 jumpiest hours per family
    const q4rows = [];
    Object.entries(d.q4_jump_rate_by_hour_utc).forEach(([fam, hours]) => {
      const top = hours.filter((h) => h.n_pairs >= 5 && h.jump_rate !== null)
        .sort((a, b) => b.jump_rate - a.jump_rate).slice(0, 4);
      top.forEach((h) => q4rows.push({
        fam, hour: String(h.hour_utc).padStart(2, "0") + ":00Z",
        rate: h.jump_rate, np: h.n_pairs, up: h.jumps_up, down: h.jumps_down,
      }));
    });
    Z.table(Z.q("pp-q4"), {
      columns: [
        { label: "Family", key: "fam" },
        { label: "Hour (UTC)", key: "hour", mono: true },
        { label: "Jump rate", key: "rate", num: true },
        { label: "n pairs", key: "np", num: true },
        { label: "up / down", key: "ud", num: true },
      ],
      rows: q4rows.map((r) => ({ ...r, ud: r.up + " / " + r.down })),
      empty: "No family reached 5 pairs in an hour.",
    });

    Z.table(Z.q("pp-q5"), {
      columns: [
        { label: "Contract", key: "ticker", mono: true },
        { label: "Family", key: "family" },
        { label: "Side", key: "side" },
        { label: "Entry (¢)", key: "entry_price_cents", num: true },
        { label: "Last observed mid (¢)", key: "last_marked_mid_cents", num: true },
        { label: "Move (¢)", key: "move", num: true },
        { label: "obs points", key: "n_observed_points", num: true },
      ],
      rows: (d.q5_position_paths_marked_at_last_quote || []).map((p) => ({
        ...p,
        move: (p.entry_price_cents != null && p.last_marked_mid_cents != null)
          ? Math.round((p.last_marked_mid_cents - p.entry_price_cents) * 100) / 100 : null,
      })),
    });

    Z.table(Z.q("pp-jumps"), {
      columns: [
        { label: "When (UTC)", key: "ts_after", mono: true },
        { label: "Contract", key: "ticker", mono: true },
        { label: "Δ (¢)", key: "deltac", num: true },
        { label: "Direction", key: "direction" },
        { label: "Cause", key: "cause_status" },
        { label: "Market", key: "link" },
      ],
      rows: (d.annotated_jumps_perp_families || []).slice(0, 25).map((j) => ({
        ...j,
        deltac: Math.round(j.delta * 10000) / 100,
        link: Z.link(j.market_url || "", "recorded snapshot"),
      })),
      empty: "No annotated jumps in perp-style families.",
    });

    Z.table(Z.q("pp-flags"), {
      columns: [
        { label: "ID", key: "id", mono: true },
        { label: "What is missing / limited", key: "what" },
        { label: "Evidence", key: "source", mono: true },
      ],
      rows: d.flags || [],
    });
  } catch (e) {
    Z.fail(Z.q("pp-banner"), e);
  }
})();
