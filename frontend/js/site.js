"use strict";
// Shared site features: scroll progress bar, back-to-top, mobile menu, site search, password show/hide, copy buttons,
// accessible confirm dialog (window.hbConfirm). No libraries. Everything respects reduced motion.
(function () {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (s, r = document) => r.querySelector(s);
  // --- smooth page loader: a thin bar that fades out when the page is ready (skipped for reduced motion)
  if (!still && document.readyState !== "complete") { const ld = document.createElement("div"); ld.id = "page-loader"; ld.setAttribute("aria-hidden", "true"); document.body.prepend(ld); addEventListener("load", () => { ld.classList.add("done"); setTimeout(() => ld.remove(), 500); }); setTimeout(() => ld.remove(), 4000); }
  // --- scroll progress + back to top
  const bar = document.createElement("div"); bar.id = "progress"; bar.setAttribute("aria-hidden", "true"); document.body.prepend(bar);
  const top = document.createElement("button"); top.id = "to-top"; top.type = "button"; top.hidden = true; top.setAttribute("aria-label", "Back to top"); top.textContent = "↑"; document.body.appendChild(top);
  function onScroll() { const h = document.documentElement.scrollHeight - innerHeight; bar.style.width = (h > 0 ? (scrollY / h) * 100 : 0) + "%"; top.hidden = scrollY < 400; }
  addEventListener("scroll", onScroll, { passive: true }); onScroll();
  top.addEventListener("click", () => scrollTo({ top: 0, behavior: still ? "auto" : "smooth" }));
  // --- mobile menu
  const mb = $(".menu-btn"), nav = $("#sitenav");
  if (mb && nav) {
    mb.addEventListener("click", () => { const o = nav.classList.toggle("open"); mb.setAttribute("aria-expanded", String(o)); });
    addEventListener("keydown", (e) => { if (e.key === "Escape" && nav.classList.contains("open")) { nav.classList.remove("open"); mb.setAttribute("aria-expanded", "false"); mb.focus(); } });
  }
  // --- table filter: a search box above every table in the app (rows hide as you type; nothing is sent anywhere)
  document.querySelectorAll("#view-patient table, #view-doctor table, #view-admin table, #view-lab table, #view-pharmacy table, #view-insurance table, #view-research table").forEach((t) => {
    const host = t.parentElement && t.parentElement.style.overflowX ? t.parentElement : t; if (!host.parentNode) return;
    const bar = document.createElement("div"); bar.className = "tfilter row";
    const inp = document.createElement("input"); inp.type = "search"; inp.placeholder = "Filter this table"; inp.setAttribute("aria-label", "Filter rows in this table"); bar.appendChild(inp);
    let sel = null;
    if (t.id === "a-users") { sel = document.createElement("select"); sel.setAttribute("aria-label", "Filter by role"); sel.innerHTML = '<option value="">All roles</option>' + ["patient", "doctor", "lab", "pharmacy", "insurance", "admin"].map((r) => `<option>${r}</option>`).join(""); bar.appendChild(sel); }
    host.parentNode.insertBefore(bar, host);
    const apply = () => { const q = inp.value.trim().toLowerCase(), role = sel ? sel.value : "";
      t.querySelectorAll("tbody tr").forEach((tr) => { const txt = tr.innerText.toLowerCase(); const cells = tr.children.length > 2 ? tr.children[2].innerText.trim().toLowerCase() : "";
        tr.hidden = (q && !txt.includes(q)) || (role && cells !== role); }); };
    inp.addEventListener("input", apply); if (sel) sel.addEventListener("change", apply);
    new MutationObserver(apply).observe(t.tBodies[0] || t, { childList: true });
  });

  // --- site search (static index of pages and sections)
  const INDEX = [
    ["Website", "welcome.html", "home 3D chain consent verifiable"], ["How it works", "welcome.html#how", "steps patient grants access ledger verify"],
    ["Six roles, one rule", "welcome.html#roles", "patient doctor lab pharmacy insurance admin"], ["Questions and answers", "welcome.html#faq", "faq help questions"],
    ["Architecture map", "architecture.html", "architecture diagram code flow click boxes lines"], ["3D architecture map", "architecture3d.html", "3d three layers rotate"], ["Mind maps", "mindmaps.html", "mind map overview blockchain concepts"], ["Open the app", "index.html", "login sign in register patient"], ["Appointments", "index.html", "book appointment doctor slot schedule visit"], ["Charts", "index.html", "chart graph bar pie line histogram research admin"], ["Privacy policy", "privacy.html", "data cookies children rights deletion ledger store"],
    ["Terms of service", "terms.html", "rules account payments refunds"], ["Contact the project team", "contact.html", "message email form help team"],
    ["Licences and third-party code", "licenses.html", "three.js mit fonts open source"], ["Design system", "design-system.html", "colours palettes components contrast"],
  ];
  const dlg = document.createElement("dialog"); dlg.id = "search-dialog"; dlg.setAttribute("aria-label", "Search the site");
  dlg.innerHTML = '<form method="dialog" class="sd"><input id="search-input" type="search" aria-label="Search" placeholder="Search the site" autocomplete="off"><ul id="search-results"></ul><button class="ghost" value="close">Close</button></form>';
  document.body.appendChild(dlg);
  const inp = dlg.querySelector("#search-input"), list = dlg.querySelector("#search-results");
  function render() {
    const q = inp.value.trim().toLowerCase(); const hits = INDEX.filter((r) => !q || (r[0] + " " + r[2]).toLowerCase().includes(q));
    list.innerHTML = hits.length ? hits.map((r) => `<li><a href="${r[1]}">${r[0]}</a></li>`).join("") : '<li class="hint">Nothing found</li>';
  }
  inp.addEventListener("input", render); inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { const a = list.querySelector("a"); if (a) { e.preventDefault(); location.href = a.href; } } });
  const sb = $("#search-btn"); if (sb) sb.addEventListener("click", () => { inp.value = ""; render(); dlg.showModal(); inp.focus(); });
  addEventListener("keydown", (e) => { if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName) && sb) { e.preventDefault(); sb.click(); } });
  // --- password show/hide
  document.querySelectorAll("input[type=password]").forEach((i) => {
    const w = document.createElement("span"); w.className = "pw"; i.parentNode.insertBefore(w, i); w.appendChild(i);
    const b = document.createElement("button"); b.type = "button"; b.className = "pw-toggle ghost"; b.setAttribute("aria-label", "Show or hide password"); b.setAttribute("aria-pressed", "false"); b.textContent = "Show"; w.appendChild(b);
    b.addEventListener("click", () => { const show = i.type === "password"; i.type = show ? "text" : "password"; b.textContent = show ? "Hide" : "Show"; b.setAttribute("aria-pressed", String(show)); });
  });
  // --- copy buttons: <button data-copy="text"> or data-copy-from="#selector"
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-copy],[data-copy-from]"); if (!b) return;
    const text = b.dataset.copy || ($(b.dataset.copyFrom) || {}).textContent || "";
    try { await navigator.clipboard.writeText(text.trim()); } catch (x) { const t = document.createElement("textarea"); t.value = text.trim(); document.body.appendChild(t); t.select(); try { document.execCommand("copy"); } catch (y) {} t.remove(); }
    const old = b.textContent; b.textContent = "Copied"; setTimeout(() => { b.textContent = old; }, 1500);
  });
  // --- confirm dialog (replaces the browser's confirm())
  const cd = document.createElement("dialog"); cd.id = "confirm-dialog"; cd.setAttribute("aria-labelledby", "confirm-text");
  cd.innerHTML = '<form method="dialog" class="sd"><p id="confirm-text"></p><div class="row"><button id="confirm-cancel" class="ghost" value="no">Cancel</button><button id="confirm-ok" value="yes">Confirm</button></div></form>';
  document.body.appendChild(cd);
  window.hbConfirm = (text) => new Promise((res) => {
    cd.querySelector("#confirm-text").textContent = (window.hbT ? window.hbT(text) : text);
    cd.returnValue = ""; cd.addEventListener("close", () => res(cd.returnValue === "yes"), { once: true }); cd.showModal(); cd.querySelector("#confirm-cancel").focus();
  });
})();
