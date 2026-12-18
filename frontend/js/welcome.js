"use strict";
// Scroll reveal + pointer tilt for the 3D cards. Both switch off for users who prefer reduced motion.
(function () {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const els = document.querySelectorAll(".reveal");
  if (still || !("IntersectionObserver" in window)) els.forEach((e) => e.classList.add("in"));
  else { const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { threshold: 0.15 }); els.forEach((e) => io.observe(e)); }
  if (still) return;
  // parallax: the 3D scene drifts slower than the text when scrolling the hero
  const sc = document.getElementById("scene3d"), cp = document.querySelector(".stage-copy");
  if (sc && cp) { let tk = false; addEventListener("scroll", () => { if (tk) return; tk = true; requestAnimationFrame(() => { const y = Math.min(scrollY, 700); sc.style.transform = `translateY(${y * 0.18}px)`; cp.style.transform = `translateY(${-y * 0.06}px)`; tk = false; }); }, { passive: true }); }
  document.querySelectorAll(".tilt").forEach((c) => {
    c.addEventListener("pointermove", (e) => { if (e.pointerType === "touch") return; const r = c.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5; c.style.transform = `perspective(700px) rotateY(${x * 14}deg) rotateX(${-y * 14}deg) translateZ(6px)`; });
    c.addEventListener("pointerleave", () => { c.style.transform = ""; });
  });
})();
