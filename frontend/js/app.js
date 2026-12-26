"use strict";
// Same-origin API (served by FastAPI at /app). Override with ?api=http://host:port or js/config.js.
const API = new URLSearchParams(location.search).get("api") || (window.API_BASE || "");
const $ = (s) => document.querySelector(s);
const ROLES = ["patient", "doctor", "lab", "pharmacy", "insurance", "admin"];
let token = null, me = null;
let refreshTok = null, refreshExp = 0;
try { token = sessionStorage.getItem("hb_token"); refreshTok = sessionStorage.getItem("hb_refresh"); refreshExp = +(sessionStorage.getItem("hb_rexp") || 0); } catch (e) {}
function saveTokens(r) {
  token = r.access_token; refreshTok = r.refresh_token; refreshExp = Date.now() + r.refresh_expires_in * 1000;
  try { sessionStorage.setItem("hb_token", token); sessionStorage.setItem("hb_refresh", refreshTok); sessionStorage.setItem("hb_rexp", String(refreshExp)); } catch (e) {}
  me = parseJwt(token);
}
// One refresh at a time: refresh tokens work once, so two parallel refreshes would look like theft.
let refreshing = null;
function doRefresh() {
  if (!refreshTok) return Promise.reject(new Error("no refresh token"));
  if (!refreshing) {
    refreshing = fetch(API + "/auth/refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: refreshTok }) })
      .then(async (res) => { if (!res.ok) throw new Error("refresh failed"); saveTokens(await res.json()); })
      .finally(() => { refreshing = null; });
  }
  return refreshing;
}

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const day = (iso) => (iso ? esc(iso.replace("T", " ").slice(0, 16)) : "");
const badge = (t, cls) => `<span class="badge ${esc(cls || t)}">${esc(t)}</span>`;
const rows = (arr, fn, cols, empty) => arr.length ? arr.map(fn).join("") : `<tr><td colspan="${cols}" class="hint">${esc(empty || "Nothing yet.")}</td></tr>`;

function toast(msg, good) {
  const t = $("#toast");
  t.textContent = msg; t.className = "show " + (good ? "good" : "err");
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.className = ""), 5000);
}
function parseJwt(t) {
  try { return JSON.parse(atob(t.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))); } catch (e) { return null; }
}

function uid() { return (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2)).replace(/-/g, ""); }

async function api(path, opts = {}, retried = false) {
  const headers = Object.assign({}, opts.headers || {});
  if (token) headers.Authorization = "Bearer " + token;
  if (opts.json) { headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(opts.json); }
  const method = (opts.method || "GET").toUpperCase();
  if (method !== "GET" && !path.startsWith("/auth/")) {
    // Safe retries and replay protection (see backend/guards.py): one key per user action, a fresh nonce per attempt.
    opts._idem = opts._idem || uid();
    headers["Idempotency-Key"] = opts._idem;
    headers["X-Request-Nonce"] = uid();
    headers["X-Timestamp"] = String(Math.floor(Date.now() / 1000));
  }
  let res;
  try { res = await fetch(API + path, Object.assign({}, opts, { headers })); }
  catch (netErr) {
    if (method !== "GET" && !retried) return api(path, opts, true);     // network drop: one automatic retry, same Idempotency-Key
    const e = new Error("Network problem. Check your connection and try again."); e.status = 0; throw e;
  }
  if (res.status === 429) toast("Too many requests. Please wait a moment.", false);
  if (res.status === 401 && token && refreshTok && !retried && !path.startsWith("/auth/")) {
    try { await doRefresh(); return api(path, opts, true); } catch (e) { /* fall through to logout */ }
  }
  let data = null; try { data = await res.json(); } catch (e) {}
  if (!res.ok) {
    if (res.status === 401 && token && path !== "/auth/login") { clearSession(); show("auth"); }
    let d = data && data.detail;
    if (Array.isArray(d)) d = d.map((x) => x.msg).join("; ");
    if (d && typeof d === "object") d = d.message || JSON.stringify(d);
    const err = new Error(d || "Request failed (" + res.status + ")");
    err.status = res.status; err.data = data; throw err;
  }
  return data;
}
// run fn on submit/click with the button disabled; show errors as a toast
async function fetchFile(path, name) {
  let res = await fetch(API + path, { headers: { Authorization: "Bearer " + token } });
  if (res.status === 401 && refreshTok) { await doRefresh(); res = await fetch(API + path, { headers: { Authorization: "Bearer " + token } }); }
  if (!res.ok) { let d = null; try { d = (await res.json()).detail; } catch (e) {} throw new Error(d || "Download failed (" + res.status + ")"); }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a"); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const bytes = (n) => (n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB");
const docRows = (list, who) => rows(list, (d) => `<tr><td>${esc(d.filename)}</td><td>${bytes(d.size)}</td><td>${day(d.at)}</td>${who === "p" ? `<td><code title="SHA-256 of the original file">${esc(d.sha256.slice(0, 12))}</code></td>` : ""}<td><button class="ghost" data-doc="${esc(d.id)}" data-name="${esc(d.filename)}">Download</button></td></tr>`, who === "p" ? 5 : 4, "No documents.");
function busy(btn, fn) {
  return async (e) => {
    if (e && e.preventDefault) e.preventDefault();
    if (btn) btn.disabled = true;
    try { await fn(); } catch (err) { toast(err.message); } finally { if (btn) btn.disabled = false; }
  };
}
const onSubmit = (sel, fn) => $(sel).addEventListener("submit", (e) => busy(e.target.querySelector("button:not(.pw-toggle)"), () => fn(e.target))(e));
const onClick = (sel, fn) => $(sel).addEventListener("click", (e) => busy(e.currentTarget, () => fn(e))(e));

function show(role) {
  for (const r of ["auth", ...ROLES]) $("#view-" + r).hidden = r !== role;
  $(".hero").hidden = role !== "auth";   // the sign-in hero belongs to the sign-in screen only
  $(".auth-wrap").style.display = role === "auth" ? "" : "none";
  $("#view-ledger").hidden = role === "auth";
  $("#view-research").hidden = role !== "doctor";
  $("#logout").hidden = role === "auth";
  $("#view-account").hidden = role === "auth";
  startTimer(role !== "auth");
  $("#who").textContent = me && role !== "auth" ? `${me.role} · user id ${me.sub}` : "";
}
// The access token lasts 15 minutes and is renewed in the background; the session ends when the refresh token does.
let timerId = null;
function startTimer(on) {
  clearInterval(timerId); $("#timer").textContent = "";
  if (!on || !me || !me.exp) return;
  const end = () => { clearInterval(timerId); clearSession(); show("auth"); toast("Your session ended. Please log in again."); };
  const tick = async () => {
    const accessLeft = me.exp - Math.floor(Date.now() / 1000);
    const sessionLeft = Math.floor((refreshExp - Date.now()) / 1000);
    if (sessionLeft <= 0) return end();
    if (accessLeft <= 60 && refreshTok && !refreshing) { try { await doRefresh(); } catch (e) { return end(); } }
    const m = Math.ceil(sessionLeft / 60);
    $("#timer").textContent = m > 90 ? `session ${Math.round(m / 60)} h left` : `session ${m} min left`;
  };
  tick(); timerId = setInterval(tick, 5000);
}
function clearSession() {
  token = null; me = null; refreshTok = null; refreshExp = 0;
  try { sessionStorage.removeItem("hb_token"); sessionStorage.removeItem("hb_refresh"); sessionStorage.removeItem("hb_rexp"); } catch (e) {}
}
async function logout() {
  try { await api("/auth/logout", { method: "POST", json: { refresh_token: refreshTok } }); } catch (e) {}   // revokes the token on the server
  clearSession(); show("auth");
}
async function enter() {
  me = parseJwt(token);
  if ((!me || me.exp * 1000 < Date.now()) && refreshTok) { try { await doRefresh(); } catch (e) {} }   // renew an expired access token
  if (!me || !ROLES.includes(me.role)) { clearSession(); return show("auth"); }
  show(me.role);
  if (me.role === "patient") await loadPatient();
  if (me.role === "doctor") { loadTransfers(); loadClinic(); loadResearch(); loadDoctorAppts(); loadResearchCharts(); }
  if (me.role === "admin") loadAdmin();
  loadLedger();
  api("/auth/email").then((r) => { $("#em-input").value = r.email || ""; }).catch(() => {});
}

