"use strict";
// Collapsible horizontal mind map drawn as SVG from window.MINDMAPS. No libraries.
(function () {
  const M = window.MINDMAPS, NS = "http://www.w3.org/2000/svg", $ = (s) => document.querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const svg = $("#mm"), RH = 28, CW = 270;
  let cur = M[0];
  const el = (n, a, p) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); p.appendChild(e); return e; };
  function init(n, d) { n.d = d; n.open = d < 1 || false; n.branch = d === 1 ? n.t : null; n.c.forEach((c) => init(c, d + 1)); }
  function layout(n, d, st) { n.x = d * CW + 10; if (!n.open || !n.c.length) { n.y = st.y; st.y += RH; return; } n.c.forEach((c) => layout(c, d + 1, st)); n.y = (n.c[0].y + n.c[n.c.length - 1].y) / 2; }
  function color(n, b) { return `var(--c${(b % 6) + 1})`; }
  function draw() {
    svg.innerHTML = ""; const st = { y: 20 }; layout(cur.root, 0, st); let maxX = 0;
    const g = el("g", {}, svg), walk = (n, b) => {
      maxX = Math.max(maxX, n.x + CW);
      if (n.open) n.c.forEach((c, i) => { const bi = n.d === 0 ? i : b, x1 = n.x + Math.min(CW - 20, 22 + n.t.length * (n.d === 0 ? 9 : 6.8)), x2 = c.x; el("path", { d: `M${x1},${n.y} C${x1 + 30},${n.y} ${x2 - 30},${c.y} ${x2},${c.y}`, fill: "none", stroke: color(c, bi), "stroke-width": 2, opacity: 0.8 }, g); walk(c, bi); });
    };
    walk(cur.root, 0);
    const paint = (n, b) => {
      const bi = n.d === 1 ? cur.root.c.indexOf(n) : b, ng = el("g", { class: "mm-node", tabindex: 0, role: "treeitem", "aria-expanded": n.c.length ? String(n.open) : null, transform: `translate(${n.x},${n.y})` }, g);
      el("circle", { cx: 0, cy: 0, r: 5, fill: n.c.length ? color(n, bi) : "var(--card)", stroke: color(n, bi), "stroke-width": 2 }, ng);
      const t = el("text", { x: 11, y: 4, class: n.d === 0 ? "mm-root" : "mm-t", fill: "var(--ink)" }, ng); t.textContent = (n.c.length ? (n.open ? "− " : "+ ") : "") + n.t;
      if (n.c.length) { ng.style.cursor = "pointer"; const tog = () => { n.open = !n.open; draw(); const again = [...svg.querySelectorAll(".mm-node")].find((e) => e.textContent.slice(2) === n.t); if (again) again.focus(); }; ng.addEventListener("click", tog); ng.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); tog(); } }); }
      if (n.open) n.c.forEach((c) => paint(c, bi));
    };
    paint(cur.root, 0);
    const W = Math.max(maxX + 40, 600), H = st.y + 10; svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("width", W); svg.setAttribute("height", H);
    const lines = []; const out = (n, d) => { lines.push(`${"&nbsp;&nbsp;&nbsp;&nbsp;".repeat(d)}${d ? "• " : "<b>"}${esc(n.t)}${d ? "" : "</b>"}`); n.c.forEach((c) => out(c, d + 1)); }; out(cur.root, 0);
    $("#outline").innerHTML = `<p class="hint">Text version of the same map (open <code>mindmaps/${esc(cur.file)}</code> for the Markmap file).</p><p>${lines.join("<br>")}</p>`;
  }
  const setAll = (n, open, maxD) => { n.open = n.d < maxD ? open : false; if (open && maxD > 90) n.open = true; n.c.forEach((c) => setAll(c, open, maxD)); };
  M.forEach((m) => init(m.root, 0));
  $("#picker").innerHTML = M.map((m, i) => `<button type="button" class="secondary" aria-pressed="${i === 0}" data-i="${i}">${esc(m.title)}</button>`).join("");
  $("#picker").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; cur = M[+b.dataset.i]; $("#picker").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); draw(); });
  $("#expand").addEventListener("click", () => { setAll(cur.root, true, 99); draw(); });
  $("#collapse").addEventListener("click", () => { setAll(cur.root, true, 1); cur.root.open = true; draw(); });
  M.forEach((m) => { m.root.open = true; });
  draw();
})();
