"use strict";
/* Glassy one-time-code dialog. No libraries. Usage:
   hbOtp.open({ length: 6, email, verify: async (code) => {throw on failure}, resend: async () => {} }).then((ok) => ...)
   Works with keyboard, paste, phone autofill (autocomplete="one-time-code") and screen readers. */
(function () {
  const T = (s) => (window.hbT ? window.hbT(s) : s);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const COOLDOWN = 30;
  function open(o) {
    o = Object.assign({ length: 6, title: "Verify", accent: "OTP", subtitle: null, email: "" }, o);
    const N = o.length;
    return new Promise((resolve) => {
      const dlg = document.createElement("dialog"); dlg.className = "otp-glass"; dlg.setAttribute("aria-labelledby", "otp-title"); dlg.setAttribute("aria-describedby", "otp-sub");
      const sub = o.subtitle || `Enter the ${N}-digit security code sent to your email`;
      dlg.innerHTML = `<div class="otp-card"><button type="button" class="otp-x" aria-label="${esc(T("Close"))}">&times;</button>
        <div class="otp-key" aria-hidden="true"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="15" r="4"/><path d="M10.8 12.2 20 3M17 6l3 3M14.5 8.5l2 2"/></svg></div>
        <h2 id="otp-title">${esc(T(o.title))} <span>${esc(o.accent)}</span></h2><p id="otp-sub" class="otp-sub">${esc(T(sub))}</p>
        <div class="otp-boxes" role="group" aria-label="${esc(N + "-" + T("digit code"))}">${Array.from({ length: N }, (_, i) => `<input type="text" inputmode="numeric" pattern="[0-9]*" maxlength="1" autocomplete="${i === 0 ? "one-time-code" : "off"}" aria-label="${esc(T("Digit") + " " + (i + 1) + " / " + N)}">`).join("")}</div>
        <p class="otp-status" role="status" aria-live="polite"></p>
        <p class="otp-resend">${esc(T("Didn't receive the code?"))} <button type="button" class="otp-link"></button></p>
        <button type="button" class="otp-go"><span class="otp-go-t">${esc(T("Verify & Proceed"))}</span> <span aria-hidden="true">&rarr;</span></button></div>`;
      document.body.appendChild(dlg);
      const card = dlg.querySelector(".otp-card"), boxes = [...dlg.querySelectorAll(".otp-boxes input")], st = dlg.querySelector(".otp-status"), go = dlg.querySelector(".otp-go"), rs = dlg.querySelector(".otp-link");
      let busy = false, timer = null, left = 0, done = false;
      const code = () => boxes.map((b) => b.value).join("");
      const say = (m, cls) => { st.textContent = m ? T(m) : ""; st.className = "otp-status" + (cls ? " " + cls : ""); };
      const fmt = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
      function tick() { rs.disabled = left > 0; rs.textContent = left > 0 ? `${T("Resend in")} ${fmt(left)}` : T("Resend code"); }
      function startTimer() { clearInterval(timer); left = COOLDOWN; tick(); timer = setInterval(() => { left--; tick(); if (left <= 0) clearInterval(timer); }, 1000); }
      function sync() { boxes.forEach((b) => b.classList.toggle("filled", !!b.value)); }
      function fill(digits, from) { let i = from; for (const d of digits) { if (i >= N) break; boxes[i++].value = d; } sync(); boxes[Math.min(i, N - 1)].focus(); }
      boxes.forEach((b, i) => {
        b.addEventListener("input", () => {
          const d = b.value.replace(/\D/g, ""); b.value = "";
          if (d.length > 1) fill(d, i); else if (d) { b.value = d; sync(); if (i < N - 1) boxes[i + 1].focus(); } else sync();
          say("");
        });
        b.addEventListener("keydown", (e) => {
          if (e.key === "Backspace" && !b.value && i > 0) { boxes[i - 1].value = ""; boxes[i - 1].focus(); sync(); e.preventDefault(); }
          else if (e.key === "ArrowLeft" && i > 0) { boxes[i - 1].focus(); e.preventDefault(); }
          else if (e.key === "ArrowRight" && i < N - 1) { boxes[i + 1].focus(); e.preventDefault(); }
          else if (e.key === "Home") { boxes[0].focus(); e.preventDefault(); } else if (e.key === "End") { boxes[N - 1].focus(); e.preventDefault(); }
          else if (e.key === "Enter") { submit(); e.preventDefault(); }
        });
        b.addEventListener("paste", (e) => { const d = ((e.clipboardData || window.clipboardData).getData("text") || "").replace(/\D/g, ""); if (d) { e.preventDefault(); fill(d, d.length >= N ? 0 : i); } });
        b.addEventListener("focus", () => b.select());
      });
      function finish(ok) { if (done) return; done = true; clearInterval(timer); dlg.close(); dlg.remove(); resolve(ok); }
      async function submit() {
        if (busy) return;
        if (code().length < N) { say(`Enter all ${N} digits`, "err"); card.classList.remove("shake"); void card.offsetWidth; card.classList.add("shake"); boxes[code().length].focus(); return; }
        busy = true; card.classList.remove("shake"); card.classList.add("verifying"); go.disabled = true; boxes.forEach((b) => (b.disabled = true)); say("");
        go.querySelector(".otp-go-t").textContent = T("Verifying Code…"); go.querySelector("[aria-hidden]").outerHTML = '<span class="otp-spin" aria-hidden="true"></span>';
        const t0 = Date.now();
        try {
          await o.verify(code());
          const wait = 900 - (Date.now() - t0); if (wait > 0) await new Promise((r) => setTimeout(r, wait));   // let the floating tiles be seen
          card.classList.remove("verifying"); card.classList.add("success"); say("Verified", "ok"); go.querySelector(".otp-go-t").textContent = T("Verified");
          setTimeout(() => finish(true), 700);
        } catch (err) {
          busy = false; card.classList.remove("verifying"); boxes.forEach((b) => { b.disabled = false; b.value = ""; }); sync(); go.disabled = false;
          go.querySelector(".otp-go-t").textContent = T("Verify & Proceed"); go.querySelector(".otp-spin").outerHTML = '<span aria-hidden="true">&rarr;</span>';
          say(err && err.message ? err.message : "Wrong code. Try again.", "err"); void card.offsetWidth; card.classList.add("shake"); boxes[0].focus();
        }
      }
      go.addEventListener("click", submit);
      rs.addEventListener("click", async () => {
        if (left > 0 || busy) return; rs.disabled = true;
        try { if (o.resend) await o.resend(); boxes.forEach((b) => (b.value = "")); sync(); boxes[0].focus(); say("A new code was sent", "ok"); startTimer(); }
        catch (err) { say(err && err.message ? err.message : "Could not send a new code", "err"); left = 5; startTimer(); }
      });
      dlg.querySelector(".otp-x").addEventListener("click", () => finish(false));
      dlg.addEventListener("cancel", (e) => { if (busy) e.preventDefault(); else { e.preventDefault(); finish(false); } });
      dlg.showModal(); startTimer(); boxes[0].focus();
    });
  }
  window.hbOtp = { open };
})();
