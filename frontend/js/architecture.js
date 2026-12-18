"use strict";
// 2D architecture map: reads window.ARCH (generated from the real source by tools/build_arch.py). No libraries.
(function () {
  const A = window.ARCH, NS = "http://www.w3.org/2000/svg", $ = (s) => document.querySelector(s);
  const el = (n, a = {}, p) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const W = 1040, colW = W / A.layers.length, NW = 140, NH = 40, GAP = 14, TOP = 40;
  const byLayer = A.layers.map((_, i) => A.nodes.filter((n) => n.layer === i));
  const H = TOP + Math.max(...byLayer.map((l) => l.length)) * (NH + GAP) + 10;
  const svg = $("#svg"); svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("width", W); svg.setAttribute("height", H);
  const pos = {};
  byLayer.forEach((l, i) => { const h = l.length * (NH + GAP) - GAP, y0 = TOP + (H - TOP - 10 - h) / 2; l.forEach((n, j) => { pos[n.id] = { x: i * colW + (colW - NW) / 2, y: y0 + j * (NH + GAP) }; }); });
  A.layers.forEach((t, i) => { const x = el("text", { class: "col-title", x: i * colW + colW / 2, y: 22 }, svg); x.textContent = t; });
  const gE = el("g", {}, svg), gN = el("g", {}, svg), edgeEls = [];
  A.edges.forEach(([a, b]) => {
    const p = pos[a], q = pos[b]; let x1, x2, y1 = p.y + NH / 2, y2 = q.y + NH / 2;
    if (q.x > p.x) { x1 = p.x + NW; x2 = q.x; } else if (q.x < p.x) { x1 = p.x; x2 = q.x + NW; } else { x1 = p.x + NW; x2 = q.x + NW; }
    const dx = x1 === x2 ? 50 : (x2 - x1) / 2;
    const path = el("path", { class: "edge", d: `M${x1},${y1} C${x1 + (x2 >= x1 ? Math.abs(dx) : -Math.abs(dx))},${y1} ${x2 - (x2 >= x1 ? Math.abs(dx) : -Math.abs(dx))},${y2} ${x2},${y2}` }, gE);
    path.dataset.a = a; path.dataset.b = b; edgeEls.push(path);
  });
  const nodeEls = {};
  A.nodes.forEach((n) => {
    const g = el("g", { class: `node l${n.layer}`, tabindex: 0, role: "button", "aria-label": `${n.title}. ${A.layers[n.layer]}. Press Enter for details.`, transform: `translate(${pos[n.id].x},${pos[n.id].y})` }, gN);
    el("rect", { width: NW, height: NH }, g);
    const words = n.title.length > 20 ? [n.title.slice(0, n.title.lastIndexOf(" ", 20)), n.title.slice(n.title.lastIndexOf(" ", 20) + 1)] : [n.title];
    words.forEach((w, i) => { const t = el("text", { x: NW / 2, y: words.length === 1 ? 24 : 17 + i * 13, "text-anchor": "middle" }, g); t.textContent = w; });
    g.addEventListener("click", () => select(n.id)); g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(n.id); } });
    nodeEls[n.id] = g;
  });
  // list version (keyboard, phone, screen reader)
  $("#list").innerHTML = A.nodes.map((n) => `<button type="button" class="ghost l${n.layer}" data-id="${n.id}">${esc(n.title)}</button>`).join("");
  $("#list").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) select(b.dataset.id); });
  // flows
  const fl = $("#flows"); fl.innerHTML = `<button type="button" class="secondary" aria-pressed="true" data-f="">All</button>` + Object.keys(A.flows).map((k) => `<button type="button" class="secondary" aria-pressed="false" data-f="${esc(k)}">${esc(k)}</button>`).join("");
  let flow = "", sel = null;
  fl.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; flow = b.dataset.f; fl.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); paint(); panel(); });
  function paint() {
    svg.querySelectorAll(".badge").forEach((b) => b.remove());
    const steps = flow ? A.flows[flow] : null, on = steps ? new Set(steps.map((s) => s.id)) : null;
    A.nodes.forEach((n) => { nodeEls[n.id].classList.toggle("dim", !!on && !on.has(n.id)); nodeEls[n.id].classList.toggle("sel", n.id === sel); });
    edgeEls.forEach((p) => { let hit = false; if (steps) for (let i = 0; i < steps.length - 1; i++) if ((steps[i].id === p.dataset.a && steps[i + 1].id === p.dataset.b) || (steps[i].id === p.dataset.b && steps[i + 1].id === p.dataset.a)) hit = true; p.classList.toggle("on", hit); p.classList.toggle("dim", !!steps && !hit); });
    if (steps) steps.forEach((s, i) => { const g = el("g", { class: "badge", transform: `translate(${pos[s.id].x + NW - 4},${pos[s.id].y - 2})` }, svg); el("circle", { r: 10 }, g); const t = el("text", { y: 4 }, g); t.textContent = i + 1; });
  }
  function panel() {
    const P = $("#panel");
    if (!sel && !flow) { P.innerHTML = '<h3>Pick a box</h3><p class="hint">Details and code appear here.</p>'; return; }
    let h = "";
    if (flow) h += `<h3>Flow: ${esc(flow)}</h3><ol>` + A.flows[flow].map((s) => `<li><b>${esc(A.nodes.find((n) => n.id === s.id).title)}</b>: ${esc(s.step)}</li>`).join("") + "</ol>";
    if (sel) {
      const n = A.nodes.find((x) => x.id === sel), links = A.edges.filter((e) => e[0] === sel || e[1] === sel).map((e) => A.nodes.find((x) => x.id === (e[0] === sel ? e[1] : e[0])).title);
      h += `<h3>${esc(n.title)}</h3><p>${esc(n.why)}</p><p><span class="chip">${esc(A.layers[n.layer])}</span> <code>${esc(n.file)}:${n.line}</code></p><pre><code>${esc(n.code)}</code></pre>` +
        `<p class="hint">Connected to:</p><p>${links.map((l) => `<span class="chip">${esc(l)}</span>`).join("")}</p>` +
        `<p class="hint">Used in flows:</p><p>${Object.keys(A.flows).filter((k) => A.flows[k].some((s) => s.id === sel)).map((k) => `<span class="chip">${esc(k)}</span>`).join("") || "none"}</p>`;
    }
    P.innerHTML = h;
  }
  function select(id) { sel = id; paint(); panel(); }
  paint();
  window.addEventListener("hashchange", () => { const id = location.hash.slice(1); if (nodeEls[id]) select(id); });
  if (nodeEls[location.hash.slice(1)]) select(location.hash.slice(1));
})();
