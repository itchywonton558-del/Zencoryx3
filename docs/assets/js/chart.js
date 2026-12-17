/* Minimal canvas time-series chart for contract prices.
   - x = time, with a selectable window (seconds → hours → all)
   - y = contract price in dollars, 0..1
   - jump markers at moves >= $0.10
   - hover crosshair + tooltip, DPR-aware, resize-aware
   No dependency, ~200 lines, no chart junk. */
(function () {
  "use strict";

  class PriceChart {
    constructor(canvas, opts) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.points = [];            // [{t: ms, v: number}]
      this.markers = [];           // [{t: ms, delta: number}]
      this.windowMs = (opts && opts.windowMs) || 5 * 60 * 1000;
      this.yMin = (opts && opts.yMin) != null ? opts.yMin : 0;
      this.yMax = (opts && opts.yMax) != null ? opts.yMax : 1;
      this.hover = null;
      this.onHover = (opts && opts.onHover) || null;
      this._bind();
      this.resize();
    }

    _bind() {
      const ro = new ResizeObserver(() => { this.resize(); this.draw(); });
      ro.observe(this.canvas);
      this.canvas.addEventListener("mousemove", (e) => {
        const r = this.canvas.getBoundingClientRect();
        this.hover = { x: e.clientX - r.left, y: e.clientY - r.top };
        this.draw();
      });
      this.canvas.addEventListener("mouseleave", () => {
        this.hover = null;
        this.draw();
        if (this.onHover) this.onHover(null);
      });
    }

    resize() {
      const dpr = window.devicePixelRatio || 1;
      const w = this.canvas.clientWidth || 600;
      const h = (this.canvas.dataset.height && Number(this.canvas.dataset.height)) || 280;
      this.canvas.width = Math.round(w * dpr);
      this.canvas.height = Math.round(h * dpr);
      this.canvas.style.height = h + "px";
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.w = w;
      this.h = h;
    }

    setData(points) { this.points = points.slice(); this.draw(); }
    push(p) { this.points.push(p); if (this.points.length > 20000) this.points.shift(); this.draw(); }
    setMarkers(m) { this.markers = m.slice(); }
    setWindow(ms) { this.windowMs = ms; this.draw(); }
    setRange(min, max) { this.yMin = min; this.yMax = max; this.draw(); }
    last() { return this.points.length ? this.points[this.points.length - 1] : null; }

    visible() {
      if (!this.points.length) return [];
      const t1 = this.points[this.points.length - 1].t;
      const t0 = this.windowMs === Infinity ? this.points[0].t : t1 - this.windowMs;
      return this.points.filter((p) => p.t >= t0);
    }

    draw() {
      const { ctx, w, h } = this;
      if (!w || !h) return;
      const padL = 46, padR = 12, padT = 10, padB = 22;
      const plotW = Math.max(10, w - padL - padR);
      const plotH = Math.max(10, h - padT - padB);
      const vis = this.visible();

      ctx.clearRect(0, 0, w, h);

      const t1 = vis.length ? vis[vis.length - 1].t : Date.now();
      const t0 = this.windowMs === Infinity ? (vis.length ? vis[0].t : t1 - 60000) : t1 - this.windowMs;
      const xOf = (t) => padL + (Math.max(t0, Math.min(t1, t)) - t0) / Math.max(1, t1 - t0) * plotW;
      const yOf = (v) => padT + (1 - (v - this.yMin) / (this.yMax - this.yMin)) * plotH;

      // grid + y labels
      ctx.font = "11px ui-monospace, monospace";
      ctx.textBaseline = "middle";
      const yTicks = 5;
      for (let i = 0; i <= yTicks; i++) {
        const val = this.yMin + (i / yTicks) * (this.yMax - this.yMin);
        const y = yOf(val);
        ctx.strokeStyle = "rgba(36,49,63,0.9)";
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + plotW, y); ctx.stroke();
        ctx.fillStyle = "#6b7f92";
        ctx.textAlign = "right";
        ctx.fillText("$" + val.toFixed(2), padL - 6, y);
      }

      // x labels
      const span = t1 - t0;
      const xTicks = Math.max(2, Math.min(6, Math.floor(plotW / 110)));
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      for (let i = 0; i <= xTicks; i++) {
        const t = t0 + (i / xTicks) * span;
        const x = xOf(t);
        ctx.fillStyle = "#6b7f92";
        ctx.fillText(this._timeLabel(t, span), x, padT + plotH + 6);
      }

      if (vis.length > 1) {
        // area
        const grad = ctx.createLinearGradient(0, padT, 0, padT + plotH);
        grad.addColorStop(0, "rgba(56,189,248,0.24)");
        grad.addColorStop(1, "rgba(56,189,248,0.01)");
        ctx.beginPath();
        ctx.moveTo(xOf(vis[0].t), padT + plotH);
        vis.forEach((p) => ctx.lineTo(xOf(p.t), yOf(p.v)));
        ctx.lineTo(xOf(vis[vis.length - 1].t), padT + plotH);
        ctx.closePath();
        ctx.fillStyle = grad;
        ctx.fill();

        // line
        ctx.beginPath();
        vis.forEach((p, i) => {
          const x = xOf(p.t), y = yOf(p.v);
          if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        });
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 1.6;
        ctx.stroke();

        // last price marker + dashed reference
        const last = vis[vis.length - 1];
        const ly = yOf(last.v);
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "rgba(232,238,245,0.28)";
        ctx.beginPath(); ctx.moveTo(padL, ly); ctx.lineTo(padL + plotW, ly); ctx.stroke();
        ctx.setLineDash([]);
        ctx.beginPath();
        ctx.arc(xOf(last.t), ly, 3.2, 0, Math.PI * 2);
        ctx.fillStyle = "#4ade80";
        ctx.fill();

        // jump markers
        this.markers.forEach((m) => {
          if (m.t < t0 || m.t > t1) return;
          const x = xOf(m.t);
          const up = m.delta >= 0;
          const y = up ? padT + 8 : padT + plotH - 8;
          ctx.beginPath();
          ctx.moveTo(x, y + (up ? 7 : -7));
          ctx.lineTo(x - 5, y + (up ? 0 : 0) + (up ? 0 : 0));
          ctx.lineTo(x + 5, y);
          ctx.closePath();
          ctx.fillStyle = up ? "rgba(251,191,36,0.9)" : "rgba(248,113,113,0.9)";
          ctx.fill();
        });
      } else {
        ctx.fillStyle = "#6b7f92";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("waiting for ticks…", padL + plotW / 2, padT + plotH / 2);
      }

      // hover crosshair + tooltip
      if (this.hover && vis.length) {
        const tAt = t0 + ((this.hover.x - padL) / plotW) * (t1 - t0);
        let nearest = vis[0];
        for (const p of vis) if (Math.abs(p.t - tAt) < Math.abs(nearest.t - tAt)) nearest = p;
        const hx = xOf(nearest.t), hy = yOf(nearest.v);
        ctx.strokeStyle = "rgba(232,238,245,0.25)";
        ctx.beginPath(); ctx.moveTo(hx, padT); ctx.lineTo(hx, padT + plotH); ctx.stroke();
        ctx.beginPath(); ctx.arc(hx, hy, 3, 0, Math.PI * 2); ctx.fillStyle = "#e8eef5"; ctx.fill();

        const label = "$" + nearest.v.toFixed(3) + "  " + new Date(nearest.t).toISOString().slice(11, 19) + "Z";
        ctx.font = "11px ui-monospace, monospace";
        const tw = ctx.measureText(label).width + 14;
        const bx = Math.min(Math.max(padL, hx - tw / 2), padL + plotW - tw);
        ctx.fillStyle = "rgba(11,15,20,0.94)";
        ctx.strokeStyle = "#2f4050";
        ctx.beginPath();
        ctx.roundRect ? ctx.roundRect(bx, padT + 2, tw, 20, 5) : ctx.rect(bx, padT + 2, tw, 20);
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = "#e8eef5";
        ctx.textAlign = "left"; ctx.textBaseline = "middle";
        ctx.fillText(label, bx + 7, padT + 12);
        if (this.onHover) this.onHover(nearest);
      }
    }

    _timeLabel(t, span) {
      const d = new Date(t);
      const iso = d.toISOString();
      if (span <= 5 * 60 * 1000) return iso.slice(11, 19);
      if (span <= 6 * 60 * 60 * 1000) return iso.slice(11, 16);
      if (span <= 48 * 60 * 60 * 1000) return iso.slice(5, 10) + " " + iso.slice(11, 16);
      return iso.slice(5, 10);
    }
  }

  function sparkline(canvas, values, color) {
    const ctx = canvas.getContext("2d");
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth || 120, h = canvas.clientHeight || 28;
    canvas.width = w * dpr; canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    if (!values || values.length < 2) return;
    const min = Math.min(...values), max = Math.max(...values);
    const xOf = (i) => (i / (values.length - 1)) * w;
    const yOf = (v) => h - ((v - min) / Math.max(1e-9, max - min)) * (h - 2) - 1;
    ctx.beginPath();
    values.forEach((v, i) => (i ? ctx.lineTo(xOf(i), yOf(v)) : ctx.moveTo(xOf(i), yOf(v))));
    ctx.strokeStyle = color || "#38bdf8";
    ctx.lineWidth = 1.2;
    ctx.stroke();
  }

  window.PriceChart = PriceChart;
  window.sparkline = sparkline;
})();
