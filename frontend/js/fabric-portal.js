/* Patient / doctor view of the Fabric dashboard. Server checks every call (/fabric/portal/*); this file only renders. */
(() => {
"use strict";
const $ = id => document.getElementById(id);
let token = null, me = null, recs = [];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function call(path, opt = {}) {
  const r = await fetch(path, {...opt, headers: {Authorization: "Bearer " + token, ...(opt.body ? {"Content-Type": "application/json"} : {})}, cache: "no-store"});
  const d = await r.json().catch(() => ({detail: "Server returned a non-JSON response"}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail));
  return d;
}
function out(html, cls) { const b = $("pfResult"); b.className = cls || ""; b.innerHTML = html; }
function kv(rows) { return rows.map(([k, v]) => `<div class="statline"><span>${esc(k)}</span><strong>${esc(v)}</strong></div>`).join(""); }
function download(name, b64) {
  const bin = atob(b64), a = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) a[i] = bin.charCodeAt(i);
  const u = URL.createObjectURL(new Blob([a])), l = document.createElement("a"); l.href = u; l.download = name || "record.bin"; l.click(); setTimeout(() => URL.revokeObjectURL(u), 3000);
}
function sel() { const v = $("pfRec").value; if (!v) throw new Error("Choose a record first"); const [p, r] = v.split("|"); return {patient_id: p, record_id: r}; }

async function load() {
  try {
    me = await call("/fabric/portal/me");
  } catch (e) { $("pfInfo").textContent = e.message; $("pfTag").textContent = "NO ACCESS"; return; }
  const patient = me.role === "patient";
  $("pfTitle").textContent = patient ? "My Fabric records" : "Records my hospital may access";
  const noUp = me.role === "insurance"; document.querySelector("#portalPanel details").classList.toggle("hidden", noUp);
  const RL = {doctor: "DOCTOR", lab: "LAB", pharmacy: "PHARMACY", insurance: "INSURANCE"};
  $("pfTag").textContent = (patient ? "PATIENT " + me.fabric_patient_id : (RL[me.role] || me.role) + " · HOSPITAL " + me.hospital);
  $("pfSamplePatient").classList.toggle("hidden", !(patient && me.enabled));
  $("pfSampleStaff").classList.toggle("hidden", patient);
  if (!patient) dsLoad();
  $("pfInfo").textContent = patient
    ? "You see only your own records. Access and transfers are checked by the chaincode against your on-chain consent and written to the audit trail."
    : "You act as Hospital " + me.hospital + ". You see records whose patient consent approves your hospital; the chaincode checks consent again on every access and transfer.";
  $("pfTo").innerHTML = (me.hospitals || []).filter(h => h !== me.hospital).map(h => `<option value="${esc(h)}">Hospital ${esc(h)}</option>`).join("");
  $("pfHosp").innerHTML = (me.hospitals || []).map(h => `<label style="margin-right:12px"><input type="checkbox" value="${esc(h)}" ${h === me.hospital ? "checked disabled" : ""}> Hospital ${esc(h)}</label>`).join("");
  $("pfEnable").classList.toggle("hidden", !(patient && !me.enabled));
  if (patient) $("pfUpPid").value = me.fabric_patient_id, $("pfUpPid").readOnly = true;
  await list();
  netLoad(); ledgerLoad();
}
async function netLoad() {
  try {
    const d = await call("/fabric/portal/status");
    if (!d.configured) { $("pfNetTag").textContent = "NOT CONFIGURED"; $("pfNetBody").textContent = "Fabric is not configured on this server."; return; }
    $("pfNetTag").textContent = d.connected ? "CONNECTED" : "DEGRADED";
    const up = d.orgs.filter(o => o.peer_online).length;
    $("pfNetBody").innerHTML = kv([["Channel / chaincode", d.channel + " / " + d.chaincode], ["Hospital peers online", up + " of " + d.orgs.length],
      ["Orderers online", d.orderer.nodes_up + " of " + d.orderer.nodes_total + " (quorum " + d.orderer.quorum_needed + ")"],
      ["Hospitals needed to endorse a write", d.endorsement.needed_per_write], ["Every peer has the same ledger", d.ledger_consistency],
      ["Block height (Hospital A)", (d.orgs[0] || {}).height]]);
  } catch (e) { $("pfNetBody").textContent = e.message; }
}
async function ledgerLoad() {
  try {
    const d = await call("/fabric/portal/ledger");
    $("pfLedgerBody").innerHTML = d.rows.length ? d.rows.map(r => `<tr><td>${esc(r.at)}</td><td>${esc(r.patient_id)}</td><td>${esc(r.action)}</td><td>${esc(r.by)}</td><td title="${esc(r.tx_id)}">${esc((r.tx_id || "").slice(0, 12))}…</td><td><button type="button" class="secondary pfPr" data-tx="${esc(r.tx_id)}">Prove on ledger</button></td></tr>`).join("")
      : `<tr><td colspan="6" class="empty">No ledger activity yet.</td></tr>`;
    document.querySelectorAll(".pfPr").forEach(b => b.onclick = () => prove(b.dataset.tx));
  } catch (e) { $("pfLedgerBody").innerHTML = `<tr><td colspan="6" class="bad">${esc(e.message)}</td></tr>`; }
}
async function prove(tx) {
  const box = $("pfProof"); box.classList.remove("hidden"); box.textContent = "Reading block from the peer…";
  try {
    const d = await call("/fabric/portal/proof/" + encodeURIComponent(tx));
    box.innerHTML = "<b>Block proof (real Fabric peer)</b>" + kv([["Transaction", d.transaction_id], ["Validation", d.transaction.validation], ["Block number", d.block_number],
      ["Transactions in block", d.transactions_in_block], ["Block header hash", d.block_header_hash], ["Previous block hash", d.block_previous_hash],
      ["Data hash", d.block_data_hash], ["Hash chain verified", d.hash_chain_verified + " (" + d.hash_chain_rule + ")"], ["Chain height", d.chain_height]]);
    box.scrollIntoView({block: "nearest"});
  } catch (e) { box.innerHTML = `<span class="bad">${esc(e.message)}</span>`; }
}
$("pfLedgerRefresh").addEventListener("click", () => { ledgerLoad(); netLoad(); });
async function list() {
  try {
    const d = await call("/fabric/portal/records"); recs = d.records;
    $("pfBody").innerHTML = recs.length ? recs.map(r => `<tr><td>${esc(r.patient_id)}</td><td>${esc(r.record_id)}</td><td>${esc(r.filename)}</td><td>${esc(r.size)}</td><td>${esc(r.storage)}${r.encrypted ? " · encrypted" : ""}</td><td></td></tr>`).join("")
      : `<tr><td colspan="6" class="empty">No records you are allowed to see yet.</td></tr>`;
    $("pfRec").innerHTML = recs.map(r => `<option value="${esc(r.patient_id)}|${esc(r.record_id)}">${esc(r.patient_id)} · ${esc(r.record_id)} · ${esc(r.filename)}</option>`).join("");
  } catch (e) { out("OPERATION FAILED: " + esc(e.message), "bad"); }
}
function bind(id, fn) { $(id).addEventListener("click", async () => { const b = $(id); b.disabled = true; try { await fn(); } catch (e) { out("DENIED / FAILED: " + esc(e.message), "bad"); } finally { b.disabled = false; } }); }

bind("pfEnableBtn", async () => {
  const ap = [...$("pfHosp").querySelectorAll("input:checked")].map(i => i.value);
  const d = await call("/fabric/portal/enable", {method: "POST", body: JSON.stringify({approved_hospitals: ap})});
  out(kv([["Patient", d.patient_id], ["Home hospital", d.home_hospital], ["Approved", d.approved.join(", ")]]));
  await load();
});
bind("pfOpen", async () => {
  const d = await call("/fabric/portal/retrieve", {method: "POST", body: JSON.stringify(sel())});
  out(kv([["Fabric authorization", d.fabric_authorization], ["Integrity", d.integrity], ["Audit entry verified", d.fabric_audit_verified], ["Opened as", d.hospital],
    ["Storage", d.storage], ["Decrypted with", d.decrypted_with], ["SHA-256", d.verified_sha256], ["Ledger transaction", d.fabric_transaction]]) + (d.content_b64 ? `<div class="toolbar"><button type="button" id="pfDl">Download file</button></div>` : `<div class="bad">${esc(d.message)}</div>`), d.success ? "" : "bad");
  if (d.content_b64) $("pfDl").onclick = () => download(d.filename, d.content_b64);
});
bind("pfSend", async () => {
  const to = $("pfTo").value; if (!to) throw new Error("Choose a receiving hospital");
  const d = await call("/fabric/portal/transfer", {method: "POST", body: JSON.stringify({...sel(), to_hospital: to})});
  out(kv([["At", d.at], ["From", d.from_hospital], ["To", d.to_hospital], ["Fabric authorization", d.fabric_authorization], ["Integrity", d.integrity], ["Audit verified", d.audit_verified], ["Delivered bytes", d.delivered_bytes], ["Decision", d.decision], ["Consent version", d.consent_version], ["Ledger transaction", d.fabric_transaction]]) + `<div>${esc(d.reason || d.message || "")}</div>` + (d.fabric_transaction ? `<div class="toolbar"><button type="button" id="pfPrNow">Prove on ledger</button></div>` : ""), d.success ? "" : "bad");
  if (d.fabric_transaction) { $("pfPrNow").onclick = () => prove(d.fabric_transaction); ledgerLoad(); }
});
bind("pfAudit", async () => {
  const {patient_id} = sel(); const d = await call("/fabric/portal/audit/" + encodeURIComponent(patient_id));
  out(d.audit.length ? `<table><thead><tr><th>Time</th><th>Action</th><th>Details</th></tr></thead><tbody>${d.audit.slice(0, 40).map(r => `<tr><td>${esc(r.timestamp)}</td><td>${esc(r.action)}</td><td>${esc(JSON.stringify(r.details || {}))}</td></tr>`).join("")}</tbody></table>` : "No audit entries");
});
bind("pfUpBtn", async () => {
  const f = $("pfUpFile").files[0]; if (!f) throw new Error("Choose a file");
  if (f.size > 5e6) throw new Error("File must be under 5 MB");
  const b64 = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.onerror = no; r.readAsDataURL(f); });
  const d = await call("/fabric/portal/upload", {method: "POST", body: JSON.stringify({patient_id: $("pfUpPid").value.trim(), record_id: $("pfUpRid").value.trim(), filename: f.name, content_b64: b64})});
  out(kv([["Hospital", d.hospital], ["Storage", d.storage], ["SHA-256", d.sha256], ["Fabric transaction", d.fabric_transaction]]));
  await list();
});
async function dsLoad() {
  try {
    const d = await call("/fabric/portal/dataset?limit=12&q=" + encodeURIComponent($("pfDsQ").value.trim()));
    $("pfDsCount").textContent = d.total + " records";
    const noUp = me.role === "insurance";
    $("pfDsBody").innerHTML = d.rows.map(r => `<tr><td>${r.row}</td><td>${esc(r.Name)}</td><td>${esc(r.Age)}/${esc(r.Gender)}</td><td>${esc(r["Medical Condition"])}</td><td>${esc(r.home_hospital)}</td><td>${r.on_fabric ? "yes" : "no"}</td><td>${noUp ? "" : `<button type="button" data-row="${r.row}" class="pfImp">${r.on_fabric ? "Re-check" : "Put on Fabric"}</button>`}</td></tr>`).join("") || `<tr><td colspan="7" class="empty">No match</td></tr>`;
    document.querySelectorAll(".pfImp").forEach(b => b.onclick = async () => { b.disabled = true; try {
      const r = await call("/fabric/portal/dataset/import", {method: "POST", body: JSON.stringify({row: +b.dataset.row})});
      out(kv([["Patient", r.patient_id], ["Record", r.record_id], ["Home hospital", r.home_hospital], ["Status", r.status]])); await list(); await dsLoad();
    } catch (e) { out("FAILED: " + esc(e.message), "bad"); } finally { b.disabled = false; } });
  } catch (e) { $("pfDsBody").innerHTML = `<tr><td colspan="7" class="bad">${esc(e.message)}</td></tr>`; }
}
$("pfDsGo").addEventListener("click", () => dsLoad());
bind("pfSampleBtn", async () => { const r = await call("/fabric/portal/sample", {method: "POST"}); out(kv([["Patient", r.patient_id], ["Record", r.record_id], ["Status", r.status]])); await list(); });
window.addEventListener("fabric-portal-open", e => { token = e.detail.token; if (window._portalErr) { $("pfInfo").textContent = window._portalErr; $("pfTag").textContent = "NO ACCESS"; return; } load(); });
})();
