/* Zencoryx3 — shared UI helpers. No dependencies, no build step. */
(function () {
  "use strict";

  const NAV = [
    { label: "Overview", links: [
      ["index.html", "Dashboard"],
      ["executive-summary.html", "Executive summary"],
      ["methodology.html", "Methodology"],
    ]},
    { label: "Surfaces", links: [
      ["projections.html", "Projections (safe)"],
      ["picks.html", "Picks (gated)"],
      ["props.html", "Daily props & parlays"],
      ["props-board.html", "9-of-10 board (evidence)"],
      ["morning-props.html", "Morning props (9-of-10)"],
      ["flagged.html", "Flagged for review"],
    ]},
    { label: "Data", links: [
      ["slate.html", "Slate & results"],
      ["verified-slate.html", "Verified slate (live)"],
      ["injuries.html", "Injuries"],
      ["player.html", "Player receipts"],
      ["rotations.html", "Rotations"],
    ]},
    { label: "Markets", links: [
      ["live-sports.html", "Live sports board"],
      ["cross-venue.html", "Cross-venue check (DK vs Kalshi)"],
      ["dk-feed.html", "DK price feed (official)"],
      ["edge-board.html", "Daily edge board"],
      ["kalshi.html", "Live tracker"],
      ["events.html", "Events & settlement"],
      ["paper.html", "Paper portfolio"],
      ["trade-analytics.html", "Trade analytics"],
      ["ledger.html", "Ledger"],
      ["../demo-trades.html", "Demo trades (live orders)"],
    ]},
    { label: "Research", links: [
      ["strategies.html", "Strategy leaderboard"],
      ["market-lab.html", "Market lab (replays)"],
      ["timeprice.html", "Time-price study"],
      ["time-price.html", "Time × price study"],
      ["time-price-robustness.html", "Time–price robustness"],
      ["execution-quality.html", "Execution quality"],
      ["perps-time-price.html", "Perps × time (index/FX/futures/weather)"],
      ["validation.html", "Validation & robustness"],
      ["falsification.html", "Falsification audit"],
      ["verification.html", "Verification audit"],
    ]},
    { label: "Project", links: [
      ["sources.html", "Source registry & reachability"],
      ["questions.html", "Open questions"],
      ["suggestions.html", "Suggestions"],
      ["limitations.html", "Limitations"],
      ["coordination.html", "Coordination"],
    ]},
  ];

  const cache = new Map();

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") node.className = v;
        else if (k === "html") node.innerHTML = v;
        else if (k === "text") node.textContent = v;
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
        else node.setAttribute(k, v);
      }
    }
    if (children) {
      (Array.isArray(children) ? children : [children]).forEach((c) => {
        if (c === null || c === undefined) return;
        node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
      });
    }
    return node;
  }

  function q(id) { return document.getElementById(id); }

  async function data(name) {
    if (cache.has(name)) return cache.get(name);
    const p = fetch("data/" + name, { cache: "no-store" }).then((r) => {
      if (!r.ok) throw new Error(name + ": HTTP " + r.status);
      return r.json();
    });
    cache.set(name, p);
    return p;
  }

  const fmt = {
    pct: (v, d = 1) => (v === null || v === undefined || Number.isNaN(v)) ? "—" : (v * 100).toFixed(d) + "%",
    pctPts: (v, d = 1) => (v === null || v === undefined) ? "—" : (v >= 0 ? "+" : "") + (v * 100).toFixed(d) + " pts",
    usd: (v, d = 2) => (v === null || v === undefined || Number.isNaN(v)) ? "—" : "$" + Number(v).toFixed(d),
    cents: (v) => (v === null || v === undefined) ? "—" : "$" + Number(v).toFixed(2),
    num: (v, d = 2) => (v === null || v === undefined || Number.isNaN(v)) ? "—" : Number(v).toFixed(d),
    int: (v) => (v === null || v === undefined) ? "—" : String(Math.round(v)),
    signed: (v, d = 3) => (v === null || v === undefined) ? "—" : (v >= 0 ? "+" : "") + Number(v).toFixed(d),
    ts: (s) => {
      if (!s) return "—";
      const d = new Date(s);
      if (Number.isNaN(d.getTime())) return String(s);
      return d.toISOString().replace("T", " ").replace("Z", " UTC").replace(/\.\d+/, "");
    },
    time: (ms) => {
      const d = new Date(ms);
      return d.toISOString().slice(11, 19) + "Z";
    },
    short: (s, n = 14) => (!s ? "—" : s.length > n ? s.slice(0, n) + "…" : s),
  };

  function badge(status, label) {
    const s = String(status || "").toUpperCase();
    const map = {
      VERIFIED: "verified", UNVERIFIED: "unverified", STALE: "stale",
      SIMULATED: "simulated", BLOCKED: "blocked", GATED: "blocked",
      LIVE: "verified", FLAGGED: "danger", MIXED: "neutral",
    };
    return el("span", { class: "badge " + (map[s] || "neutral"), text: label || status || "—" });
  }

  function passBadge(ok) {
    return el("span", { class: "badge " + (ok ? "pass" : "fail"), text: ok ? "pass" : "fail" });
  }

  const table = (container, opts) => {
    if (!container) return;
    container.textContent = "";
    const cols = opts.columns;
    const wrap = el("div", { class: "table-wrap" });
    const t = el("table");
    const thead = el("thead");
    const htr = el("tr");
    cols.forEach((c) => htr.appendChild(el("th", {
      class: (c.num ? "num " : "") + (c.mono ? "mono " : ""), text: c.label, title: c.hint || "",
    })));
    thead.appendChild(htr);
    t.appendChild(thead);
    const tbody = el("tbody");
    const rows = opts.rows || [];
    if (!rows.length) {
      const tr = el("tr", { class: "empty-row" });
      tr.appendChild(el("td", { colspan: String(cols.length), text: opts.empty || "No rows." }));
      tbody.appendChild(tr);
    } else {
      rows.forEach((row, i) => {
        const tr = el("tr", { class: opts.rowClass ? opts.rowClass(row, i) : "" });
        cols.forEach((c) => {
          const td = el("td", { class: (c.num ? "num " : "") + (c.mono ? "mono " : "") });
          let content;
          if (c.render) content = c.render(row, i);
          else content = row[c.key];
          if (content === null || content === undefined || content === "") content = "—";
          // Numbers, booleans and anything else non-Node get coerced to text: appendChild on a
          // primitive throws "parameter 1 is not of type 'Node'" and blanks the whole table.
          if (content instanceof Node) td.appendChild(content);
          else td.textContent = String(content);
          if (c.sub) {
            const s = c.sub(row, i);
            if (s) td.appendChild(el("span", { class: "sub", text: s }));
          }
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
    }
    t.appendChild(tbody);
    wrap.appendChild(t);
    container.appendChild(wrap);
  };

  function banner(container, opts) {
    if (!container) return;
    container.textContent = "";
    const b = el("div", { class: "banner " + (opts.tone || "") });
    if (opts.title) b.appendChild(el("h3", { text: opts.title }));
    if (opts.text) b.appendChild(el("p", { text: opts.text }));
    if (opts.html) b.appendChild(el("div", { html: opts.html }));
    if (opts.items && opts.items.length) {
      const ul = el("ul", { class: "items" });
      opts.items.slice(0, 12).forEach((it) => ul.appendChild(el("li", { text: it })));
      if (opts.items.length > 12) ul.appendChild(el("li", { text: "… " + (opts.items.length - 12) + " more" }));
      b.appendChild(ul);
    }
    container.appendChild(b);
  }

  function stats(container, items) {
    if (!container) return;
    container.textContent = "";
    items.forEach((it) => {
      const card = el("div", { class: "card stat " + (it.tone || "") });
      card.appendChild(el("span", { class: "label", text: it.label }));
      card.appendChild(el("span", { class: "value " + (it.small ? "sm" : ""), text: it.value === undefined ? "—" : String(it.value) }));
      if (it.sub) card.appendChild(el("span", { class: "sub", text: it.sub }));
      container.appendChild(card);
    });
  }

  function link(url, label, cls) {
    return el("a", { href: url, target: url.startsWith("http") ? "_blank" : null, rel: "noopener", class: cls || "", text: label });
  }

  function renderChrome() {
    const host = q("site-nav");
    if (host) {
      host.className = "site-header";
      const inner = el("div", { class: "header-inner" });
      inner.appendChild(el("a", { class: "brand", href: "index.html" }, [
        el("span", { class: "brand-mark", text: "Z" }),
        el("span", {}, [document.createTextNode("Zencoryx3"), el("small", { text: "evidence-gated research" })]),
      ]));
      const nav = el("nav", { class: "nav", "aria-label": "Primary" });
      const here = location.pathname.split("/").pop() || "index.html";
      NAV.forEach((group) => {
        const g = el("div", { class: "nav-group", "data-open": "false" });
        const btn = el("button", { type: "button", text: group.label, "aria-expanded": "false" });
        const menu = el("div", { class: "nav-menu" });
        group.links.forEach(([href, label]) => {
          const a = el("a", { href: href, text: label });
          if (href === here) a.classList.add("active");
          menu.appendChild(a);
        });
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          const open = g.getAttribute("data-open") === "true";
          document.querySelectorAll('.nav-group').forEach((n) => n.setAttribute("data-open", "false"));
          g.setAttribute("data-open", open ? "false" : "true");
          btn.setAttribute("aria-expanded", open ? "false" : "true");
        });
        g.appendChild(btn);
        g.appendChild(menu);
        nav.appendChild(g);
      });
      document.addEventListener("click", () => {
        document.querySelectorAll('.nav-group').forEach((n) => n.setAttribute("data-open", "false"));
      });
      inner.appendChild(nav);
      host.appendChild(inner);
    }

    const foot = q("page-footer");
    if (foot) {
      foot.className = "site-footer";
      const inner = el("div", { class: "footer-inner" });
      const left = el("div", {}, [
        el("div", { text: "Zencoryx3 · research dashboard · paper trading only" }),
        el("div", { class: "small", text: "Blank cells are unverified, not zero. Simulated rows are watermarked. Nothing here is betting advice." }),
      ]);
      const right = el("div", { class: "small" }, [
        link("https://github.com/itchywonton558-del/Zencoryx3", "Repository"),
        document.createTextNode(" · "),
        link("limitations.html", "Limitations"),
        document.createTextNode(" · "),
        link("flagged.html", "Flagged for review"),
      ]);
      inner.appendChild(left);
      inner.appendChild(right);
      foot.appendChild(inner);
    }
  }

  function fail(container, err) {
    if (!container) return;
    banner(container, {
      tone: "blocked",
      title: "Could not load data",
      text: String(err && err.message ? err.message : err),
      items: ["Serve this page over HTTP (GitHub Pages does). Opening the file directly blocks fetch()."],
    });
  }

  window.Z = { el, q, data, fmt, badge, passBadge, table, banner, stats, link, renderChrome, fail, NAV };
  document.addEventListener("DOMContentLoaded", renderChrome);
})();
