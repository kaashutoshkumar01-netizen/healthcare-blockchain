"use strict";
/* Small dependency-free SVG charts: bar, donut (pie), line, histogram.
   Each chart is real SVG (no canvas, no inline script, no outside library), so the strict CSP stays in place.
   Colours come from CSS variables (--c1..--c6) so every palette and dark mode works. Every chart has a text version
   (a data table inside "Show data") so nothing depends on colour or on seeing the picture. */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const T = (s) => (window.hbT ? window.hbT(s) : s);
  const col = (i) => `var(--c${(i % 6) + 1})`;
  const num = (n) => (Math.abs(n) >= 1000 ? n.toLocaleString("en-IN") : String(Math.round(n * 100) / 100));
  const niceMax = (m) => { if (m <= 0) return 1; if (m <= 10) return Math.max(2, Math.ceil(m / 2) * 2); const p = Math.pow(10, Math.floor(Math.log10(m))); const f = m / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p; };
  const shorten = (s, n) => (String(s).length > n ? String(s).slice(0, n - 1) + "…" : String(s));

  // entries: [{label, value}]
  function norm(data) {
    if (Array.isArray(data)) return data.map((d) => ({ label: String(d.label), value: +(d.value ?? d.count ?? 0) }));
    return Object.entries(data || {}).map(([k, v]) => ({ label: String(k), value: +v }));
  }

  function frame(el, opts) {
    // el holds: <figure class="chart"><figcaption/><div class="chart-plot"/><details/></figure>
    if (!el._built) {
      el.innerHTML = `<figure class="chart"><figcaption></figcaption><div class="chart-plot"></div><details class="chart-data"><summary>Show data</summary><div class="chart-table"></div></details></figure>`;
      el._built = true;
      if (window.ResizeObserver) {
        let w = 0, t;
        new ResizeObserver(() => { const nw = Math.round(el.clientWidth); if (nw && nw !== w) { w = nw; clearTimeout(t); t = setTimeout(() => el._draw && el._draw(), 60); } }).observe(el);
      }
    }
    el.querySelector("figcaption").textContent = opts.title || "";
    return el.querySelector(".chart-plot");
  }

  function dataTable(el, rows, head, pctOf) {
    const tot = pctOf ? rows.reduce((a, r) => a + r.value, 0) : 0;
    el.querySelector(".chart-table").innerHTML = `<table><thead><tr><th scope="col">${esc(head[0])}</th><th scope="col">${esc(head[1])}</th>${pctOf ? "<th scope=\"col\">%</th>" : ""}</tr></thead><tbody>` +
      rows.map((r) => `<tr><td>${esc(r.label)}</td><td>${esc(num(r.value))}</td>${pctOf ? `<td>${tot ? Math.round((r.value / tot) * 100) : 0}%</td>` : ""}</tr>`).join("") + "</tbody></table>";
  }

  function empty(plot) { plot.innerHTML = `<p class="hint chart-empty">${esc(T("No data yet"))}</p>`; }
  const aria = (kind, title, rows) => `role="img" aria-label="${esc(title + ". " + kind + ": " + rows.slice(0, 12).map((r) => r.label + " " + num(r.value)).join(", "))}"`;

  /* ---------- bar (vertical, or horizontal for long labels) ---------- */
  function bar(el, data, opts = {}) {
    const rows = norm(data), plot = frame(el, opts);
    el._draw = () => bar(el, data, opts);
    dataTable(el, rows, [opts.xName || "Category", opts.yName || "Count"]);
    if (!rows.length || rows.every((r) => !r.value)) return empty(plot);
    const W = Math.max(240, Math.round(el.clientWidth) || 480), max = niceMax(Math.max(...rows.map((r) => r.value)));
    let svg;
    if (opts.horizontal) {
      const lab = Math.min(150, Math.max(...rows.map((r) => shorten(r.label, 22).length)) * 6.6 + 8), rowH = 26, H = rows.length * rowH + 22, pw = W - lab - 44;
      svg = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" ${aria("Bar chart", opts.title || "", rows)}>` + rows.map((r, i) => {
        const y = i * rowH + 4, w = Math.max(r.value ? 2 : 0, (r.value / max) * pw);
        return `<g><title>${esc(r.label)}: ${esc(num(r.value))}</title><text class="ax" x="${lab - 6}" y="${y + 14}" text-anchor="end">${esc(shorten(r.label, 22))}</text><rect x="${lab}" y="${y}" width="${w}" height="18" rx="3" fill="${col(opts.single ? 0 : i)}"/><text class="vl" x="${lab + w + 5}" y="${y + 14}">${esc(num(r.value))}</text></g>`;
      }).join("") + "</svg>";
    } else {
      const H = 230, pl = 40, pb = 46, pt = 16, pw = W - pl - 8, ph = H - pb - pt, bw = pw / rows.length, many = rows.length > Math.floor(pw / 52);
      const grid = [0, 0.5, 1].map((f) => `<line class="gr" x1="${pl}" x2="${W - 8}" y1="${pt + ph * (1 - f)}" y2="${pt + ph * (1 - f)}"/><text class="ax" x="${pl - 6}" y="${pt + ph * (1 - f) + 4}" text-anchor="end">${esc(num(max * f))}</text>`).join("");
      svg = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" ${aria("Bar chart", opts.title || "", rows)}>${grid}` + rows.map((r, i) => {
        const h = (r.value / max) * ph, x = pl + i * bw + bw * 0.15, w = bw * 0.7;
        return `<g><title>${esc(r.label)}: ${esc(num(r.value))}</title><rect x="${x}" y="${pt + ph - h}" width="${w}" height="${Math.max(h, r.value ? 2 : 0)}" rx="3" fill="${col(opts.single ? 0 : i)}"/>${bw > 30 ? `<text class="vl" x="${x + w / 2}" y="${pt + ph - h - 4}" text-anchor="middle">${esc(num(r.value))}</text>` : ""}` +
          (many ? `<text class="ax" transform="translate(${x + w / 2},${pt + ph + 12}) rotate(-35)" text-anchor="end">${esc(shorten(r.label, 12))}</text>` : `<text class="ax" x="${x + w / 2}" y="${pt + ph + 16}" text-anchor="middle">${esc(shorten(r.label, 12))}</text>`) + "</g>";
      }).join("") + "</svg>";
    }
    plot.innerHTML = svg;
  }

  /* ---------- donut / pie ---------- */
  function pie(el, data, opts = {}) {
    const rows = norm(data).filter((r) => r.value > 0), plot = frame(el, opts);
    el._draw = () => pie(el, data, opts);
    dataTable(el, norm(data), [opts.xName || "Category", opts.yName || "Count"], true);
    if (!rows.length) return empty(plot);
    const total = rows.reduce((a, r) => a + r.value, 0), S = 150, R = 70, r0 = opts.solid ? 0 : 42, c = S / 2;
    let a0 = -Math.PI / 2;
    const slices = rows.map((r, i) => {
      const frac = r.value / total, a1 = a0 + frac * Math.PI * 2 - (rows.length > 1 ? 0.012 : 0), big = frac > 0.5 ? 1 : 0;
      const p = (rad, a) => [c + rad * Math.cos(a), c + rad * Math.sin(a)];
      let d;
      if (rows.length === 1) d = `M${c - R},${c} a${R},${R} 0 1,0 ${2 * R},0 a${R},${R} 0 1,0 ${-2 * R},0 ${r0 ? `M${c - r0},${c} a${r0},${r0} 0 1,1 ${2 * r0},0 a${r0},${r0} 0 1,1 ${-2 * r0},0` : ""}`;
      else { const [x0, y0] = p(R, a0), [x1, y1] = p(R, a1), [x2, y2] = p(r0, a1), [x3, y3] = p(r0, a0); d = `M${x0},${y0} A${R},${R} 0 ${big} 1 ${x1},${y1} ${r0 ? `L${x2},${y2} A${r0},${r0} 0 ${big} 0 ${x3},${y3} Z` : `L${c},${c} Z`}`; }
      a0 += frac * Math.PI * 2;
      return `<path d="${d}" fill="${col(i)}" fill-rule="evenodd" stroke="var(--card)" stroke-width="1.5"><title>${esc(r.label)}: ${esc(num(r.value))} (${Math.round(frac * 100)}%)</title></path>`;
    }).join("");
    const mid = r0 ? `<text class="big" x="${c}" y="${c + 2}" text-anchor="middle">${esc(num(total))}</text><text class="ax" x="${c}" y="${c + 16}" text-anchor="middle">${esc(T("total"))}</text>` : "";
    plot.innerHTML = `<div class="pie-wrap"><svg width="${S}" height="${S}" viewBox="0 0 ${S} ${S}" ${aria(r0 ? "Donut chart" : "Pie chart", opts.title || "", rows)}>${slices}${mid}</svg>` +
      `<ul class="legend">${rows.map((r, i) => `<li><span class="sw" style="background:${col(i)}"></span>${esc(r.label)} <b>${esc(num(r.value))}</b> <span class="hint">${Math.round((r.value / total) * 100)}%</span></li>`).join("")}</ul></div>`;
  }

  /* ---------- line (a trend over time) ---------- */
  function line(el, data, opts = {}) {
    const rows = norm(data), plot = frame(el, opts);
    el._draw = () => line(el, data, opts);
    dataTable(el, rows, [opts.xName || "When", opts.yName || "Count"]);
    if (rows.length < 2 || rows.every((r) => !r.value)) return empty(plot);
    const W = Math.max(240, Math.round(el.clientWidth) || 480), H = 220, pl = 40, pr = 12, pt = 14, pb = 38, pw = W - pl - pr, ph = H - pt - pb;
    const max = niceMax(Math.max(...rows.map((r) => r.value)));
    const X = (i) => pl + (i / (rows.length - 1)) * pw, Y = (v) => pt + ph * (1 - v / max);
    const pts = rows.map((r, i) => `${X(i)},${Y(r.value)}`).join(" "), every = Math.ceil(rows.length / Math.max(2, Math.floor(pw / 62)));
    const grid = [0, 0.5, 1].map((f) => `<line class="gr" x1="${pl}" x2="${W - pr}" y1="${pt + ph * (1 - f)}" y2="${pt + ph * (1 - f)}"/><text class="ax" x="${pl - 6}" y="${pt + ph * (1 - f) + 4}" text-anchor="end">${esc(num(max * f))}</text>`).join("");
    plot.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" ${aria("Line chart", opts.title || "", rows)}>${grid}` +
      `<polygon points="${pl},${pt + ph} ${pts} ${X(rows.length - 1)},${pt + ph}" fill="var(--c1)" opacity=".12"/><polyline points="${pts}" fill="none" stroke="var(--c1)" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>` +
      rows.map((r, i) => `<g><title>${esc(r.label)}: ${esc(num(r.value))}</title><circle cx="${X(i)}" cy="${Y(r.value)}" r="${rows.length > 40 ? 0 : 3.5}" fill="var(--card)" stroke="var(--c1)" stroke-width="2"/>${i % every === 0 ? `<text class="ax" x="${X(i)}" y="${pt + ph + 16}" text-anchor="middle">${esc(shorten(r.label, 8))}</text>` : ""}</g>`).join("") + "</svg>";
  }

  /* ---------- histogram (how values are spread: touching bars, equal-width buckets) ---------- */
  function hist(el, data, opts = {}) {
    const rows = norm(data), plot = frame(el, opts);
    el._draw = () => hist(el, data, opts);
    dataTable(el, rows, [opts.xName || "Range", opts.yName || "Count"]);
    if (!rows.length || rows.every((r) => !r.value)) return empty(plot);
    const W = Math.max(240, Math.round(el.clientWidth) || 480), H = 250, pl = 54, pb = 70, pt = 16, pw = W - pl - 8, ph = H - pb - pt, bw = pw / rows.length;
    const max = niceMax(Math.max(...rows.map((r) => r.value))), every = Math.ceil(rows.length / Math.max(2, Math.floor(pw / 64)));
    const grid = [0, 0.5, 1].map((f) => `<line class="gr" x1="${pl}" x2="${W - 8}" y1="${pt + ph * (1 - f)}" y2="${pt + ph * (1 - f)}"/><text class="ax" x="${pl - 6}" y="${pt + ph * (1 - f) + 4}" text-anchor="end">${esc(num(max * f))}</text>`).join("");
    plot.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" ${aria("Histogram", opts.title || "", rows)}>${grid}` + rows.map((r, i) => {
      const h = (r.value / max) * ph, x = pl + i * bw;
      return `<g><title>${esc(r.label)}: ${esc(num(r.value))}</title><rect x="${x + 0.5}" y="${pt + ph - h}" width="${Math.max(bw - 1, 1)}" height="${h}" fill="var(--c2)" stroke="var(--card)" stroke-width="1"/>${i % every === 0 ? `<text class="ax" transform="translate(${x + bw / 2},${pt + ph + 12}) rotate(-35)" text-anchor="end">${esc(r.label)}</text>` : ""}</g>`;
    }).join("") + `<text class="ax" x="${pl + pw / 2}" y="${H - 2}" text-anchor="middle">${esc(opts.xName || "")}</text></svg>`;
  }

  window.hbChart = { bar, pie, line, hist, count: (rows, key) => rows.reduce((o, r) => { const k = typeof key === "function" ? key(r) : r[key]; o[k] = (o[k] || 0) + 1; return o; }, {}) };
})();
