// HealthChain AI assistant: floating chat with a "+" menu (files, design system, image, video, medical image tools, plugins), voice typing and a language menu. Talks to /assistant/* (the AI provider keys stay on the server).
// Built with textContent only (no innerHTML) so nothing a user or the AI writes can run as script.
(function () {
  "use strict";
  var API = new URLSearchParams(location.search).get("api") || window.API_BASE || "";
  var MAX = 20, history = [], busy = false, mode = "chat", attached = null;
  var SCRIPT = document.currentScript && document.currentScript.src; var BASE = SCRIPT ? new URL("../", SCRIPT).href : "/app/";
  var LANGS = [{ c: "en", n: "English", v: "en-IN" }, { c: "hi", n: "हिन्दी (Hindi)", v: "hi-IN" }, { c: "kn", n: "ಕನ್ನಡ (Kannada)", v: "kn-IN" }, { c: "mr", n: "मराठी (Marathi)", v: "mr-IN" }, { c: "ta", n: "தமிழ் (Tamil)", v: "ta-IN" }, { c: "te", n: "తెలుగు (Telugu)", v: "te-IN" }, { c: "bn", n: "বাংলা (Bengali)", v: "bn-IN" }, { c: "gu", n: "ગુજરાતી (Gujarati)", v: "gu-IN" }];
  var lang = "en"; try { var sl = localStorage.getItem("hc_ai_lang"); if (sl && LANGS.some(function (l) { return l.c === sl; })) lang = sl; } catch (e) {}
  var MODES = { chat: { label: "", place: "Reply..." }, image: { label: "Image generation", place: "Describe the image to generate..." }, video: { label: "Video generation", place: "What should the video explain?" }, classify: { label: "Medical image classification", place: "Optional note, then attach an image with +" }, analyze: { label: "Medical image analysis", place: "Optional question, then attach an image with +" } };
  function uid() { return (window.crypto && crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2)).replace(/-/g, ""); }
  function tok() {
    try { var s = sessionStorage.getItem("hb_token"); if (s) return s; } catch (e) {}
    // The Fabric dashboard keeps its admin token in memory and offers it through this getter.
    try { return typeof window.hcAssistantToken === "function" ? window.hcAssistantToken() : null; } catch (e) { return null; }
  }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  async function call(path, body) {
    var t = tok();
    if (!t) throw new Error("Please sign in first, then ask again.");
    var res;
    try {
      res = await fetch(API + path, { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + t,
        "Idempotency-Key": uid(), "X-Request-Nonce": uid(), "X-Timestamp": String(Math.floor(Date.now() / 1000)) }, body: JSON.stringify(body) });
    } catch (e) { throw new Error("Network problem. Check your connection and try again."); }
    var data = {}; try { data = await res.json(); } catch (e) {}
    if (res.status === 401) throw new Error("Your session ended. Please sign in again.");
    if (res.status === 429) throw new Error("Too many requests. Please wait a minute.");
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
    return data;
  }

  var NS = "http://www.w3.org/2000/svg";
  function icon(paths, cls) { var s = document.createElementNS(NS, "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("width", "20"); s.setAttribute("height", "20"); s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", "2"); s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round"); s.setAttribute("aria-hidden", "true"); if (cls) s.setAttribute("class", cls); paths.forEach(function (d) { var p = document.createElementNS(NS, "path"); p.setAttribute("d", d); s.appendChild(p); }); return s; }
  var I = { plus: ["M12 5v14", "M5 12h14"], mic: ["M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z", "M19 11a7 7 0 0 1-14 0", "M12 18v3"], wave: ["M4 10v4", "M8 7v10", "M12 4v16", "M16 8v8", "M20 11v2"], down: ["M6 9l6 6 6-6"], enter: ["M20 6v5a3 3 0 0 1-3 3H5", "M9 10l-4 4 4 4"] };
  function ibtn(cls, label, path) { var b = el("button", "ai-ico " + cls); b.type = "button"; b.setAttribute("aria-label", label); b.title = label; b.appendChild(icon(path)); return b; }

  var launcher = el("button", "ai-launch", "Ask AI"); launcher.type = "button"; launcher.setAttribute("aria-haspopup", "dialog");
  var panel = el("section", "ai-panel"); panel.hidden = true; panel.setAttribute("role", "dialog"); panel.setAttribute("aria-label", "AI assistant");
  var head = el("div", "ai-head"); head.appendChild(el("strong", null, "HealthChain Assistant"));
  var close = el("button", "ai-x", "×"); close.type = "button"; close.setAttribute("aria-label", "Close assistant"); head.appendChild(close);
  var log = el("div", "ai-log"); log.setAttribute("aria-live", "polite");
  var note = el("div", "ai-note", "Ask about the app, blockchain, or anything else. Do not type names, phone numbers or medical history: the AI cannot see your records and does not need them.");
  var chips = el("div", "ai-chips");
  var box = el("form", "ai-box"); var input = el("textarea"); input.rows = 2; input.maxLength = 4000; input.setAttribute("aria-label", "Your message"); input.placeholder = MODES.chat.place;
  var send = el("button", "ai-send", ""); send.type = "submit"; send.setAttribute("aria-label", "Send"); send.appendChild(icon(I.enter));
  var bar = el("div", "ai-bar");
  var plus = ibtn("ai-plus", "Add files, tools and more", I.plus); plus.setAttribute("aria-haspopup", "menu"); plus.setAttribute("aria-expanded", "false");
  var mic = ibtn("ai-mic", "Voice typing", I.mic); mic.setAttribute("aria-pressed", "false");
  var langBtn = el("button", "ai-ico ai-lang"); langBtn.type = "button"; langBtn.setAttribute("aria-haspopup", "menu"); langBtn.setAttribute("aria-expanded", "false"); langBtn.appendChild(icon(I.wave)); langBtn.appendChild(icon(I.down, "ai-chev"));
  var langTag = el("span", "ai-langtag", ""); 
  bar.appendChild(plus); bar.appendChild(mic); bar.appendChild(langBtn); bar.appendChild(langTag);
  var file = el("input", "ai-file"); file.type = "file"; file.accept = "image/png,image/jpeg"; file.hidden = true; file.setAttribute("aria-hidden", "true"); file.tabIndex = -1;
  var menu = el("div", "ai-menu"); menu.hidden = true; menu.setAttribute("role", "menu");
  var lmenu = el("div", "ai-menu ai-lmenu"); lmenu.hidden = true; lmenu.setAttribute("role", "menu");
  box.appendChild(input); box.appendChild(send); box.appendChild(bar); box.appendChild(file); box.appendChild(menu); box.appendChild(lmenu);
  [head, log, note, chips, box].forEach(function (n) { panel.appendChild(n); });
  document.body.appendChild(launcher); document.body.appendChild(panel);

  function langName() { return LANGS.filter(function (l) { return l.c === lang; })[0]; }
  function refreshLang() { langTag.textContent = lang.toUpperCase(); langBtn.setAttribute("aria-label", "Language: " + langName().n + ". Change language"); langBtn.title = "Language: " + langName().n; }
  function bubble(who, text) { var b = el("div", "ai-msg ai-" + who, text); log.appendChild(b); log.scrollTop = log.scrollHeight; return b; }
  function isMed() { return mode === "classify" || mode === "analyze"; }

  // ---- chips: active tool, attached image, de-identification confirmation
  var sure = el("input"); sure.type = "checkbox"; sure.id = "ai-sure";
  function refreshChips() {
    chips.replaceChildren();
    if (mode !== "chat") { var c = el("span", "ai-chip"); c.appendChild(el("span", null, MODES[mode].label)); var x = el("button", "ai-chipx", "×"); x.type = "button"; x.setAttribute("aria-label", "Remove " + MODES[mode].label); x.addEventListener("click", function () { setMode("chat"); }); c.appendChild(x); chips.appendChild(c); }
    if (attached) { var a = el("span", "ai-chip"); var th = el("img", "ai-thumb"); th.alt = ""; th.src = attached.preview; a.appendChild(th); a.appendChild(el("span", null, attached.name)); var ax = el("button", "ai-chipx", "×"); ax.type = "button"; ax.setAttribute("aria-label", "Remove image"); ax.addEventListener("click", function () { attached = null; refreshChips(); }); a.appendChild(ax); chips.appendChild(a); }
    if (isMed()) { var lab = el("label", "ai-sure"); lab.appendChild(sure); lab.appendChild(el("span", null, " This image has no patient name, ID or date on it (educational use, not a diagnosis).")); chips.appendChild(lab); }
    chips.hidden = !chips.children.length;
  }
  function setMode(m) { mode = m; input.placeholder = MODES[m].place; sure.checked = false; refreshChips(); input.focus(); }

  // ---- "+" menu
  function item(label, hint, fn) { var b = el("button", "ai-mi"); b.type = "button"; b.setAttribute("role", "menuitem"); b.appendChild(el("span", "ai-mi-t", label)); if (hint) b.appendChild(el("span", "ai-mi-h", hint)); b.addEventListener("click", function () { closeMenus(); fn(); }); return b; }
  function link(label, hint, page) { var a = el("a", "ai-mi"); a.setAttribute("role", "menuitem"); a.href = BASE + page; a.target = "_blank"; a.rel = "noopener"; a.appendChild(el("span", "ai-mi-t", label)); a.appendChild(el("span", "ai-mi-h", hint)); a.addEventListener("click", closeMenus); return a; }
  function buildMenu() {
    menu.replaceChildren();
    menu.appendChild(item("Add photos or files", "PNG or JPEG image", function () { file.click(); }));
    menu.appendChild(link("Design system", "Colours, type and components", "design-system.html"));
    menu.appendChild(el("div", "ai-sep"));
    menu.appendChild(item("Image generation", "Describe it, get an image", function () { setMode("image"); }));
    menu.appendChild(item("Video generation", "Short explainer video (WebM)", function () { setMode("video"); }));
    menu.appendChild(item("Medical image classification", "Type and body region, educational", function () { setMode("classify"); }));
    menu.appendChild(item("Medical image analysis", "Quality and observations, educational", function () { setMode("analyze"); }));
    menu.appendChild(el("div", "ai-sep"));
    var pl = el("button", "ai-mi"); pl.type = "button"; pl.setAttribute("role", "menuitem"); pl.setAttribute("aria-expanded", "false"); pl.appendChild(el("span", "ai-mi-t", "Plugins")); pl.appendChild(el("span", "ai-mi-h", "Built-in tools of this project"));
    var sub = el("div", "ai-sub"); sub.hidden = true;
    sub.appendChild(link("Verify proof", "Merkle proof in your browser", "merkle.html"));
    sub.appendChild(link("Live ledger", "Blocks as they are written", "ledger-live.html"));
    sub.appendChild(link("Blockchain demo", "Hash chain you can tamper with", "blockchain-demo.html"));
    sub.appendChild(link("Architecture 3D", "How the parts connect", "architecture3d.html"));
    pl.addEventListener("click", function () { sub.hidden = !sub.hidden; pl.setAttribute("aria-expanded", String(!sub.hidden)); });
    menu.appendChild(pl); menu.appendChild(sub);
  }
  function buildLangMenu() {
    lmenu.replaceChildren(); lmenu.appendChild(el("div", "ai-mh", "Language (replies and voice typing)"));
    LANGS.forEach(function (l) { var b = el("button", "ai-mi"); b.type = "button"; b.setAttribute("role", "menuitemradio"); b.setAttribute("aria-checked", String(l.c === lang)); b.appendChild(el("span", "ai-mi-t", (l.c === lang ? "✓ " : "") + l.n)); b.addEventListener("click", function () { lang = l.c; try { localStorage.setItem("hc_ai_lang", lang); } catch (e) {} if (rec) stopMic(); refreshLang(); closeMenus(); }); lmenu.appendChild(b); });
  }
  function closeMenus() { menu.hidden = true; lmenu.hidden = true; plus.setAttribute("aria-expanded", "false"); langBtn.setAttribute("aria-expanded", "false"); }
  plus.addEventListener("click", function (e) { e.stopPropagation(); var open = menu.hidden; closeMenus(); if (open) { buildMenu(); menu.hidden = false; plus.setAttribute("aria-expanded", "true"); } });
  langBtn.addEventListener("click", function (e) { e.stopPropagation(); var open = lmenu.hidden; closeMenus(); if (open) { buildLangMenu(); lmenu.hidden = false; langBtn.setAttribute("aria-expanded", "true"); } });
  document.addEventListener("click", function (e) { if (!menu.hidden || !lmenu.hidden) { if (!menu.contains(e.target) && !lmenu.contains(e.target)) closeMenus(); } });

  // ---- image attach: shrink to 1280 px JPEG in the browser (this also drops EXIF and other metadata)
  file.addEventListener("change", function () {
    var f = file.files && file.files[0]; file.value = ""; if (!f) return;
    if (!/^image\/(png|jpeg)$/.test(f.type)) { bubble("sys", "Only PNG or JPEG images can be added. Export DICOM as PNG or JPEG without patient details first."); return; }
    if (f.size > 12e6) { bubble("sys", "That image is larger than 12 MB."); return; }
    var url = URL.createObjectURL(f), im = new Image();
    im.onload = function () {
      var k = Math.min(1, 1280 / Math.max(im.width, im.height)), c = document.createElement("canvas"); c.width = Math.round(im.width * k); c.height = Math.round(im.height * k);
      c.getContext("2d").drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
      var d = c.toDataURL("image/jpeg", 0.82); attached = { name: f.name.slice(0, 40), b64: d.split(",")[1], preview: d };
      if (!isMed()) setMode("analyze"); else refreshChips();
    };
    im.onerror = function () { URL.revokeObjectURL(url); bubble("sys", "That file could not be read as an image."); };
    im.src = url;
  });

  // ---- voice typing in the chosen language
  var rec = null, SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  function stopMic() { try { rec && rec.stop(); } catch (e) {} rec = null; mic.setAttribute("aria-pressed", "false"); mic.classList.remove("on"); }
  mic.addEventListener("click", function () {
    if (rec) { stopMic(); return; }
    if (!SR) { bubble("sys", "Voice typing needs Chrome, Edge or Safari. You can still type your question."); return; }
    var base = input.value ? input.value.replace(/\s*$/, " ") : "";
    rec = new SR(); rec.lang = langName().v; rec.interimResults = true; rec.continuous = false;
    rec.onresult = function (ev) { var t = ""; for (var i = 0; i < ev.results.length; i++) t += ev.results[i][0].transcript; input.value = (base + t).slice(0, 4000); };
    rec.onerror = function (ev) { bubble("sys", ev.error === "not-allowed" ? "Microphone permission was denied." : ev.error === "no-speech" ? "I did not hear anything. Try again." : "Voice typing stopped (" + ev.error + ")."); stopMic(); };
    rec.onend = function () { stopMic(); input.focus(); };
    try { rec.start(); mic.setAttribute("aria-pressed", "true"); mic.classList.add("on"); } catch (e) { stopMic(); }
  });

  function toggle(open) { panel.hidden = !open; launcher.setAttribute("aria-expanded", String(open)); if (!open) { closeMenus(); stopMic(); } if (open) { input.focus(); if (log.dataset.signin && tok()) { log.textContent = ""; delete log.dataset.signin; } if (!log.children.length) { if (!tok()) log.dataset.signin = "1"; } if (!log.children.length) bubble("bot", tok() ? "Namaste! Ask me anything: how consent works, what a Merkle proof is, or any other question. Use + for image or video generation and the medical image tools, and the wave button to change language." : "Please sign in to use the assistant."); } }
  launcher.addEventListener("click", function () { toggle(panel.hidden); });
  close.addEventListener("click", function () { toggle(false); launcher.focus(); });
  panel.addEventListener("keydown", function (e) { if (e.key === "Escape") { if (!menu.hidden || !lmenu.hidden) { closeMenus(); return; } toggle(false); launcher.focus(); } });
  input.addEventListener("keydown", function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); box.requestSubmit(); } });
  refreshLang(); refreshChips();

  // ---- video: the server writes the scenes, this browser draws and records them
  function wrap(ctx, text, maxW) { var words = String(text).split(/\s+/), lines = [], cur = ""; words.forEach(function (w) { var t = cur ? cur + " " + w : w; if (ctx.measureText(t).width > maxW && cur) { lines.push(cur); cur = w; } else cur = t; }); if (cur) lines.push(cur); return lines; }
  function makeVideo(scenes, onProgress) {
    return new Promise(function (resolve, reject) {
      if (!window.MediaRecorder || !HTMLCanvasElement.prototype.captureStream) { reject(new Error("This browser cannot record video. Use Chrome, Edge or Firefox.")); return; }
      var types = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"], mt = types.filter(function (t) { return MediaRecorder.isTypeSupported(t); })[0];
      if (!mt) { reject(new Error("This browser cannot record WebM video. Use Chrome, Edge or Firefox.")); return; }
      var W = 1280, H = 720, SEC = 3.2, total = scenes.length * SEC, cv = document.createElement("canvas"); cv.width = W; cv.height = H; var ctx = cv.getContext("2d");
      var accent = (getComputedStyle(panel).getPropertyValue("--accent") || "").trim() || "#0f766e";
      var stream = cv.captureStream(30), chunks = [], mr = new MediaRecorder(stream, { mimeType: mt, videoBitsPerSecond: 2500000 });
      mr.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
      mr.onstop = function () { resolve(new Blob(chunks, { type: "video/webm" })); };
      mr.onerror = function () { reject(new Error("Recording failed.")); };
      var t0 = null;
      function frame(now) {
        if (t0 === null) t0 = now; var t = (now - t0) / 1000;
        var i = Math.min(scenes.length - 1, Math.floor(t / SEC)), lt = t - i * SEC, a = Math.min(1, lt / 0.5, (SEC - lt) / 0.5 + 0.0001); a = Math.max(0, Math.min(1, a));
        var g = ctx.createLinearGradient(0, 0, W, H); g.addColorStop(0, "#0b1f2a"); g.addColorStop(1, accent); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
        ctx.globalAlpha = 0.12; ctx.fillStyle = "#fff"; for (var k = 0; k < 6; k++) { ctx.beginPath(); ctx.arc((k * 260 + t * 40) % (W + 200) - 100, 120 + k * 90, 40 + k * 14, 0, 6.283); ctx.fill(); } ctx.globalAlpha = 1;
        ctx.save(); ctx.globalAlpha = a; ctx.translate(0, (1 - a) * 24); ctx.fillStyle = "#fff"; ctx.textBaseline = "alphabetic";
        ctx.font = "600 28px system-ui, sans-serif"; ctx.globalAlpha = a * 0.75; ctx.fillText((i + 1) + " / " + scenes.length, 90, 110); ctx.globalAlpha = a;
        ctx.font = "700 76px system-ui, sans-serif"; var ty = 270; wrap(ctx, scenes[i].title, W - 180).forEach(function (l) { ctx.fillText(l, 90, ty); ty += 88; });
        ctx.font = "400 42px system-ui, sans-serif"; ty += 24; wrap(ctx, scenes[i].text, W - 180).forEach(function (l) { ctx.fillText(l, 90, ty); ty += 58; });
        ctx.restore();
        ctx.fillStyle = "rgba(255,255,255,.25)"; ctx.fillRect(0, H - 10, W, 10); ctx.fillStyle = "#fff"; ctx.fillRect(0, H - 10, W * Math.min(1, t / total), 10);
        ctx.font = "500 24px system-ui, sans-serif"; ctx.globalAlpha = 0.8; ctx.fillText("HealthChain explainer", 90, H - 40); ctx.globalAlpha = 1;
        onProgress(Math.min(1, t / total));
        if (t < total) requestAnimationFrame(frame); else setTimeout(function () { try { mr.stop(); } catch (e) {} }, 250);
      }
      mr.start(250); requestAnimationFrame(frame);
    });
  }

  function row(parent, k, v) { var r = el("div", "ai-kv"); r.appendChild(el("span", "ai-k", k)); r.appendChild(el("span", "ai-v", v)); parent.appendChild(r); }
  function showMedical(wait, r) {
    wait.textContent = ""; var card = el("div", "ai-card"); wait.appendChild(card);
    if (r.ai && r.ai.modality !== undefined) { card.appendChild(el("strong", null, "Classification (AI vision)")); row(card, "Image type", r.ai.is_medical ? r.ai.modality : "Not a medical image"); row(card, "Body region", r.ai.body_region || "-"); row(card, "Confidence", Math.round(r.ai.confidence * 100) + "%"); row(card, "Why", r.ai.reason || "-"); }
    else if (r.ai && r.ai.text) { card.appendChild(el("strong", null, r.mode === "analysis" ? "Analysis (AI vision)" : "AI reply")); card.appendChild(el("div", "ai-text", r.ai.text)); }
    var L = r.local; card.appendChild(el("strong", "ai-h2", "Local image checks (computed on the server)"));
    row(card, "Type (heuristic)", L.image_type_heuristic); row(card, "Size", L.width + " x " + L.height + " px (" + L.megapixels + " MP), " + L.format);
    row(card, "Brightness / contrast", L.mean_brightness + " / " + L.contrast_std); row(card, "Sharpness", String(L.sharpness));
    row(card, "Quality flags", L.quality_flags.length ? L.quality_flags.join("; ") : "none found"); row(card, "Metadata", L.metadata_removed ? "found and removed before analysis" : "none found");
    if (r.note) card.appendChild(el("div", "ai-cap", r.note));
    card.appendChild(el("div", "ai-cap", r.disclaimer + " The image was not stored."));
  }

  box.addEventListener("submit", async function (e) {
    e.preventDefault();
    var text = input.value.trim(); if (busy) return;
    if (isMed()) { if (!attached) { bubble("sys", "Add an image first: + then Add photos or files."); return; } if (!sure.checked) { bubble("sys", "Please confirm that the image has no patient name, ID or date on it."); return; } }
    else if (!text) return;
    busy = true; send.disabled = true; input.value = ""; stopMic();
    if (isMed()) { var mb = bubble("me", (mode === "classify" ? "Classify: " : "Analyse: ") + attached.name + (text ? " - " + text : "")); }
    else bubble("me", text);
    var wait = bubble("bot", mode === "chat" ? "Thinking..." : mode === "video" ? "Writing the scenes..." : isMed() ? "Checking the image..." : "Creating, this can take up to a minute...");
    try {
      if (mode === "chat") {
        history.push({ role: "user", content: text }); if (history.length > MAX) history = history.slice(-MAX);
        while (history.length && history[0].role !== "user") history.shift();
        var r = await call("/assistant/chat", { messages: history, language: lang });
        history.push({ role: "assistant", content: r.reply }); wait.textContent = r.reply;
        if (r.redacted) bubble("sys", "Personal details were removed from your message before it was sent.");
      } else if (mode === "image") {
        var m = await call("/assistant/image", { prompt: text });
        wait.textContent = ""; var img = el("img", "ai-media"); img.alt = text; img.src = m.data_url; wait.appendChild(img);
        if (m.note) wait.appendChild(el("div", "ai-cap", m.note));
      } else if (mode === "video") {
        var plan = await call("/assistant/video-plan", { prompt: text, language: lang });
        wait.textContent = "Recording the video (" + Math.round(plan.scenes.length * 3.2) + " seconds). Keep this tab open: 0%";
        var blob = await makeVideo(plan.scenes, function (p) { wait.textContent = "Recording the video. Keep this tab open: " + Math.round(p * 100) + "%"; });
        var url = URL.createObjectURL(blob); wait.textContent = "";
        var v = el("video", "ai-media"); v.controls = true; v.src = url; v.setAttribute("playsinline", ""); wait.appendChild(v);
        var dl = el("a", "ai-dl", "Download video (.webm)"); dl.href = url; dl.download = "healthchain-explainer.webm"; wait.appendChild(dl);
        wait.appendChild(el("div", "ai-cap", plan.note));
      } else {
        var med = await call("/assistant/medical-image", { mode: mode === "classify" ? "classification" : "analysis", image_b64: attached.b64, confirm_deidentified: true, language: lang });
        showMedical(wait, med); sure.checked = false;
      }
    } catch (err) { wait.textContent = err.message; wait.classList.add("ai-err"); if (mode === "chat") history.pop(); }
    busy = false; send.disabled = false; log.scrollTop = log.scrollHeight; input.focus();
  });
})();
