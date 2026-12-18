"use strict";
// Theme: auto (follows the device) -> light -> dark. Remembered per browser; works without storage.
(function () {
  const root = document.documentElement;
  const get = () => { try { return localStorage.getItem("hb_theme") || "auto"; } catch (e) { return "auto"; } };
  const set = (v) => { try { localStorage.setItem("hb_theme", v); } catch (e) {} };
  const apply = (v) => { if (v === "auto") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", v); };
  apply(get());
  const pget = () => { try { return localStorage.getItem("hb_palette") || "clinical"; } catch (e) { return "clinical"; } };
  const papply = (v) => { if (v === "clinical") root.removeAttribute("data-palette"); else root.setAttribute("data-palette", v); };
  papply(pget());
  window.addEventListener("DOMContentLoaded", () => {
    const ps = document.getElementById("palette-select");
    if (ps) { ps.value = pget(); ps.addEventListener("change", () => { try { localStorage.setItem("hb_palette", ps.value); } catch (e) {} papply(ps.value); }); }
    const b = document.getElementById("theme-toggle");
    if (!b) return;
    const label = () => { b.textContent = { auto: "Theme: auto", light: "Theme: light", dark: "Theme: dark" }[get()]; };
    label();
    b.addEventListener("click", () => { const n = { auto: "light", light: "dark", dark: "auto" }[get()]; set(n); apply(n); label(); });
  });
})();
