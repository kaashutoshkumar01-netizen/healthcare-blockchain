// 3D architecture map with three.js (bundled in vendor/, no CDN). Reads window.ARCH. Falls back to the flat map when WebGL is missing.
import * as THREE from "../vendor/three.module.min.js";
const A = window.ARCH, $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const css = (n, f) => { const v = getComputedStyle(document.documentElement).getPropertyValue(n).trim(); return v && v[0] === "#" ? v : f; };
const LC = () => [css("--c1", "#0b6e4f"), css("--c2", "#2563a8"), css("--c3", "#b45309"), css("--c4", "#8e3b8c"), css("--c5", "#5b6b82"), css("--c6", "#b3261e")];
// ----- panel, list, flows (same behaviour as the flat map)
let flow = "", sel = null, onChange = () => {};
$("#list").innerHTML = A.nodes.map((n) => `<button type="button" class="ghost l${n.layer}" data-id="${n.id}">${esc(n.title)}</button>`).join("");
$("#list").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) select(b.dataset.id); });
const fl = $("#flows"); fl.innerHTML = `<button type="button" class="secondary" aria-pressed="true" data-f="">All</button>` + Object.keys(A.flows).map((k) => `<button type="button" class="secondary" aria-pressed="false" data-f="${esc(k)}">${esc(k)}</button>`).join("");
fl.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; flow = b.dataset.f; fl.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); panel(); onChange(); });
function panel() {
  const P = $("#panel"); let h = "";
  if (!sel && !flow) { P.innerHTML = '<h3>Pick a block</h3><p class="hint">Details and code appear here.</p>'; return; }
  if (flow) h += `<h3>Flow: ${esc(flow)}</h3><ol>` + A.flows[flow].map((s) => `<li><b>${esc(A.nodes.find((n) => n.id === s.id).title)}</b>: ${esc(s.step)}</li>`).join("") + "</ol>";
  if (sel) { const n = A.nodes.find((x) => x.id === sel); h += `<h3>${esc(n.title)}</h3><p>${esc(n.why)}</p><p><span class="chip">${esc(A.layers[n.layer])}</span> <code>${esc(n.file)}:${n.line}</code></p><pre><code>${esc(n.code)}</code></pre>`; }
  P.innerHTML = h;
}
function select(id) { sel = id; panel(); onChange(); }
// ----- scene
const host = $("#stage"); let renderer;
try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" }); } catch (e) { host.hidden = true; $("#no3d").hidden = false; }
if (renderer) {
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); host.appendChild(renderer.domElement);
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(45, 1, 0.1, 200), root = new THREE.Group(); scene.add(root);
  scene.add(new THREE.AmbientLight(0xffffff, 0.8)); const dl = new THREE.DirectionalLight(0xffffff, 0.9); dl.position.set(5, 10, 8); scene.add(dl);
  const cols = LC(), meshes = {}, P = {}, GY = 2.6;
  A.layers.forEach((_, li) => {
    const ns = A.nodes.filter((n) => n.layer === li), R = ns.length === 1 ? 0 : 1.2 + ns.length * 0.42, y = (A.layers.length / 2 - li) * GY - GY / 2;
    const ring = new THREE.Mesh(new THREE.RingGeometry(R + 0.9, R + 0.95, 64), new THREE.MeshBasicMaterial({ color: cols[li], side: THREE.DoubleSide, transparent: true, opacity: 0.35 })); ring.rotation.x = -Math.PI / 2; ring.position.y = y - 0.5; root.add(ring);
    ns.forEach((n, j) => {
      const a = (j / ns.length) * Math.PI * 2 + li * 0.5, x = Math.cos(a) * R, z = Math.sin(a) * R; P[n.id] = new THREE.Vector3(x, y, z);
      const m = new THREE.Mesh(new THREE.BoxGeometry(1.5, 0.45, 0.45), new THREE.MeshStandardMaterial({ color: cols[li], roughness: 0.5, metalness: 0.1, emissive: 0x000000 })); m.position.copy(P[n.id]); m.userData.id = n.id; root.add(m); meshes[n.id] = m;
      const c = document.createElement("canvas"); c.width = 512; c.height = 128; const g = c.getContext("2d"); g.font = "bold 46px system-ui,sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round"; g.lineWidth = 12; g.strokeStyle = css("--card", "#ffffff"); g.fillStyle = css("--ink", "#14213d");
      const words = n.title.length > 18 ? [n.title.slice(0, n.title.lastIndexOf(" ", 18)), n.title.slice(n.title.lastIndexOf(" ", 18) + 1)] : [n.title]; words.forEach((w, i) => { const yy = words.length === 1 ? 64 : 40 + i * 50; g.strokeText(w, 256, yy); g.fillText(w, 256, yy); });
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthTest: false })); sp.scale.set(2.8, 0.7, 1); sp.position.copy(P[n.id]).add(new THREE.Vector3(0, 0.75, 0)); sp.renderOrder = 5; sp.userData.follow = n.id; root.add(sp);
    });
  });
  // edges (one line object each, so a flow can recolour them)
  const lines = A.edges.map(([a, b]) => { const g = new THREE.BufferGeometry().setFromPoints([P[a], P[b]]), l = new THREE.Line(g, new THREE.LineBasicMaterial({ color: 0x8899aa, transparent: true, opacity: 0.35 })); l.userData = { a, b }; root.add(l); return l; });
  function paint() {
    const steps = flow ? A.flows[flow] : null, on = steps ? new Set(steps.map((s) => s.id)) : null;
    Object.entries(meshes).forEach(([id, m]) => { const dim = on && !on.has(id); m.material.opacity = dim ? 0.2 : 1; m.material.transparent = !!dim; m.material.emissive.setHex(id === sel ? 0x444444 : on && on.has(id) ? 0x222222 : 0); m.scale.setScalar(id === sel ? 1.2 : 1); });
    lines.forEach((l) => { let hit = false; if (steps) for (let i = 0; i < steps.length - 1; i++) if ((steps[i].id === l.userData.a && steps[i + 1].id === l.userData.b) || (steps[i].id === l.userData.b && steps[i + 1].id === l.userData.a)) hit = true; l.material.color.setHex(hit ? 0xffb020 : 0x8899aa); l.material.opacity = hit ? 1 : steps ? 0.08 : 0.35; });
    root.children.forEach((o) => { if (o.userData.follow) o.material.opacity = on && !on.has(o.userData.follow) ? 0.2 : 1; });
    render();
  }
  onChange = paint;
  // camera: drag to orbit, wheel / pinch to zoom
  let rotY = 0.6, rotX = 0.35, dist = 22, drag = null, moved = 0; const pts = new Map(); let pinch = 0;
  function size() { const w = host.clientWidth, h = host.clientHeight; renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); render(); }
  function render() { root.rotation.y = rotY; root.rotation.x = rotX; cam.position.set(0, 0, dist); cam.lookAt(0, 0, 0); root.children.forEach((o) => { if (o.userData.follow) { o.position.copy(meshes[o.userData.follow].position).add(new THREE.Vector3(0, 0.75, 0)); } }); renderer.render(scene, cam); }
  host.addEventListener("pointerdown", (e) => { host.setPointerCapture(e.pointerId); pts.set(e.pointerId, e); drag = { x: e.clientX, y: e.clientY }; moved = 0; });
  host.addEventListener("pointermove", (e) => {
    if (!pts.has(e.pointerId)) return; pts.set(e.pointerId, e);
    if (pts.size === 2) { const [a, b] = [...pts.values()], d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY); if (pinch) dist = Math.max(7, Math.min(36, dist * (pinch / d))); pinch = d; render(); return; }
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y; moved += Math.abs(dx) + Math.abs(dy); drag = { x: e.clientX, y: e.clientY }; rotY += dx * 0.008; rotX = Math.max(-0.9, Math.min(1.1, rotX + dy * 0.006)); render();
  });
  const up = (e) => { const was = pts.size === 1 && moved < 6; pts.delete(e.pointerId); pinch = 0; if (was) pick(e); };
  host.addEventListener("pointerup", up); host.addEventListener("pointercancel", (e) => { pts.delete(e.pointerId); pinch = 0; });
  host.addEventListener("wheel", (e) => { e.preventDefault(); dist = Math.max(7, Math.min(36, dist + e.deltaY * 0.01)); render(); }, { passive: false });
  host.addEventListener("keydown", (e) => { const k = e.key; if (k === "ArrowLeft") rotY -= 0.1; else if (k === "ArrowRight") rotY += 0.1; else if (k === "ArrowUp") rotX = Math.max(-0.9, rotX - 0.1); else if (k === "ArrowDown") rotX = Math.min(1.1, rotX + 0.1); else if (k === "+" || k === "=") dist = Math.max(7, dist - 1); else if (k === "-") dist = Math.min(36, dist + 1); else return; e.preventDefault(); render(); });
  const ray = new THREE.Raycaster(), tip = document.createElement("div"); tip.className = "tip"; tip.hidden = true; host.appendChild(tip);
  function hit(e) { const r = host.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), cam); const h = ray.intersectObjects(Object.values(meshes), false)[0]; return h ? h.object.userData.id : null; }
  function pick(e) { const id = hit(e); if (id) select(id); }
  host.addEventListener("pointermove", (e) => { if (pts.size) return; const id = hit(e); tip.hidden = !id; if (id) tip.textContent = A.nodes.find((n) => n.id === id).title; });
  new ResizeObserver(size).observe(host); matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => location.reload());
  let t = 0; if (!still) { const spin = () => { if (!pts.size && !sel && !flow && document.visibilityState === "visible") { rotY += 0.002; render(); } t = requestAnimationFrame(spin); }; spin(); }
  size(); paint();
  window.__arch3d = { nodes: Object.keys(meshes).length };   // used by the browser test
}
