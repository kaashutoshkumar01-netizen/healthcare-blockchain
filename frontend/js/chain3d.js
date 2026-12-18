// 3D hero: a hash-chained ledger drawn with three.js (bundled in vendor/, no CDN). Falls back to a still CSS picture when WebGL is missing.
import * as THREE from "../vendor/three.module.min.js";
const host = document.getElementById("scene3d");
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
function cssColor(name, fallback) { const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim(); return new THREE.Color(v || fallback); }
function start() {
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" }); } catch (e) { host.classList.add("no3d"); return; }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  host.appendChild(renderer.domElement);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
  camera.position.set(0, 1.2, 14.5);
  scene.add(new THREE.AmbientLight(0xffffff, 0.9));
  const key = new THREE.DirectionalLight(0xffffff, 2.2); key.position.set(4, 6, 6); scene.add(key);
  const group = new THREE.Group(); scene.add(group);
  const N = 5, blocks = [], geo = new THREE.BoxGeometry(1.3, 1.3, 1.3), edge = new THREE.EdgesGeometry(geo);
  const lineMat = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.9 });
  const linkMat = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.55 });
  for (let i = 0; i < N; i++) {
    const m = new THREE.MeshStandardMaterial({ roughness: 0.35, metalness: 0.2, transparent: true, opacity: 0.95 });
    const b = new THREE.Mesh(geo, m); b.add(new THREE.LineSegments(edge, lineMat));
    b.position.set((i - (N - 1) / 2) * 2.2, Math.sin(i * 1.3) * 0.5, -Math.abs(i - 2) * 0.4);
    b.userData = { i, base: b.position.clone() }; group.add(b); blocks.push(b);
    if (i) { const p = new THREE.BufferGeometry().setFromPoints([blocks[i - 1].position, b.position]); group.add(new THREE.Line(p, linkMat)); }
  }
  // "events" travelling along the chain: small bright spheres
  const dots = [], dotGeo = new THREE.SphereGeometry(0.12, 16, 16), dotMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  for (let i = 0; i < 4; i++) { const d = new THREE.Mesh(dotGeo, dotMat); d.userData.t = i / 4; group.add(d); dots.push(d); }
  function recolor() {
    const a = cssColor("--accent", "#0b6e4f"), b = cssColor("--hero-b", "#0b6e4f"), c = cssColor("--hero-a", "#0d2b45");
    const white = new THREE.Color(1, 1, 1);
    blocks.forEach((m, i) => { m.material.color.copy(c).lerp(b, i / (N - 1)).lerp(a, 0.35).lerp(white, 0.3); m.material.emissive.copy(a).lerp(white, 0.2).multiplyScalar(0.45); });
  }
  recolor(); new MutationObserver(recolor).observe(document.documentElement, { attributes: true, attributeFilter: ["data-palette", "data-theme"] });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", recolor);
  function size() { const w = host.clientWidth, h = host.clientHeight; renderer.setSize(w, h, false); camera.aspect = w / h; camera.fov = w < 520 ? 62 : 42; camera.updateProjectionMatrix(); }
  new ResizeObserver(size).observe(host); size();
  let mx = 0, my = 0, scroll = 0, visible = true, t0 = performance.now();
  host.addEventListener("pointermove", (e) => { const r = host.getBoundingClientRect(); mx = ((e.clientX - r.left) / r.width - 0.5) * 2; my = ((e.clientY - r.top) / r.height - 0.5) * 2; });
  addEventListener("scroll", () => { scroll = Math.min(1, scrollY / 600); }, { passive: true });
  new IntersectionObserver((e) => { visible = e[0].isIntersecting; if (visible) loop(); }).observe(host);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && visible) loop(); });
  function frame(now) {
    const t = (now - t0) / 1000;
    group.rotation.y += ((still ? 0.35 : Math.sin(t * 0.3) * 0.5 + mx * 0.5) - group.rotation.y) * 0.05;
    group.rotation.x += ((still ? 0 : my * 0.2) - group.rotation.x) * 0.05;
    blocks.forEach((b) => { const k = b.userData; b.rotation.y = still ? 0.3 : t * 0.4 + k.i * 0.5; b.rotation.x = still ? 0.2 : Math.sin(t * 0.6 + k.i) * 0.25; b.position.y = k.base.y + (still ? 0 : Math.sin(t * 0.9 + k.i) * 0.18); });
    dots.forEach((d) => { if (!still) d.userData.t = (d.userData.t + 0.0018) % 1; const x = d.userData.t * (N - 1), i = Math.min(N - 2, Math.floor(x)); d.position.lerpVectors(blocks[i].position, blocks[i + 1].position, x - i); });
    camera.position.z = 14.5 + scroll * 4; camera.position.y = 1.2 + scroll * 1.5; camera.lookAt(0, 0, 0);
    renderer.render(scene, camera);
  }
  let running = false;
  function loop() { if (running) return; running = true; const step = (now) => { if (!visible || document.hidden || still) { running = false; return; } frame(now); requestAnimationFrame(step); }; requestAnimationFrame(step); }
  frame(performance.now()); host.dataset.ready = "1"; if (!still) loop();
}
if (host) start();
