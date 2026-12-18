"use strict";
// Contact form with inline error states and a thank-you screen.
(function () {
  const f = document.getElementById("contact-form"); if (!f) return;
  const base = (window.API_BASE || "");
  const info = document.getElementById("contact-info");
  if (info && (window.CONTACT_EMAIL || window.CONTACT_ADDRESS)) { info.hidden = false; if (window.CONTACT_EMAIL) { const a = info.querySelector("a"); a.href = "mailto:" + window.CONTACT_EMAIL; a.textContent = window.CONTACT_EMAIL; } else info.querySelector(".mail").hidden = true; info.querySelector(".addr").textContent = window.CONTACT_ADDRESS || ""; }
  const err = (el, msg) => { const s = el.parentElement.querySelector(".field-error"); s.textContent = msg || ""; el.setAttribute("aria-invalid", msg ? "true" : "false"); };
  f.addEventListener("submit", async (e) => {
    e.preventDefault(); let ok = true;
    for (const el of f.querySelectorAll("input:not([name=website]),textarea")) {
      let m = ""; if (!el.value.trim()) m = "This field is required"; else if (el.validity.tooShort) m = "Please write a little more"; else if (el.type === "email" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(el.value)) m = "That does not look like an email address";
      err(el, m); if (m) ok = false;
    }
    if (!ok) { f.querySelector("[aria-invalid=true]").focus(); return; }
    const b = f.querySelector("button"); b.disabled = true; b.setAttribute("aria-busy", "true");
    try {
      const r = await fetch(base + "/contact", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: f.name.value, email: f.email.value, message: f.message.value, website: f.website.value }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { const m = typeof d.detail === "string" ? d.detail : "Request failed (" + r.status + ")"; err(f.message, m); f.message.focus(); return; }
      f.hidden = true; const t = document.getElementById("thanks"); t.hidden = false; t.querySelector("h3").focus && t.querySelector("h3").setAttribute("tabindex", "-1"); t.querySelector("h3").focus();
    } catch (x) { err(f.message, "Could not reach the server. Please try again."); }
    finally { b.disabled = false; b.removeAttribute("aria-busy"); }
  });
})();