/* ---------- auth ---------- */
onSubmit("#login-form", async (f) => {
  const r = await api("/auth/login", { method: "POST", body: new URLSearchParams({ username: f.username.value, password: f.password.value }) });
  saveTokens(r);
  f.reset(); await enter();
});
// inline field errors (shown under the field, announced to screen readers)
function fieldErr(el, msg) { const s = el.closest("label").querySelector(".field-error"); if (s) s.textContent = msg || ""; el.setAttribute("aria-invalid", msg ? "true" : "false"); }
onSubmit("#register-form", async (f) => {
  let bad = null;
  for (const el of f.querySelectorAll("input:not([name=website])")) {
    let m = ""; if (el.validity.valueMissing) m = el.type === "checkbox" ? "Please accept to continue" : "This field is required"; else if (el.validity.tooShort) m = "Too short: " + el.minLength + " characters needed"; else if (el.validity.typeMismatch) m = "That does not look like an email address";
    fieldErr(el, m); if (m && !bad) bad = el;
  }
  if (bad) { bad.focus(); return; }
  try { await api("/auth/register", { method: "POST", json: { username: f.username.value, password: f.password.value, role: "patient", email: f.email.value || null, website: f.website.value } }); }
  catch (err) { const t = /username/i.test(err.message) ? f.username : /email/i.test(err.message) ? f.email : f.password; fieldErr(t, err.message); t.focus(); throw err; }
  toast("Registered. Now log in above.", true); f.reset();
});
$("#logout").addEventListener("click", logout);
$("#show-forgot").addEventListener("click", (e) => { e.preventDefault(); $("#forgot-form").hidden = !$("#forgot-form").hidden; });
onSubmit("#forgot-form", async (f) => {
  const email = f.email.value;
  const r = await api("/auth/forgot-password", { method: "POST", json: { email } }); toast(r.message, true);
  // the same answer is shown whether or not the email exists; the code screen opens either way
  const ok = await hbOtp.open({
    length: 6, email,
    verify: async (code) => { const t = await api("/auth/verify-code", { method: "POST", json: { email, code } }); resetToken = t.reset_token; },
    resend: () => api("/auth/forgot-password", { method: "POST", json: { email } }),
  });
  if (ok) { $("#forgot-form").hidden = true; $("#reset-form").hidden = false; $("#login-form").hidden = true; $("#show-forgot").parentElement.hidden = true; $("#reset-form [name=password]").focus(); }
});
// Link from the email looks like  /app/#reset=TOKEN
let resetToken = (location.hash.match(/^#reset=(.+)$/) || [])[1];
if (resetToken) { $("#reset-form").hidden = false; $("#login-form").hidden = true; $("#show-forgot").parentElement.hidden = true; }
onSubmit("#reset-form", async (f) => {
  const r = await api("/auth/reset-password", { method: "POST", json: { token: resetToken, new_password: f.password.value } });
  history.replaceState(null, "", location.pathname); f.reset();
  $("#reset-form").hidden = true; $("#login-form").hidden = false; $("#show-forgot").parentElement.hidden = false;
  toast(r.message, true);
});
onSubmit("#email-form", async () => {
  const r = await api("/auth/email", { method: "PUT", json: { email: $("#em-input").value } });
  toast("Email saved: " + r.email, true);
});

onSubmit("#pw-form", async (f) => {
  await api("/auth/change-password", { method: "POST", json: { old_password: $("#pw-old").value, new_password: $("#pw-new").value } });
  $("#pw-form").reset(); clearSession(); show("auth"); toast("Password changed. Please log in with the new password.", true);
});

/* ---------- patient ---------- */
async function loadPatient() {
  const rec = $("#p-record"), form = $("#p-create");
  let has = false;
  try {
    const p = await api("/patients");
    has = true; form.hidden = true;
    rec.innerHTML = `<dl><dt>Patient ID</dt><dd><b id="my-pid">${esc(p.patient_id)}</b> <button type="button" class="ghost copy-btn" data-copy-from="#my-pid">Copy</button> <span class="hint">(give this to your doctor)</span></dd>
      <dt>Name</dt><dd>${esc(p.name)}</dd><dt>Age</dt><dd>${esc(p.age)}</dd><dt>Gender</dt><dd>${esc(p.gender)}</dd><dt>Phone</dt><dd>${esc(p.phone)}</dd></dl>`;
  } catch (err) {
    if (err.status === 404) { rec.innerHTML = "<p class='hint'>No record yet. Create it below.</p>"; form.hidden = false; } else toast(err.message);
  }
  try {
    const staff = await api("/staff");
    $("#p-doctor").innerHTML = staff.length
      ? staff.map((d) => `<option value="${esc(d.doctor_id)}">${esc(d.username)} · ${esc(d.role)} (id ${esc(d.doctor_id)})</option>`).join("")
      : "<option value=''>No staff accounts yet</option>";
  } catch (err) { toast(err.message); }
  if (has) await Promise.all([loadConsents(), loadMyLists(), loadAppts(), loadNet(), loadMyDocs(), loadTravel()]);
}
async function loadNet() {
  try {
    $("#p-hosp").value = (await api("/my/hospital")).hospital;
    $("#p-optin").checked = (await api("/research/my-optin", { cache: "no-store" })).allow;
  } catch (err) { toast(err.message); }
}
onSubmit("#p-hospital", async () => { await api("/my/hospital", { method: "PUT", json: { hospital: $("#p-hosp").value } }); toast("Hospital saved", true); });
$("#p-optin").addEventListener("change", async (e) => {
  try { await api("/research/my-optin", { method: "PUT", json: { allow: e.target.checked } }); toast(e.target.checked ? "Research use switched on" : "Research use switched off", true); loadMyLists(); }
  catch (err) { e.target.checked = !e.target.checked; toast(err.message); }
});
onSubmit("#p-create", async (f) => {
  await api("/patients", { method: "POST", json: { name: f.name.value, age: +f.age.value, gender: f.gender.value, phone: f.phone.value } });
  toast("Record created", true); await loadPatient(); loadLedger();
});
const SCOPE_LABEL = { demographics: "Name and contact", labs: "Labs", prescriptions: "Prescriptions", claims: "Claims", documents: "Documents" };
const PURPOSE_LABEL = { treatment: "Treatment", second_opinion: "Second opinion", billing: "Billing", lab_testing: "Lab testing", other: "Other" };
function grantExtras() {
  const picked = [...document.querySelectorAll("#p-scopes input:checked")].map((i) => i.value), out = {};
  if (!picked.length) throw new Error("Choose at least one thing to share");
  if (picked.length < 5) out.scopes = picked;
  if ($("#p-purpose").value) out.purpose = $("#p-purpose").value;
  return out;
}
async function loadConsents() {
  const c = await api("/my-consents");
  const name = {}; [...$("#p-doctor").options].forEach((o) => (name[o.value] = o.text));
  $("#p-consents tbody").innerHTML = rows(c.current, (x) => `<tr><td>${esc(name[x.doctor_id] || "user " + x.doctor_id)}</td><td>${badge(x.status, x.status === "EXPIRED" ? "REVOKED" : x.status)}</td><td>${x.expires_at ? day(x.expires_at) : "-"}</td><td>${x.status !== "GRANTED" ? "-" : x.scopes.length === 5 ? "Everything" : esc(x.scopes.map((k) => SCOPE_LABEL[k]).join(", "))}${x.purpose ? ` <span class="hint">· ${esc(PURPOSE_LABEL[x.purpose] || x.purpose)}</span>` : ""}</td></tr>`, 4, "No consent given yet. Nobody can see your data.");
  $("#p-history tbody").innerHTML = rows(c.history.slice().reverse(), (x) => `<tr><td>${esc(x.id)}</td><td>${esc(x.doctor_id)}</td><td>${badge(x.status)}</td><td>${day(x.at)}</td></tr>`, 4);
}
async function loadMyLists() {
  const [lab, rx, cl, acc] = await Promise.all([api("/my/lab-results"), api("/my/prescriptions"), api("/my/claims"), api("/my/access-history")]);
  const bad = (e) => /DENIED/.test(e) ? "REVOKED" : /REVOKED/.test(e) ? "REVOKED" : "GRANTED";
  $("#p-access tbody").innerHTML = rows(acc, (x) => `<tr><td>${day(x.at)}</td><td>${badge(x.event.replace(/_/g, " "), bad(x.event))}</td>
    <td>${esc(x.username ? x.username + " (" + x.role + ")" : x.user_id ? "user " + x.user_id : "you")}${x.hospital ? ` <span class="hint">· ${esc(x.hospital)}${x.cross_hospital ? " (another hospital)" : ""}</span>` : ""}</td><td>${esc(x.reason || x.action || "")}${x.emergency_expires_at ? ` <span class="hint">(until ${day(x.emergency_expires_at)} UTC)</span>` : ""}</td>
    <td><button class="ghost" data-verify-block="${esc(x.block)}" aria-label="Verify ledger entry in block ${esc(x.block)}">Verify</button></td></tr>`, 5, "No activity yet.");
$("#p-access").addEventListener("click", (e) => {
  const n = e.target.closest("[data-verify-block]")?.dataset.verifyBlock;
  if (n !== undefined) busy(e.target.closest("button"), async () => {
    const p = await api(`/ledger/proof/${encodeURIComponent(n)}`), ok = await checkProofInBrowser(p);
    toast(ok ? `Block ${n} is in the ledger (Merkle proof checked in this browser).` : `Block ${n} did NOT match the ledger.`, ok);
  })(e);
});
  hbChart.bar($("#ch-p-access"), hbChart.count(acc, (x) => x.event.replace(/_/g, " ").toLowerCase()), { title: "Who touched my record, by type", horizontal: true, single: true, yName: "Events" });
  const nums = {}; lab.slice().reverse().forEach((x) => { const m = String(x.result).match(/-?\d+(\.\d+)?/); if (m) (nums[x.test_name] = nums[x.test_name] || []).push({ label: day(x.at).slice(5, 10), value: +m[0] }); });
  const best = Object.entries(nums).sort((a, b) => b[1].length - a[1].length)[0];
  hbChart.line($("#ch-p-lab"), best ? best[1] : [], { title: best ? "My " + best[0] + " over time" : "My lab values over time", yName: "Value" });
  $("#p-lab tbody").innerHTML = rows(lab, (x) => `<tr><td>${esc(x.test_name)}</td><td>${esc(x.result)}</td><td>${day(x.at)}</td></tr>`, 3, "No lab results yet.");
  $("#p-rx tbody").innerHTML = rows(rx, (x) => `<tr><td>${esc(x.medication)}</td><td>${esc(x.dosage)}</td><td>${badge(x.status, x.status === "DISPENSED" ? "GRANTED" : "")}</td></tr>`, 3, "No prescriptions yet.");
  $("#p-claims tbody").innerHTML = rows(cl, (x) => `<tr><td>${esc(x.id)}</td><td>${esc(x.amount)}</td><td>${esc(x.description)}</td><td>${badge(x.status, x.status === "APPROVED" ? "GRANTED" : x.status === "REJECTED" ? "REVOKED" : "")}</td></tr>`, 4, "No claims yet.");
}
const APPT_BAD = { DECLINED: "REVOKED", CANCELLED: "REVOKED", CONFIRMED: "GRANTED", COMPLETED: "GRANTED" };
async function loadSlots() {
  const d = $("#ap-doctor").value, date = $("#ap-date").value, sel = $("#ap-slot");
  if (!d || !date) { sel.innerHTML = "<option value=''>Pick a date first</option>"; return; }
  try {
    const sl = await api(`/appointments/slots?doctor_id=${encodeURIComponent(d)}&date=${encodeURIComponent(date)}`);
    sel.innerHTML = sl.length ? sl.map((x) => `<option value="${esc(x)}">${esc(x.slice(11))}</option>`).join("") : "<option value=''>No free times that day</option>";
  } catch (err) { toast(err.message); }
}
let DOCS = [], myPos = null, sortNear = false;
const km = (a, b) => { const R = 6371, r = (x) => x * Math.PI / 180, dLa = r(b.lat - a.lat), dLo = r(b.lon - a.lon);
  const h = Math.sin(dLa / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(dLo / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(h)); };
function renderDocs() {
  const q = ($("#ap-find").value || "").trim().toLowerCase(), cur = $("#ap-doctor").value;
  let list = DOCS.map((d) => ({ ...d, dist: myPos && d.latitude != null ? km(myPos, { lat: d.latitude, lon: d.longitude }) : null }))
    .filter((d) => !q || `${d.username} ${d.clinic_name} ${d.city}`.toLowerCase().includes(q));
  if (sortNear && myPos) list.sort((a, b) => (a.dist ?? 1e9) - (b.dist ?? 1e9));
  $("#ap-doctor").innerHTML = list.length ? list.map((d) => `<option value="${esc(d.doctor_id)}">${esc(d.username)}${d.clinic_name || d.city ? " · " + esc([d.clinic_name, d.city].filter(Boolean).join(", ")) : ""}${d.dist != null ? " · " + d.dist.toFixed(1) + " km" : ""}</option>`).join("") : `<option value=''>${DOCS.length ? "No doctor matches" : "No doctors yet"}</option>`;
  if (cur && list.some((d) => String(d.doctor_id) === cur)) $("#ap-doctor").value = cur;
}
function whereAmI(ok) {
  const note = $("#ap-loc-note");
  if (!navigator.geolocation) { note.textContent = "This browser cannot share a location."; return; }
  note.textContent = "Asking your browser for your location…";
  navigator.geolocation.getCurrentPosition((p) => { myPos = { lat: p.coords.latitude, lon: p.coords.longitude }; note.textContent = "Location found. It stays in this browser."; ok(); },
    () => { note.textContent = "Location was not shared. You can still search doctors by name or city."; }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 });
}
onClick("#ap-near", () => whereAmI(() => { sortNear = true; renderDocs(); loadSlots(); }));
onClick("#ap-hospital", () => whereAmI(() => window.open(`https://www.google.com/maps/search/hospital/@${myPos.lat.toFixed(4)},${myPos.lon.toFixed(4)},14z`, "_blank", "noopener,noreferrer")));
$("#ap-find").addEventListener("input", () => { renderDocs(); loadSlots(); });
onClick("#dc-here", () => { if (!navigator.geolocation) return toast("This browser cannot share a location."); navigator.geolocation.getCurrentPosition((p) => { $("#dc-lat").value = p.coords.latitude.toFixed(5); $("#dc-lon").value = p.coords.longitude.toFixed(5); }, () => toast("Location was not shared.")); });
async function loadClinic() { try { const c = await api("/my/clinic"); $("#dc-name").value = c.clinic_name; $("#dc-city").value = c.city; $("#dc-lat").value = c.latitude ?? ""; $("#dc-lon").value = c.longitude ?? ""; } catch (err) { toast(err.message); } }
onSubmit("#d-clinic", async () => {
  const lat = $("#dc-lat").value, lon = $("#dc-lon").value;
  await api("/my/clinic", { method: "PUT", json: { clinic_name: $("#dc-name").value, city: $("#dc-city").value, latitude: lat === "" ? null : Number(lat), longitude: lon === "" ? null : Number(lon) } });
  toast("Clinic saved", true);
});
async function loadAppts() {
  try {
    DOCS = await api("/doctors");
    renderDocs();
    if (!$("#ap-date").min) { const t = new Date(Date.now() + 864e5).toISOString().slice(0, 10); $("#ap-date").min = t; }
    await loadSlots();
    const list = await api("/my/appointments");
    $("#p-appts tbody").innerHTML = rows(list, (x) => `<tr><td>${day(x.slot)}</td><td>${esc(x.doctor)}</td><td>${esc(x.reason)}</td><td>${badge(x.status, APPT_BAD[x.status] || "")}</td>
      <td>${x.status === "REQUESTED" || x.status === "CONFIRMED" ? `<button class="ghost" data-move-appt="${esc(x.id)}" data-doc="${esc(x.doctor_id)}">Change time</button> <button class="ghost" data-cancel-appt="${esc(x.id)}">Cancel</button>` : ""}</td></tr>`, 5, "No appointments yet.");
    hbChart.pie($("#ch-p-appt"), hbChart.count(list, "status"), { title: "My appointments by status" });
  } catch (err) { toast(err.message); }
}
$("#ap-doctor").addEventListener("change", loadSlots); $("#ap-date").addEventListener("change", loadSlots);
let moveId = null;
function endMove() { moveId = null; $("#ap-doctor").disabled = false; $("#ap-reason").required = true; $("#p-appt button").textContent = window.hbT ? window.hbT("Book appointment") : "Book appointment"; }
onSubmit("#p-appt", async () => {
  const r = moveId
    ? await api(`/my/appointments/${moveId}/reschedule`, { method: "POST", json: { slot: $("#ap-slot").value } })
    : await api("/appointments", { method: "POST", json: { doctor_id: +$("#ap-doctor").value, slot: $("#ap-slot").value, reason: $("#ap-reason").value } });
  endMove(); toast(r.message, true); $("#ap-reason").value = ""; await loadAppts(); loadLedger(); if (me.role === "patient") loadMyLists();
});
$("#p-appts").addEventListener("click", (e) => {
  const mv = e.target.dataset && e.target.dataset.moveAppt;
  if (mv) { moveId = mv; $("#ap-doctor").value = e.target.dataset.doc; $("#ap-doctor").disabled = true; $("#ap-reason").required = false; $("#p-appt button").textContent = window.hbT ? window.hbT("Move appointment") : "Move appointment"; loadSlots(); $("#ap-date").focus(); toast("Pick a new date and time, then press Move appointment", true); return; }
  const id = e.target.dataset && e.target.dataset.cancelAppt;
  if (id) busy(e.target, async () => { if (!(await hbConfirm("Cancel this appointment?"))) return; const r = await api(`/my/appointments/${id}/cancel`, { method: "POST" }); toast(r.message, true); await loadAppts(); loadLedger(); })(e);
});
async function changeConsent(act) {
  const staff = +$("#p-doctor").value;
  if (!staff) return toast("Choose who to grant or revoke");
  const p = await api("/patients");
  const r = await api(act === "grant" ? "/grant-consent" : "/revoke-consent", { method: "POST", json: { patient_id: p.patient_id, doctor_id: staff, ...(act === "grant" && $("#p-valid").value ? { valid_hours: +$("#p-valid").value } : {}), ...(act === "grant" ? grantExtras() : {}) } });
  toast(`${r.message}. Ledger block ${r.ledger_block || "(queued)"}`, true);
  await Promise.all([loadConsents(), loadMyLists()]); loadLedger();
}
$("#p-consent").addEventListener("submit", (e) => busy(e.submitter || e.target.querySelector("button:not(.pw-toggle)"), () => changeConsent("grant"))(e));
onClick('#p-consent [data-act="revoke"]', async () => { if (await hbConfirm("Take back this access? They will be refused straight away.")) await changeConsent("revoke"); });
onClick("#p-export", async () => {
  const data = await api("/my/export");
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const a = document.createElement("a"); a.href = url; a.download = "my-health-data.json"; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast("Your data was downloaded", true);
});
async function loadMyDocs() {
  try { $("#p-doclist tbody").innerHTML = docRows(await api("/my/documents"), "p"); } catch (err) { toast(err.message); }
}
onSubmit("#p-docform", async () => {
  const f = $("#p-docfile").files[0]; if (!f) return;
  const fd = new FormData(); fd.append("file", f, f.name);
  const r = await api("/my/documents", { method: "POST", body: fd });
  toast(`Document saved. Ledger block ${r.ledger_block || "(queued)"}`, true); $("#p-docform").reset(); loadMyDocs(); loadMyLists(); loadLedger();
});
$("#p-doclist").addEventListener("click", (e) => { const b = e.target.closest("[data-doc]"); if (b) busy(b, () => fetchFile("/documents/" + b.dataset.doc, b.dataset.name))(e); });
// ---- Demo accounts from the real dataset (only when the server runs with DEMO_LOGIN=1) ----
(async function demoAccounts() {
  try {
    const res = await fetch(API + "/demo/accounts"); if (!res.ok) return;
    const d = await res.json(); if (!d.accounts || !d.accounts.length) return;
    const order = ["admin", "doctor", "patient", "insurance", "lab", "pharmacy"];
    $("#demo-pick").innerHTML = d.accounts.sort((a, b) => order.indexOf(a.role) - order.indexOf(b.role)).map((a) => `<option value="${esc(a.username)}">${esc(a.label)}</option>`).join("");
    $("#demo-fill").addEventListener("click", () => { const f = $("#login-form"); f.querySelector("input[name=username]").value = $("#demo-pick").value; f.querySelector("input[type=password]").value = d.password; });
    $("#demo-box").hidden = false;
  } catch (e) { /* not a demo server */ }
})();

// ---- Travel care (patient side) ----
const TRAVEL_STATE = { ACTIVE: "Active", EXPIRED: "Expired", REVOKED: "Cancelled", USED_UP: "Used up" };
async function loadTravel() {
  try {
    const p = await api("/my/health-profile");
    $("#tp-blood").value = p.blood_group || ""; $("#tp-allergies").value = p.allergies || ""; $("#tp-conditions").value = p.conditions || "";
    $("#tp-meds").value = p.medications || ""; $("#tp-ename").value = p.emergency_name || ""; $("#tp-ephone").value = p.emergency_phone || "";
    const [shares, visits] = await Promise.all([api("/my/travel-shares"), api("/my/travel-visits")]);
    $("#tp-list tbody").innerHTML = rows(shares, (s) => `<tr><td>${esc(s.label || "")}</td><td>${badge(TRAVEL_STATE[s.state] || s.state, s.state === "ACTIVE" ? "GRANTED" : "REVOKED")}</td><td>${esc(s.uses)} / ${esc(s.max_uses)}</td><td>${day(s.expires_at)}</td><td>${esc(s.scopes.join(", "))}</td><td>${s.state === "ACTIVE" ? `<button class="danger" data-tshare="${esc(s.id)}">Cancel code</button>` : ""}</td></tr>`, 6, "No travel codes yet.");
    $("#tp-visits tbody").innerHTML = rows(visits, (v) => `<tr><td>${day(v.opened_at)}</td><td>${esc([v.hospital, v.city, v.state, v.country].filter(Boolean).join(", "))}</td><td>${esc(v.clinician_name)} <span class="hint">licence</span> <span class="hint">${esc(v.licence_no)}</span></td><td>${esc(v.reason)}</td><td>${v.note ? esc(v.note) + (v.medicines ? `<br><span class="hint">Medicines advised:</span> <span class="hint">${esc(v.medicines)}</span>` : "") : "<span class='hint'>No note yet</span>"}</td></tr>`, 5, "No visits yet.");
  } catch (err) { toast(err.message); }
}
onSubmit("#p-profile", async () => {
  const r = await api("/my/health-profile", { method: "PUT", json: { blood_group: $("#tp-blood").value, allergies: $("#tp-allergies").value, conditions: $("#tp-conditions").value, medications: $("#tp-meds").value, emergency_name: $("#tp-ename").value, emergency_phone: $("#tp-ephone").value } });
  toast(r.message, true); loadLedger();
});
onSubmit("#p-travelform", async () => {
  const scopes = [...document.querySelectorAll("#tp-scopes input:checked")].map((x) => x.value);
  const r = await api("/my/travel-shares", { method: "POST", json: { hours: +$("#tp-hours").value, max_uses: +$("#tp-uses").value, label: $("#tp-label").value || null, scopes } });
  $("#tp-code").textContent = r.code; $("#tp-newcode").hidden = false; $("#tp-label").value = "";
  toast("Travel code made", true); loadTravel(); loadLedger();
});
$("#tp-list").addEventListener("click", (e) => { const b = e.target.closest("[data-tshare]"); if (b) busy(b, async () => { if (await hbConfirm("Cancel this code? It stops working straight away.")) { await api("/my/travel-shares/" + b.dataset.tshare, { method: "DELETE" }); $("#tp-newcode").hidden = true; loadTravel(); loadLedger(); } })(e); });

// ---- Travel care (visiting clinician, no account) ----
let travelCode = null, travelVisit = null;
function renderTravel(b) {
  const p = b.profile;
  $("#t-summary").innerHTML = `<p><strong>${esc(b.patient.name)}</strong>, ${esc(b.patient.age)}, ${esc(b.patient.gender)}</p><table><tbody>
    <tr><th scope="row">Blood group</th><td>${esc(p.blood_group || "Not given")}</td></tr><tr><th scope="row">Allergies</th><td>${esc(p.allergies || "Not given")}</td></tr>
    <tr><th scope="row">Long-term conditions</th><td>${esc(p.conditions || "Not given")}</td></tr><tr><th scope="row">Medicines</th><td>${esc(p.medications || "Not given")}</td></tr>
    <tr><th scope="row">Emergency contact</th><td>${esc([p.emergency_name, p.emergency_phone].filter(Boolean).join(", ") || "Not given")}</td></tr></tbody></table>
    <p class="hint">${esc(b.notice)}</p><p class="hint">Code works until (UTC)</p><p class="hint">${day(b.expires_at)}</p>`;
  let x = "";
  if (b.labs) x += `<h3>Lab results</h3><table><thead><tr><th>Test</th><th>Result</th><th>Date (UTC)</th></tr></thead><tbody>${rows(b.labs, (r) => `<tr><td>${esc(r.test_name)}</td><td>${esc(r.result)}</td><td>${day(r.at)}</td></tr>`, 3, "No lab results.")}</tbody></table>`;
  if (b.prescriptions) x += `<h3>Prescriptions</h3><table><thead><tr><th>Medicine</th><th>Dose</th><th>Date (UTC)</th></tr></thead><tbody>${rows(b.prescriptions, (r) => `<tr><td>${esc(r.medication)}</td><td>${esc(r.dosage)}</td><td>${day(r.at)}</td></tr>`, 3, "No prescriptions.")}</tbody></table>`;
  if (b.documents) x += `<h3>Documents</h3><table><thead><tr><th>File</th><th>Size</th><th></th></tr></thead><tbody>${rows(b.documents, (d) => `<tr><td>${esc(d.filename)}</td><td>${bytes(d.size)}</td><td><button class="ghost" data-tdoc="${esc(d.id)}" data-name="${esc(d.filename)}">Download</button></td></tr>`, 3, "No documents.")}</tbody></table>`;
  $("#t-extra").innerHTML = x; $("#t-result").hidden = false;
}
onSubmit("#t-form", async (f) => {
  const d = Object.fromEntries(new FormData(f)); travelCode = d.code;
  const b = await api("/travel/open", { method: "POST", json: d }); travelVisit = b.visit_id; renderTravel(b); toast("Travel code opened", true);
});
onSubmit("#t-note", async (f) => {
  const d = Object.fromEntries(new FormData(f));
  const r = await api(`/travel/visits/${travelVisit}/note`, { method: "POST", headers: { "X-Travel-Code": travelCode }, json: { note: d.note, medicines: d.medicines || null } });
  toast(r.message, true);
});
$("#t-extra").addEventListener("click", (e) => {
  const b = e.target.closest("[data-tdoc]"); if (!b) return;
  busy(b, async () => {
    const res = await fetch(API + `/travel/visits/${travelVisit}/documents/${b.dataset.tdoc}`, { headers: { "X-Travel-Code": travelCode } });
    if (!res.ok) { let m = null; try { m = (await res.json()).detail; } catch (x) {} throw new Error(m || "Download failed"); }
    const url = URL.createObjectURL(await res.blob()); const a = document.createElement("a"); a.href = url; a.download = b.dataset.name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  })(e);
});
onClick("#p-fhir", () => fetchFile("/fhir/me/Bundle", "my-health-data.fhir.json").then(() => toast("FHIR bundle downloaded", true)));
onClick("#p-csv", async () => {
  const rows = await api("/my/access-history");
  // A cell that starts with = + - @ could run as a formula in a spreadsheet, so it gets a leading apostrophe.
  const cell = (v) => { let t = v == null ? "" : String(v); if (/^[=+\-@\t\r]/.test(t)) t = "'" + t; return '"' + t.replace(/"/g, '""') + '"'; };
  const cols = ["block", "at", "event", "username", "role", "action", "reason"];
  const csv = [cols.join(",")].concat(rows.map((r) => cols.map((c) => cell(r[c])).join(","))).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv" }));
  const a = document.createElement("a"); a.href = url; a.download = "my-access-log.csv"; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast("Your access log was downloaded", true);
});
onClick("#p-delete", async () => {
  if (!(await hbConfirm("Ask for your name, age, gender, phone and email to be deleted and your account closed? This cannot be undone once an administrator completes it."))) return;
  const r = await api("/my/deletion-request", { method: "POST" }); toast(r.message, true);
});
onClick("#p-print", async () => { window.print(); });
onSubmit("#p-claim", async (f) => {
  const r = await api("/claims", { method: "POST", json: { amount: +$("#c-amount").value, description: $("#c-desc").value } });
  toast(`Claim submitted. Ledger block ${r.ledger_block || "(queued)"}`, true);
  $("#p-claim").reset(); await loadMyLists(); loadLedger();
});

/* ---------- doctor ---------- */
let openPid = null;
async function loadDoctorExtras() {
  const soft = (path) => api(path).catch((err) => (err.status === 403 ? null : Promise.reject(err)));   // 403 = the patient did not share this category
  const [lab, rx, docs] = await Promise.all([soft(`/lab/results/${openPid}`), soft(`/doctor/prescriptions/${openPid}`), soft(`/documents/patient/${openPid}`)]);
  const NOT = "The patient has not shared this.";
  $("#d-doclist tbody").innerHTML = docs ? docRows(docs, "d") : `<tr><td colspan="4">${NOT}</td></tr>`;
  $("#d-doc-note").textContent = docs ? "Each download is recorded on the ledger and the patient can see it." : "";
  if (!lab) $("#d-lab tbody").innerHTML = `<tr><td colspan="3">${NOT}</td></tr>`;
  if (!rx) $("#d-rx tbody").innerHTML = `<tr><td colspan="3">${NOT}</td></tr>`;
  if (lab) $("#d-lab tbody").innerHTML = rows(lab, (x) => `<tr><td>${esc(x.test_name)}</td><td>${esc(x.result)}</td><td>${day(x.at)}</td></tr>`, 3, "No lab results.");
  if (rx) $("#d-rx tbody").innerHTML = rows(rx, (x) => `<tr><td>${esc(x.medication)}</td><td>${esc(x.dosage)}</td><td>${badge(x.status, x.status === "DISPENSED" ? "GRANTED" : "")}</td></tr>`, 3, "No prescriptions.");
}
onSubmit("#d-open", async () => {
  const out = $("#d-result"); openPid = null; $("#d-more").hidden = true;
  try {
    const p = await api("/doctor/patient/" + encodeURIComponent($("#d-pid").value));
    openPid = p.patient_id;
    out.innerHTML = `<p>${badge("ACCESS GRANTED", "ok")}</p><dl><dt>Patient ID</dt><dd>${esc(p.patient_id)}</dd><dt>Name</dt><dd>${esc(p.name)}</dd><dt>Age</dt><dd>${esc(p.age)}</dd><dt>Gender</dt><dd>${esc(p.gender)}</dd><dt>Phone</dt><dd>${esc(p.phone)}</dd></dl>`;
    await loadDoctorExtras(); $("#d-more").hidden = false;
  } catch (err) { out.innerHTML = `<p>${badge("DENIED (" + (err.status || "") + ")", "bad")} ${esc(err.message)}</p>`; }
  loadLedger();
});
$("#d-doclist").addEventListener("click", (e) => { const b = e.target.closest("[data-doc]"); if (b) busy(b, () => fetchFile("/documents/" + b.dataset.doc, b.dataset.name).then(() => loadLedger()))(e); });
onSubmit("#d-docform", async () => {
  const f = $("#d-docfile").files[0]; if (!f) return;
  const fd = new FormData(); fd.append("file", f, f.name);
  const r = await api("/documents/patient/" + openPid, { method: "POST", body: fd });
  toast(`Document saved. Ledger block ${r.ledger_block || "(queued)"}`, true); $("#d-docform").reset(); await loadDoctorExtras(); loadLedger();
});
onClick("#d-fhir", () => fetchFile(`/fhir/Patient/${openPid}/Bundle`, `patient-${openPid}.fhir.json`).then(() => loadLedger()));
onSubmit("#d-prescribe", async () => {
  const r = await api("/doctor/prescriptions", { method: "POST", json: { patient_id: openPid, medication: $("#rx-med").value, dosage: $("#rx-dose").value } });
  toast(`Prescription saved. Ledger block ${r.ledger_block || "(queued)"}`, true);
  $("#d-prescribe").reset(); await loadDoctorExtras(); loadLedger();
});
onSubmit("#d-emergency", async () => {
  const out = $("#e-result");
  try {
    const r = await api("/emergency-access", { method: "POST", json: { patient_id: +$("#e-pid").value, reason: $("#e-reason").value } });
    const rec = await api(`/emergency-access/${r.request_id}/patient-record`);
    out.innerHTML = `<p>${badge("APPROVED", "ok")} expires ${esc(r.expires_at_utc)}</p><dl><dt>Name</dt><dd>${esc(rec.patient.name)}</dd><dt>Age</dt><dd>${esc(rec.patient.age)}</dd><dt>Gender</dt><dd>${esc(rec.patient.gender)}</dd></dl><p class="hint">${esc(rec.notice)}</p>`;
  } catch (err) { out.innerHTML = `<p>${badge("DENIED", "bad")} ${esc(err.message)}</p>`; }
  loadLedger();
});

/* ---------- doctor appointments ---------- */
async function loadDoctorAppts() {
  try {
    const list = await api("/doctor/appointments");
    $("#d-appts tbody").innerHTML = rows(list, (x) => `<tr><td>${day(x.slot)}</td><td>${esc(x.patient_id)}</td><td>${esc(x.reason)}</td><td>${badge(x.status, APPT_BAD[x.status] || "")}</td><td>` +
      (x.status === "REQUESTED" ? `<button data-appt="confirm" data-id="${esc(x.id)}">Confirm</button> <button class="danger" data-appt="decline" data-id="${esc(x.id)}">Decline</button>` : x.status === "CONFIRMED" ? `<button class="secondary" data-appt="complete" data-id="${esc(x.id)}">Mark done</button>` : "") + "</td></tr>", 5, "No appointments yet.");
    hbChart.pie($("#ch-d-status"), hbChart.count(list, "status"), { title: "My appointments by status" });
    const days = [...Array(14)].map((_, i) => new Date(Date.now() + i * 864e5).toISOString().slice(0, 10));
    const open = list.filter((x) => x.status !== "CANCELLED" && x.status !== "DECLINED");
    hbChart.bar($("#ch-d-week"), days.map((d) => ({ label: d.slice(5), value: open.filter((x) => x.slot.slice(0, 10) === d).length })), { title: "Booked appointments, next 14 days", single: true, yName: "Appointments" });
  } catch (err) { toast(err.message); }
}
$("#d-appts").addEventListener("click", (e) => {
  const a = e.target.dataset && e.target.dataset.appt;
  if (a) busy(e.target, async () => { const r = await api(`/doctor/appointments/${e.target.dataset.id}/decision`, { method: "POST", json: { action: a } }); toast(r.message, true); await loadDoctorAppts(); loadLedger(); })(e);
});

let labPid = null;
async function labLoad() {
  const msg = $("#l-msg");
  try {
    const r = await api(`/lab/results/${labPid}`);
    msg.innerHTML = badge("ACCESS GRANTED", "ok");
    hbChart.bar($("#ch-l-tests"), hbChart.count(r, "test_name"), { title: "Results on file, by test", horizontal: true, single: true, yName: "Results" });
    $("#l-table tbody").innerHTML = rows(r, (x) => `<tr><td>${esc(x.test_name)}</td><td>${esc(x.result)}</td><td>${day(x.at)}</td></tr>`, 3, "No results yet.");
  } catch (err) { msg.innerHTML = `${badge("DENIED (" + (err.status || "") + ")", "bad")} ${esc(err.message)}`; $("#l-table tbody").innerHTML = ""; throw err; }
}
onSubmit("#l-open", async () => { labPid = +$("#l-pid").value; try { await labLoad(); } catch (e) {} loadLedger(); });
onSubmit("#l-add", async () => {
  if (!labPid) return toast("Enter a Patient ID and press Show results first");
  const r = await api("/lab/results", { method: "POST", json: { patient_id: labPid, test_name: $("#l-test").value, result: $("#l-result").value } });
  toast(`Result saved. Ledger block ${r.ledger_block || "(queued)"}`, true);
  $("#l-add").reset(); await labLoad(); loadLedger();
});

/* ---------- pharmacy ---------- */
let phPid = null;
async function phLoad() {
  const msg = $("#ph-msg");
  try {
    const r = await api(`/pharmacy/prescriptions/${phPid}`);
    msg.innerHTML = badge("ACCESS GRANTED", "ok");
    hbChart.pie($("#ch-ph-status"), hbChart.count(r, "status"), { title: "Prescriptions by status" });
    $("#ph-table tbody").innerHTML = rows(r, (x) => `<tr><td>${esc(x.id)}</td><td>${esc(x.medication)}</td><td>${esc(x.dosage)}</td><td>${badge(x.status, x.status === "DISPENSED" ? "GRANTED" : "")}</td>
      <td>${x.status === "PRESCRIBED" ? `<button data-dispense="${esc(x.id)}">Dispense</button>` : ""}</td></tr>`, 5, "No prescriptions.");
  } catch (err) { msg.innerHTML = `${badge("DENIED (" + (err.status || "") + ")", "bad")} ${esc(err.message)}`; $("#ph-table tbody").innerHTML = ""; }
}
onSubmit("#ph-open", async () => { phPid = +$("#ph-pid").value; await phLoad(); loadLedger(); });
$("#ph-table").addEventListener("click", (e) => {
  const id = e.target.dataset && e.target.dataset.dispense;
  if (id) busy(e.target, async () => { const r = await api("/pharmacy/dispense/" + id, { method: "POST" }); toast(`Dispensed. Ledger block ${r.ledger_block || "(queued)"}`, true); await phLoad(); loadLedger(); })(e);
});

/* ---------- insurance ---------- */
let insPid = null;
async function insLoad() {
  const msg = $("#i-msg");
  try {
    const r = await api(`/insurance/claims/${insPid}`);
    msg.innerHTML = badge("ACCESS GRANTED", "ok");
    hbChart.pie($("#ch-i-status"), hbChart.count(r, "status"), { title: "Claims by status" });
    hbChart.bar($("#ch-i-amount"), r.slice().reverse().map((x) => ({ label: "#" + x.id, value: x.amount })), { title: "Claim amounts", yName: "Amount", single: true });
    $("#i-table tbody").innerHTML = rows(r, (x) => `<tr><td>${esc(x.id)}</td><td>${esc(x.amount)}</td><td>${esc(x.description)}</td><td>${badge(x.status, x.status === "APPROVED" ? "GRANTED" : x.status === "REJECTED" ? "REVOKED" : "")}</td>
      <td>${x.status === "SUBMITTED" ? `<button data-decide="APPROVED" data-id="${esc(x.id)}">Approve</button> <button class="danger" data-decide="REJECTED" data-id="${esc(x.id)}">Reject</button>` : ""}</td></tr>`, 5, "No claims.");
  } catch (err) { msg.innerHTML = `${badge("DENIED (" + (err.status || "") + ")", "bad")} ${esc(err.message)}`; $("#i-table tbody").innerHTML = ""; }
}
onSubmit("#i-open", async () => { insPid = +$("#i-pid").value; await insLoad(); loadLedger(); });
$("#i-table").addEventListener("click", (e) => {
  const d = e.target.dataset && e.target.dataset.decide;
  if (d) busy(e.target, async () => { const r = await api(`/insurance/claims/${e.target.dataset.id}/decision`, { method: "POST", json: { decision: d } }); toast(`${r.message}. Ledger block ${r.ledger_block || "(queued)"}`, true); await insLoad(); loadLedger(); })(e);
});

/* ---------- admin ---------- */
async function loadAdmin() {
  try {
    const [st, users, em, dels, msgs] = await Promise.all([api("/admin/stats"), api("/admin/users"), api("/admin/emergency-log"), api("/admin/deletion-requests"), api("/admin/contact-messages")]);
    api("/admin/charts").then((c) => {
      hbChart.pie($("#ch-a-roles"), c.users_by_role, { title: "Accounts by role", yName: "Accounts" });
      hbChart.bar($("#ch-a-appt"), c.appointments_by_status, { title: "Appointments by status", yName: "Appointments" });
      hbChart.line($("#ch-a-day"), c.appointments_per_day, { title: "Appointments requested per day (14 days)", yName: "Requests" });
      hbChart.bar($("#ch-a-emerg"), c.emergency_by_status, { title: "Emergency requests by status", yName: "Requests", single: true });
    }).catch(() => {});
    $("#a-del tbody").innerHTML = rows(dels, (r) => `<tr><td>${esc(r.id)}</td><td>${esc(r.patient_id)}</td><td>${esc(r.status)}</td><td>${day(r.created_at)}</td><td>${r.status === "PENDING" ? `<button class="danger" data-del="${esc(r.id)}">Complete deletion</button>` : ""}</td></tr>`);
    $("#a-contact tbody").innerHTML = rows(msgs, (r) => `<tr><td>${esc(r.id)}</td><td>${esc(r.name)}</td><td>${esc(r.email)}</td><td>${esc(r.message)}</td><td>${day(r.created_at)}</td></tr>`);
    $("#a-stats").innerHTML = "<dl>" + Object.entries(st).map(([k, v]) => `<dt>${esc(k.replace(/_/g, " "))}</dt><dd>${esc(v)}</dd>`).join("") + "</dl>";
    $("#a-users tbody").innerHTML = rows(users, (u) => `<tr><td>${esc(u.id)}</td><td>${esc(u.username)}</td><td>${esc(u.role)}</td>
      <td>${u.id === +me.sub ? "(you)" : `<button class="${u.disabled ? "" : "ghost"}" data-disable="${esc(u.id)}" data-val="${!u.disabled}">${u.disabled ? "Enable" : "Disable"}</button>`} ${u.disabled ? badge("DISABLED", "bad") : ""}</td>
      <td><button class="ghost" data-reset="${esc(u.id)}">Reset password</button></td><td>${u.role === "doctor" ? `<button class="${u.emergency_enabled ? "danger" : "ghost"}" data-emerg="${esc(u.id)}" data-val="${!u.emergency_enabled}">${u.emergency_enabled ? "On · turn off" : "Off · turn on"}</button>` : ""}</td></tr>`, 6);
    loadPeers();
    loadFabricNetwork();
    loadOnchain();
    $("#a-emerg tbody").innerHTML = rows(em, (r) => `<tr><td>${esc(r.id)}</td><td>${esc(r.patient_id)}</td><td>${esc(r.doctor_id)}</td><td>${esc(r.reason)}</td><td>${esc(r.status)}</td><td>${day(r.at)}</td></tr>`, 6, "No emergency requests.");
  } catch (err) { toast(err.message); }
}
async function loadFabricNetwork() {
  const box = $("#fabric-status");
  const checked = $("#fabric-checked");
  if (!box) return;

  box.textContent = "Checking Fabric network...";
  try {
    const data = await api("/admin/fabric/status");
    const organisations = data.organisations || {};

    const status = (value) => value
      ? badge("ONLINE", "good")
      : badge("OFFLINE", "bad");

    const orgRows = Object.entries(organisations).map(([name, org]) => `
      <tr>
        <td>${esc(name)}</td>
        <td>${status(org.peer_reachable)}</td>
        <td>${status(org.chaincode_service_reachable)}</td>
        <td>${org.channel_query_ok ? esc(org.height) : "Unavailable"}</td>
        <td>${org.chaincode_committed ? esc(org.chaincode_version) : "Not confirmed"}</td>
        <td>${esc(org.chaincode_sequence ?? "—")}</td>
      </tr>`).join("");

    const approvals = Object.entries(organisations).map(([name, org]) => `
      <p><strong>${esc(name)}:</strong>
      ${Object.entries(org.approvals || {}).map(([msp, v]) => esc(msp) + " " + esc(v ?? "unknown")).join(" · ") || "unknown"}</p>`
    ).join("");
    const nodes = data.orderer?.nodes || [];
    const ordererLine = nodes.length > 1
      ? `${status(data.orderer?.reachable)} Raft nodes: ${nodes.map((n) => esc(n.name) + " " + (n.reachable ? "up" : "DOWN")).join(", ")} (a majority, ${esc(data.orderer.quorum_needed)} of ${nodes.length}, must be up)`
      : status(data.orderer?.reachable);
    const e = data.endorsement || {};
    const policyLine = e.needed_per_write ? `<p><strong>Write policy:</strong> ${esc(e.needed_per_write)} of ${esc(e.hospitals_total)} hospitals must sign each write (${esc(e.hospitals_up)} up) · writes possible: ${e.writes_possible ? badge("YES", "good") : badge("NO", "bad")}</p>` : "";

    box.innerHTML = `
      <p><strong>Orderer:</strong> ${ordererLine}</p>
      ${policyLine}
      <p><strong>Channel:</strong> ${esc(data.channel)}</p>
      <p><strong>Chaincode:</strong> ${esc(data.chaincode)}</p>
      <p><strong>Ledger comparison:</strong>
        ${data.ledger_consistent ? badge("MATCH", "good") : badge("NOT VERIFIED / MISMATCH", "bad")}
      </p>
      <div style="overflow-x:auto" tabindex="0">
        <table>
          <thead><tr>
            <th>Organisation</th><th>Peer</th><th>Chaincode service</th>
            <th>Channel height</th><th>Chaincode version</th><th>Sequence</th>
          </tr></thead>
          <tbody>${orgRows}</tbody>
        </table>
      </div>
      <h3>Lifecycle approvals</h3>
      ${approvals}
      <p class="hint">Read-only check. Service reachability does not by itself prove transaction readiness.</p>`;

    checked.textContent = "Last checked: " +
      new Date(data.checked_at * 1000).toLocaleString();
  } catch (err) {
    box.textContent = "Fabric status unavailable: " + err.message;
    checked.textContent = "Check failed";
  }
}

async function loadPeers() {
  try {
    const ps = await api("/admin/peers");
    $("#a-peers tbody").innerHTML = rows(ps, (p) => `<tr><td>${esc(p.name)}<br><span class="hint">${esc(p.url)}</span></td><td><code>${esc(p.key_id)}</code></td><td>${esc(p.anchors)}${p.last_height != null ? " (latest height " + esc(p.last_height) + ")" : ""}</td>
      <td><button class="ghost" data-peer-pull="${esc(p.id)}">Pull anchor</button> <button class="ghost" data-peer-check="${esc(p.id)}">Check</button> <button class="ghost" data-peer-del="${esc(p.id)}">Remove</button></td></tr>`, 4, "No peers yet.");
  } catch (err) { toast(err.message); }
}
onSubmit("#a-hosp", async () => { await api(`/admin/users/${+$("#a-hosp-id").value}/hospital`, { method: "PUT", json: { hospital: $("#a-hosp-name").value } }); toast("Hospital set", true); });
onSubmit("#a-peer", async () => {
  const r = await api("/admin/peers", { method: "POST", json: { name: $("#a-peer-name").value, url: $("#a-peer-url").value } });
  toast(`Peer added. Key id ${r.key_id}: confirm it with that hospital by phone.`, true); $("#a-peer").reset(); loadPeers(); loadLedger();
});
$("#a-peers").addEventListener("click", (e) => {
  const t = e.target.closest("button"); if (!t) return; const ds = t.dataset, out = $("#a-peer-result");
  if (ds.peerPull) busy(t, async () => { const r = await api(`/admin/peers/${ds.peerPull}/pull`, { method: "POST" }); out.textContent = `Stored an anchor at height ${r.stored.height}.`; loadPeers(); loadLedger(); })(e);
  if (ds.peerCheck) busy(t, async () => { const r = await api(`/admin/peers/${ds.peerCheck}/check`, { method: "POST" }); out.textContent = `${r.status}: ${r.message}`; toast(r.status === "OK" ? "Peer history matches" : r.status, r.status === "OK"); loadLedger(); })(e);
  if (ds.peerDel) busy(t, async () => { await api(`/admin/peers/${ds.peerDel}`, { method: "DELETE" }); loadPeers(); })(e);
});
onSubmit("#a-create", async () => {
  const r = await api("/admin/users", { method: "POST", json: { username: $("#a-user").value, password: $("#a-pass").value, role: $("#a-role").value } });
  toast(`Created ${r.role} "${r.username}" (id ${r.id})`, true); $("#a-create").reset(); await loadAdmin(); loadLedger();
});
$("#a-del").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-del]"); if (!b) return;
  if (!(await hbConfirm("Erase this patient's personal data and close the account?"))) return;
  busy(b, async () => { await api("/admin/deletion-requests/" + b.dataset.del + "/complete", { method: "POST" }); toast("Deletion completed", true); await loadAdmin(); loadLedger(); })(e);
});
$("#a-users").addEventListener("click", (e) => {
  const t = e.target, ds = t.dataset || {};
  if (ds.disable) busy(t, async () => { await api(`/admin/users/${ds.disable}/disabled`, { method: "POST", json: { value: ds.val === "true" } }); await loadAdmin(); loadLedger(); })(e);
  if (ds.reset) busy(t, async () => {
    const pw = prompt("New password for user " + ds.reset + " (12+ characters):");
    if (!pw) return;
    await api(`/admin/users/${ds.reset}/password`, { method: "POST", json: { new_password: pw } });
    toast("Password reset. Tell the user to change it after login.", true); loadLedger();
  })(e);
  if (ds.emerg) busy(t, async () => { await api(`/admin/users/${ds.emerg}/emergency`, { method: "POST", json: { value: ds.val === "true" } }); await loadAdmin(); loadLedger(); })(e);
});
onClick("#a-import", async () => {
  if (!(await hbConfirm("Load the real datasets into the database? This can take about a minute."))) return;
  const r = await api("/admin/import-research", { method: "POST" });
  toast(`Imported: ${r.research_admissions} admissions, ${r.research_claims} claims`, true); await loadAdmin(); loadLedger();
});

/* ---------- research (doctor) ---------- */
let rPage = 1, rPages = 1;
async function loadResearch() {
  const kind = $("#r-kind").value;
  try {
    const r = await api(`/research/${kind}?page=${rPage}&limit=10`);
    rPages = r.total_pages || 1;
    $("#r-page").textContent = `page ${r.page} of ${rPages} · ${r.total_records} records` + (r.note ? " · " + r.note : "");
    const cols = r.records.length ? Object.keys(r.records[0]) : [];
    $("#r-table thead").innerHTML = "<tr>" + cols.map((c) => `<th>${esc(c)}</th>`).join("") + "</tr>";
    $("#r-table tbody").innerHTML = r.records.length
      ? r.records.map((x) => "<tr>" + cols.map((c) => `<td>${esc(x[c])}</td>`).join("") + "</tr>").join("")
      : "<tr><td class='hint'>No data yet. Ask an admin to press “Import real datasets”.</td></tr>";
  } catch (err) { toast(err.message); }
}
$("#r-kind").addEventListener("change", () => { rPage = 1; loadResearch(); });
$("#r-prev").addEventListener("click", () => { if (rPage > 1) { rPage--; loadResearch(); } });
$("#r-next").addEventListener("click", () => { if (rPage < rPages) { rPage++; loadResearch(); } });

let rChartsDone = false;
async function loadResearchCharts() {
  try {
    const c = await api("/research/charts");
    $("#r-chart-note").textContent = c.admissions_total ? `Computed over all ${c.admissions_total.toLocaleString("en-IN")} admissions and ${c.claims_total.toLocaleString("en-IN")} claims (synthetic data).` : "No data yet. Ask an admin to press “Import real datasets”.";
    hbChart.bar($("#ch-r-cond"), c.condition, { title: "Admissions by condition (top 10)", horizontal: true, single: true, yName: "Admissions" });
    hbChart.pie($("#ch-r-gender"), c.gender, { title: "Admissions by gender", yName: "Admissions" });
    hbChart.hist($("#ch-r-age"), c.age_histogram, { title: "Patient age: how the ages are spread", xName: "Age (years)", yName: "Admissions" });
    hbChart.pie($("#ch-r-type"), c.admission_type, { title: "Admission type", yName: "Admissions" });
    hbChart.line($("#ch-r-month"), c.admissions_per_month, { title: "Admissions per month", xName: "Month", yName: "Admissions" });
    hbChart.hist($("#ch-r-bill"), c.billing_histogram, { title: "Billing amount: how bills are spread", xName: "Billed amount", yName: "Admissions" });
    hbChart.pie($("#ch-r-claim"), c.claim_status, { title: "Insurance claims by status", yName: "Claims" });
    hbChart.hist($("#ch-r-claimamt"), c.claim_billed_histogram, { title: "Claim billed amount: how claims are spread", xName: "Billed amount", yName: "Claims" });
  } catch (err) { /* doctors only */ }
}

/* ---------- ledger ---------- */
async function loadLedger() {
  try {
    const s = await api("/ledger/status");
    $("#ledger").innerHTML = `<dl><dt>Blocks</dt><dd>${esc(s.blocks)}</dd>
      <dt>Integrity</dt><dd>${badge(s.valid ? "VALID" : "BROKEN", s.valid ? "ok" : "bad")} ${esc(s.message)}</dd>
      <dt>Queued</dt><dd>${esc(s.pending_events)} (events waiting to be written)</dd>
      ${s.fabric && s.fabric.enabled ? `<dt>Fabric</dt><dd>${badge(s.fabric.failed ? "ATTENTION" : "MIRRORING", s.fabric.failed ? "bad" : "ok")} sent ${esc(s.fabric.sent)}, failed ${esc(s.fabric.failed)}, waiting ${esc(s.fabric.queued)}</dd>` : ""}
      ${s.signatures ? `<dt>Signatures</dt><dd>${esc(s.signatures.signed)} signed${s.signatures.unsigned ? `, ${esc(s.signatures.unsigned)} older block(s) unsigned` : ""}${s.signatures.bad ? `, ${badge(s.signatures.bad + " BAD", "bad")}` : ""}</dd>` : ""}</dl>
      <p class="hint">The ledger stores only ids and event types, never names or diagnoses.</p>`;
    const bl = await api("/ledger/blocks?limit=15");
    $("#blocks tbody").innerHTML = bl.map((b) => `<tr><td>${esc(b.index)}</td><td>${esc(b.event)}</td><td title="${esc(b.hash)}">${esc(String(b.hash).slice(0, 10))}…</td><td title="${esc(b.previous_hash)}">${esc(String(b.previous_hash).slice(0, 10))}…</td></tr>`).join("");
  } catch (err) { $("#ledger").textContent = "Ledger unavailable: " + err.message; }
}
$("#ledger-refresh").addEventListener("click", loadLedger);
$("#fabric-refresh").addEventListener("click", loadFabricNetwork);
/* Merkle proof, checked in the browser (same rules as backend/ledger_proof.py: leaf = SHA-256(0x00 + hash), node = SHA-256(0x01 + left + right)) */
const hexBytes = (h) => Uint8Array.from(h.match(/../g).map((x) => parseInt(x, 16)));
const toHex = (b) => Array.from(new Uint8Array(b)).map((x) => x.toString(16).padStart(2, "0")).join("");
const sha = async (...parts) => { const n = parts.reduce((a, p) => a + p.length, 0), buf = new Uint8Array(n); let o = 0; parts.forEach((p) => { buf.set(p, o); o += p.length; }); return new Uint8Array(await crypto.subtle.digest("SHA-256", buf)); };
async function checkProofInBrowser(p) {
  let cur = await sha(Uint8Array.of(0), hexBytes(p.block_hash));
  for (const st of p.path) { const sib = hexBytes(st.hash); cur = st.side === "left" ? await sha(Uint8Array.of(1), sib, cur) : await sha(Uint8Array.of(1), cur, sib); }
  return toHex(cur) === p.root;
}
onSubmit("#proof-form", async () => {
  const i = Number($("#proof-index").value), out = $("#proof-result");
  try {
    const p = await api(`/ledger/proof/${encodeURIComponent(i)}`), ok = await checkProofInBrowser(p);
    out.innerHTML = `<p>${badge(ok ? "INCLUDED" : "NOT MATCHING", ok ? "ok" : "bad")} Block ${esc(p.index)} of ${esc(p.blocks)} is ${ok ? "" : "NOT "}in Merkle root <code>${esc(p.root.slice(0, 16))}…</code> (${esc(p.path.length)} step${p.path.length === 1 ? "" : "s"}, checked in this browser).</p>`;
  } catch (err) { out.textContent = err.message; }
});
onClick("#anchor-get", async () => {
  const a = await api("/ledger/anchor"), url = URL.createObjectURL(new Blob([JSON.stringify(a, null, 2)], { type: "application/json" }));
  const l = document.createElement("a"); l.href = url; l.download = `ledger-anchor-block-${a.height}.json`; l.click(); URL.revokeObjectURL(url);
  $("#anchor-result").textContent = `Anchor for block ${a.height} downloaded. Keep it somewhere safe.`;
});
$("#anchor-file").addEventListener("change", async (e) => {
  const f = e.target.files[0], out = $("#anchor-result"); if (!f) return;
  try { const r = await api("/ledger/verify-anchor", { method: "POST", json: JSON.parse(await f.text()) }); out.innerHTML = `<p>${badge(r.valid ? "ANCHOR HOLDS" : "ANCHOR FAILS", r.valid ? "ok" : "bad")} ${esc(r.message)}</p>`; }
  catch (err) { out.textContent = "That file is not a valid anchor. " + (err.message || ""); }
  e.target.value = "";
});

/* ---------- start ---------- */
if (token) enter(); else show("auth");

// ---- Public chain anchor panel (same data as merkle.html; works with Sepolia, Foundry/anvil or Hardhat) ----
async function loadOnchain() {
  const box = $("#onchain-status");
  if (!box) return;
  box.textContent = "Loading anchors...";
  try {
    const list = await api("/ledger/onchain/anchors");
    if (!list.length) { box.textContent = "No anchor yet. Run foundry-ledger/scripts/anchor.sh (or hardhat-ledger/scripts/anchor_ledger.js) with BACKEND_TOKEN set."; return; }
    const rows = list.slice(0, 5).map((a) => {
      const link = a.explorer_url && /^https:\/\/[a-z.]*etherscan\.io\//.test(a.explorer_url)
        ? `<a href="${esc(a.explorer_url)}" target="_blank" rel="noopener noreferrer">view on Etherscan</a>` : "local chain";
      return `<tr><td>${esc(a.network)} (${esc(a.chain_id)})</td><td>${esc(a.blocks)}</td><td><code>${esc(String(a.root).slice(0, 12))}…</code></td>
        <td><code>${esc(String(a.tx_hash).slice(0, 12))}…</code></td><td>${esc(a.block_number)}</td><td>${link}</td></tr>`;
    }).join("");
    box.innerHTML = `<table><thead><tr><th>Chain</th><th>Ledger blocks</th><th>Root</th><th>Tx</th><th>Chain block</th><th>Proof</th></tr></thead><tbody>${rows}</tbody></table>
      <p class="hint">Contract: <code>${esc(list[0].contract)}</code></p>`;
  } catch (e) { box.textContent = "Could not load anchors: " + e.message; }
}
async function verifyLatestOnchain() {
  const box = $("#onchain-status");
  try {
    const m = await api("/ledger/merkle");
    const v = await api("/ledger/onchain/verify/" + Math.max(0, m.blocks - 1));
    const msg = v.anchored ? (v.verified_on_chain ? "VERIFIED by the smart contract: the latest block is inside an anchored root." : "Anchored root found, but the proof did not verify.")
                           : "Latest ledger state is NOT anchored yet (the ledger grew after the last anchor). Anchor again.";
    box.insertAdjacentHTML("beforeend", `<p><strong>${esc(msg)}</strong></p>`);
  } catch (e) { box.insertAdjacentHTML("beforeend", `<p>${esc("On-chain check unavailable: " + e.message)}</p>`); }
}
$("#onchain-refresh")?.addEventListener("click", loadOnchain);
$("#onchain-verify")?.addEventListener("click", verifyLatestOnchain);


/* Hospital-to-hospital transfer (doctor view) */
async function loadTransfers() {
  try {
    const [h, out, inn] = await Promise.all([api("/transfers/hospitals"), api("/transfers/outbox"), api("/transfers/inbox")]);
    $("#xfer-mine").textContent = h.mine ? "Your hospital: " + h.mine : "Your account has no hospital yet. An administrator can assign one (Admin > Hospital network > Set hospital).";
    const sel = $("#xfer-to"); sel.replaceChildren();
    h.hospitals.filter((x) => x !== h.mine).forEach((x) => { const o = document.createElement("option"); o.value = x; o.textContent = x; sel.appendChild(o); });
    $("#xfer-out tbody").innerHTML = rows(out, (t) => `<tr><td>${esc(t.id)}</td><td>${day(t.created_at)}</td><td>${esc(t.patient_id)}</td><td>${esc(t.to_hospital)}</td><td>${badge(t.status, t.status === "DELIVERED" ? "good" : "bad")}${t.reason ? ` <span class="hint">${esc(t.reason)}</span>` : ""}</td><td>${t.status !== "DELIVERED" ? "" : t.received ? (t.received_verified ? badge("SHA-256 VERIFIED", "good") : badge("HASH MISMATCH", "bad")) + " " + day(t.received_at) : "not yet"}</td></tr>`, 5, "Nothing sent yet.");
    $("#xfer-in tbody").innerHTML = rows(inn, (t) => `<tr><td>${esc(t.id)}</td><td>${day(t.created_at)}</td><td>${esc(t.patient_id)}</td><td>${esc(t.from_hospital)}</td><td><code>${esc(t.sha256.slice(0, 12))}</code></td><td><button class="ghost" data-recv="${esc(t.id)}">Receive and verify</button></td></tr>`, 6, "Nothing received yet (you also need the patient's consent to see a transfer here).");
  } catch (e) { $("#xfer-mine").textContent = e.message; }
}
let xferTimer = null;
$("#xfer-pid")?.addEventListener("input", () => { clearTimeout(xferTimer); xferTimer = setTimeout(() => $("#xfer-pid").dispatchEvent(new Event("change")), 400); });
let xferLoaded = "";
$("#xfer-pid")?.addEventListener("change", async () => {
  const pid = $("#xfer-pid").value, sel = $("#xfer-doc");
  if (!pid || pid === xferLoaded) return;          // blur after typing must not empty the list while Send is being clicked
  xferLoaded = pid;
  try {
    const docs = await api("/documents/patient/" + encodeURIComponent(pid));
    sel.replaceChildren();
    if (!docs.length) { sel.innerHTML = '<option value="">No documents for this patient</option>'; return; }
    docs.forEach((d) => { const o = document.createElement("option"); o.value = d.id; o.textContent = d.filename + " (" + bytes(d.size) + ")"; sel.appendChild(o); });
  } catch (e) { sel.replaceChildren(); const o = document.createElement("option"); o.value = ""; o.textContent = e.message; sel.appendChild(o); xferLoaded = ""; }
});
$("#xfer-form")?.addEventListener("submit", (e) => busy(e.target.querySelector("button"), async () => {
  const r = await api("/transfers", { method: "POST", json: { patient_id: +$("#xfer-pid").value, document_id: +$("#xfer-doc").value, to_hospital: $("#xfer-to").value } });
  $("#xfer-result").innerHTML = `<p><strong>${esc(r.status)}</strong>: ${esc(r.from_hospital)} to ${esc(r.to_hospital)}${r.reason ? " - " + esc(r.reason) : ""}</p>`;
  toast(r.status === "DELIVERED" ? "Delivered" : "Refused: no consent at the receiving hospital", r.status === "DELIVERED");
  await loadTransfers(); loadLedger();
})(e));
$("#xfer-in")?.addEventListener("click", (e) => {
  const b = e.target.closest("[data-recv]"); if (!b) return;
  busy(b, async () => {
    let res = await fetch(API + "/transfers/" + b.dataset.recv + "/receive", { headers: { Authorization: "Bearer " + token } });
    if (res.status === 401 && refreshTok) { await doRefresh(); res = await fetch(API + "/transfers/" + b.dataset.recv + "/receive", { headers: { Authorization: "Bearer " + token } }); }
    if (!res.ok) { let d = null; try { d = (await res.json()).detail; } catch (x) {} throw new Error(d || "Receive failed (" + res.status + ")"); }
    const verified = res.headers.get("X-SHA256-Verified") === "true";
    const blob = await res.blob();
    const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = "transfer-" + b.dataset.recv; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    $("#xfer-result").innerHTML = `<p><strong>${verified ? "SHA-256 VERIFIED" : "NOT VERIFIED"}</strong>: file from ${esc(res.headers.get("X-Transfer-From"))}, ${bytes(blob.size)}</p>`;
    toast(verified ? "Received and verified" : "Hash mismatch", verified);
    await loadTransfers(); loadLedger();
  })(e);
});
