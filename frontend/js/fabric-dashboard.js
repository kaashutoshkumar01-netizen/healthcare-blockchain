(() => {
"use strict";

let token = null;
let timer = null;
let lastEvents = [];
const $ = id => document.getElementById(id);

const pageInfo = {
 overview:["Network overview","Live peer, orderer and ledger health"],
 topology:["Network topology","Hospital membership, peers, ordering service and endorsement"],
 hospitals:["Hospital management","Live monitoring for Hospital A and Hospital B"],
 hospitalA:["Hospital A monitoring","Peer, chaincode service and ledger status"],
 hospitalB:["Hospital B monitoring","Peer, chaincode service and ledger status"],
 transactions:["Transaction explorer","Real chaincode events queried from Hyperledger Fabric"],
 consent:["Consent management","Read the patient's on-chain consent state"],
 crossAccess:["Cross-hospital access","Submit a Hospital B access request checked by chaincode"],
 audit:["Blockchain audit","Query the on-chain patient audit trail"],
 storage:["Off-chain medical storage","Storage architecture and implementation verification"],
 hardhat:["Hardhat replicated nodes","Live status, block agreement and replication across three nodes"]
};

function show(id, yes) { $(id).classList.toggle("hidden", !yes); }
function setText(id, value) { const el=$(id); if(el) el.textContent = value ?? "—"; }
function valueClass(id, value, good=true) {
 const el=$(id); if(!el)return;
 el.className="value "+(value?(good?"good":"bad"):"bad");
}
function safe(value) { return String(value ?? "—"); }
function pretty(value) {
 return typeof value === "string" ? value : JSON.stringify(value,null,2);
}
function row(label,value) {
 return `<div class="statline"><span>${label}</span><strong>${safe(value)}</strong></div>`;
}
function statusRows(org) {
 return row("Peer endpoint",org.peer_reachable?"ONLINE":"OFFLINE")+
 row("Chaincode service",org.chaincode_service_reachable?"ONLINE":"OFFLINE")+
 row("Channel query",org.channel_query_ok?"SUCCESS":"FAILED")+
 row("Block height",org.height)+
 row("Chaincode version",org.chaincode_version)+
 row("Chaincode sequence",org.chaincode_sequence)+
 row("Committed",org.chaincode_committed?"YES":"NO")+
 row("Block hash",org.block_hash||"Unavailable");
}
async function api(path, options={}) {
 const response=await fetch(path,{
  ...options,
  headers:{
   "Authorization":"Bearer "+token,
   ...(options.body?{"Content-Type":"application/json"}:{}),
   ...(options.headers||{})
  },
  cache:"no-store"
 });
 const data=await response.json().catch(()=>({detail:"Server returned a non-JSON response"}));
 if(response.status===401||response.status===403) {
  logout("Session expired or administrator access required. Please sign in again.");
  throw new Error(data.detail||"Authentication required");
 }
 if(!response.ok) throw new Error(data.detail||("HTTP "+response.status));
 return data;
}

async function authenticatedFetch(path, options={}) {
 const response = await fetch(path, {
  ...options,
  headers: {
   "Authorization": "Bearer " + token,
   ...(options.headers || {})
  },
  cache: "no-store"
 });

 if (response.status === 401 || response.status === 403) {
  const data = await response.clone().json().catch(() => ({}));
  logout(data.detail || "Authentication required. Please sign in again.");
  throw new Error(data.detail || "Authentication required");
 }

 return response;
}

async function login(username,password) {
 const body=new URLSearchParams();
 body.set("username",username);body.set("password",password);
 const r=await fetch("/auth/login",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body});
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw new Error(d.detail||"Login failed");
 if(!d.access_token)throw new Error("Login response did not contain an access token");
 return d.access_token;
}
function logout(message="Logged out.") {
 if(timer)clearInterval(timer);timer=null;token=null;
 show("dashboard",false);show("loginPanel",false);show("fabricLanding",true);
 show("headerRefresh",false);show("headerLogout",false);
 setText("sessionState","AUTHENTICATION REQUIRED");
 setText("message",message);
}
function openPage(name) {
 if(!pageInfo[name])return;
 document.querySelectorAll(".page").forEach(p=>p.classList.add("hidden"));
 show("page-"+name,true);

if ($("hhRefresh")) $("hhRefresh").addEventListener("click", refreshHardhat);

if ($("hhLedgerEventForm")) $("hhLedgerEventForm").addEventListener("submit", e => {
 e.preventDefault();
 const eventType = $("hhLedgerEventType").value.trim();
 const rawPatientId = $("hhLedgerPatientId").value.trim();
 const patientId = rawPatientId ? Number(rawPatientId) : 0;
 if (!/^[A-Za-z0-9_.-]{1,64}$/.test(eventType)) {
  alert("Event type must contain 1-64 letters, numbers, dots, underscores or hyphens.");
  return;
 }
 if (rawPatientId && (!Number.isSafeInteger(patientId) || patientId < 0)) {
  alert("Enter a valid non-negative Patient ID.");
  return;
 }
 hardhatAction("/hardhat/event",
  {event_type:eventType, patient_id:patientId},
  "This sends a REAL ledger event to every online Hardhat node. Continue?",
  "Ledger event");
});

if ($("hhEvent")) $("hhEvent").addEventListener("click", () =>
 hardhatAction("/hardhat/event", {event_type:"DashboardReplicationTest", patient_id:0},
  "This submits a REAL blockchain event to every online Hardhat node. Continue?",
  "Replicated test event"));
if ($("hhDiverge")) $("hhDiverge").addEventListener("click", () =>
 hardhatAction("/hardhat/diverge", {},
  "CONTROLLED TEST: This mines one extra block on Node 2, temporarily making its chain different. You must resynchronize afterward. Continue?",
  "Rogue-node detection test"));

if ($("hhResync")) $("hhResync").addEventListener("click", () =>
 hardhatAction("/hardhat/resync", {},
  "WARNING: Resynchronization resets node state and replays the gateway transaction log. This changes the Hardhat network. Continue?",
  "Node resynchronization"));

document.querySelectorAll(".nav button").forEach(b=>b.classList.toggle("active",b.dataset.page===name));
 setText("pageTitle",pageInfo[name][0]);setText("pageSubtitle",pageInfo[name][1]);
 if(name==="hardhat") refreshHardhat();
}
function renderOrg(prefix,org) {
 const online=!!org.peer_reachable;
 setText(prefix+"Peer",online?"ONLINE":"OFFLINE");
 valueClass(prefix+"Peer",online);
 setText(prefix+"CC",org.chaincode_service_reachable?"ONLINE":"OFFLINE");
 valueClass(prefix+"CC",!!org.chaincode_service_reachable);
 setText(prefix+"Channel",org.channel_query_ok?"SUCCESS":"FAILED");
 valueClass(prefix+"Channel",!!org.channel_query_ok);
 setText(prefix+"Height",org.height);
 setText(prefix+"Hash",org.block_hash||"Unavailable");
 setText(prefix+"Version","Version: "+safe(org.chaincode_version)+" · Sequence: "+safe(org.chaincode_sequence)+" · Committed: "+(org.chaincode_committed?"Yes":"No"));
 setText(prefix+"Approvals",Object.entries(org.approvals||{}).map(([k,v])=>k+"="+v).join(" · ")||"No approval data");
 const detail=$(prefix==="a"?"aDetail":"bDetail");
 if(detail)detail.innerHTML=statusRows(org);
 const summary=$(prefix==="a"?"aSummary":"bSummary");
 if(summary)summary.innerHTML=statusRows(org);
 setText(prefix==="a"?"topA":"topB",online?"Peer online":"Peer unavailable");
 setText(prefix==="a"?"topologyA":"topologyB",online?"ONLINE":"OFFLINE");
}
async function refresh() {
 if(!token)return;
 try {
  const data=await api("/admin/fabric/status");
  const orgs=data.organisations||{};
  const a=orgs["Hospital A"]||{},b=orgs["Hospital B"]||{};
  const online=!!data.orderer?.reachable&&!!a.peer_reachable&&!!b.peer_reachable;
  setText("network",online?"CONNECTED":"DEGRADED");valueClass("network",online);
  setText("orderer",data.orderer?.reachable?"ONLINE":"OFFLINE");valueClass("orderer",!!data.orderer?.reachable);
  setText("channel",data.channel);setText("chaincode",data.chaincode);
  setText("consistency",data.ledger_consistent?"MATCHED":"MISMATCH");valueClass("consistency",!!data.ledger_consistent);
  setText("aHeight",a.height);setText("bHeight",b.height);
  setText("hashMatch",data.ledger_consistent?"MATCHED":"NOT MATCHED");
  setText("checked",new Date(data.checked_at*1000).toLocaleString());
  setText("sideChecked",new Date(data.checked_at*1000).toLocaleTimeString());
  setText("sideNetwork",online?"ONLINE":"DEGRADED");
  setText("topOrderer",data.orderer?.reachable?"Orderer online":"Orderer offline");
  setText("topologyOrderer",data.orderer?.reachable?"ONLINE":"OFFLINE");
  renderOrg("a",a);renderOrg("b",b);
  const approvals=Object.entries(a.approvals||{}).map(([k,v])=>row(k,v?"APPROVED":"NOT APPROVED")).join("");
  $("aApprovals").innerHTML=approvals||'<div class="empty">No approval data</div>';
  setText("sessionState","● ADMIN SESSION ACTIVE");
  $("sessionState").className="pill good";
  if($("error"))setText("error",[a.error,b.error].filter(Boolean).join(" | "));
 } catch(e) {
  if(token)setText("message","Network refresh: "+e.message);
 }
}

async function refreshHardhat() {
 if (!token || !$("page-hardhat")) return;
 try {
  const s = await api("/hardhat/status");
  const nodes = Array.isArray(s.nodes) ? s.nodes : [];
  const online = nodes.filter(n => n.online);
  const agreement = String(s.agreement || "UNKNOWN").toUpperCase();
  setText("hhAgreement", agreement);
  setText("hhOnline", `${online.length} / ${nodes.length || 3}`);
  setText("hhHeight", s.height ?? "—");
  setText("hhReplication", agreement === "MATCHED" && online.length === 3 ? "3 / 3 MATCHED" : `${online.length} / 3 ONLINE`);
  setText("hhContract", s.contract || "Contract not deployed / gateway has no deployment record");
  setText("hhError", s.note || (s.hint || "Gateway reachable; status received."));
  $("hhAgreement").className = "big " + (agreement === "MATCHED" ? "good" : "bad");

  $("hhNodeRows").innerHTML = nodes.length ? nodes.map(n => {
   const suspicious = agreement === "DIVERGED" || (agreement === "BEHIND" && n.online);
   return `<tr>
    <td>${escapeHtml(n.name || "Node")}</td>
    <td>${escapeHtml(n.url || ("Port " + (n.port ?? "—")))}</td>
    <td>${n.online ? '<span class="good">ONLINE</span>' : '<span class="bad">OFFLINE</span>'}</td>
    <td>${escapeHtml(n.height ?? "—")}</td>
    <td class="mono h">${escapeHtml(n.hash_at_common_height || n.hash || "—")}</td>
    <td>${suspicious ? '<span class="bad">CHECK NODE</span>' : (n.online ? "CONSISTENT" : "UNAVAILABLE")}</td>
   </tr>`;
  }).join("") : '<tr><td colspan="6">No node details returned by gateway.</td></tr>';

  try {
   const b = await api("/hardhat/blocks?limit=15");
   const blocks = Array.isArray(b) ? b : (b.blocks || b.result || []);
   $("hhBlockRows").innerHTML = blocks.length ? blocks.map(x => `<tr>
    <td>${escapeHtml(x.number ?? x.height ?? "—")}</td>
    <td class="mono h">${escapeHtml(x.hash || "—")}</td>
    <td class="mono h">${escapeHtml(x.parentHash || x.parent_hash || x.parent || "—")}</td>
    <td>${escapeHtml((x.transactions?.length ?? x.transactionCount ?? x.tx_count ?? "—") + (x.kind ? " · " + x.kind : ""))}</td>
    <td>${escapeHtml(x.timestamp ? new Date(Number(x.timestamp) * 1000).toLocaleString() : "—")}</td>
   </tr>`).join("") : '<tr><td colspan="5">No block history returned.</td></tr>';
  } catch (e) {
   $("hhBlockRows").innerHTML = `<tr><td colspan="5">${escapeHtml(e.message)}</td></tr>`;
  }
  setText("hhUpdated", "Last checked: " + new Date().toLocaleTimeString());
 } catch (e) {
  setText("hhAgreement", "UNAVAILABLE");
  setText("hhOnline", "—");
  setText("hhReplication", "—");
  setText("hhError", "Hardhat gateway unavailable: " + e.message);
  $("hhNodeRows").innerHTML = `<tr><td colspan="6">${escapeHtml(e.message)}</td></tr>`;
 }
}

function renderHardhatActionResult(label, result) {
 const box = $("hhActionResult");
 box.classList.remove("hidden");

 const esc = v => escapeHtml(v == null ? "—" : String(v));
 const nodes = Array.isArray(result?.results) ? result.results : [];
 const success = result?.agreed === true ||
   (nodes.length > 0 && nodes.every(n => n.ok === true));

 let html = `<div class="card" style="padding:16px;margin-top:14px">
  <h3>${esc(label)} — ${success ? '<span class="good">SUCCESS</span>' : '<span class="muted">RESPONSE</span>'}</h3>`;

 if (result && typeof result === "object") {
  const fields = [
   ["Event type", result.event_type],
   ["Block number", result.block],
   ["Replication", result.nodes_used != null ? `${result.nodes_used} / ${result.nodes_total ?? "—"} nodes` : null],
   ["Agreement", result.agreed === true ? "MATCHED" : result.agreed === false ? "NOT MATCHED" : null],
   ["Timestamp", result.timestamp ? new Date(Number(result.timestamp) * 1000).toLocaleString() : null],
   ["Transaction hash", nodes[0]?.tx],
   ["Block hash", result.block_hash]
  ].filter(x => x[1] != null);

  if (fields.length) {
   html += '<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px">';
   html += fields.map(([k,v]) => `<div class="card"><div class="muted">${esc(k)}</div><div class="mono" style="overflow-wrap:anywhere">${esc(v)}</div></div>`).join("");
   html += '</div>';
  }

  if (nodes.length) {
   html += '<h4>Individual node verification</h4><div style="overflow-x:auto"><table><thead><tr><th>Node</th><th>Status</th><th>Block</th><th>Transaction</th><th>Gas used</th></tr></thead><tbody>';
   html += nodes.map(n => `<tr>
    <td>${esc(n.node)}</td>
    <td>${n.ok ? '<span class="good">SUCCESS</span>' : '<span class="bad">FAILED</span>'}</td>
    <td>${esc(n.block)}</td>
    <td class="mono" style="overflow-wrap:anywhere">${esc(n.tx)}</td>
    <td>${esc(n.gasUsed)}</td>
   </tr>`).join("");
   html += '</tbody></table></div>';
  }

  html += '<details style="margin-top:12px"><summary>Raw response</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">' +
   esc(pretty(result)) + '</pre></details>';
 } else {
  html += `<pre>${esc(result)}</pre>`;
 }

 box.innerHTML = html + '</div>';
}

async function hardhatAction(path, body, confirmation, label) {
 if (!confirm(confirmation)) return;
 const box = $("hhActionResult");
 box.classList.remove("hidden");
 box.textContent = label + " in progress...";
 try {
  const result = await api(path, {method:"POST", body:JSON.stringify(body || {})});
  renderHardhatActionResult(label, result);
  await refreshHardhat();
 } catch (e) {
  box.classList.remove("hidden");
  box.innerHTML = `<div class="card"><h3>${escapeHtml(label)} failed</h3><pre style="white-space:pre-wrap">${escapeHtml(e.message)}</pre></div>`;
 }
}

function extractEvents(data) {
 let value=data?.events??data;
 if(typeof value==="string") {
  try{value=JSON.parse(value)}catch{return [{event:value}]}
 }
 if(Array.isArray(value))return value;
 if(value&&typeof value==="object") {
  if(Array.isArray(value.events))return value.events;
  if(Array.isArray(value.result))return value.result;
  return Object.entries(value).map(([key,val])=>({event:key,data:val}));
 }
 return value==null?[]:[{event:String(value)}];
}
function txId(event) {
 return event?.txId||event?.txID||event?.transactionId||event?.transaction_id||event?.id||"Not provided by chaincode";
}
function eventName(event) {
 return event?.eventType||event?.type||event?.action||event?.docType||event?.event||"Fabric event";
}
function renderEvents(events) {
 lastEvents=events;

 const filter=($("eventFilter").value||"").toLowerCase();

 const filtered=events.filter(e=>{
  const searchable=[
   eventName(e),
   txId(e),
   e?.performedBy,
   e?.timestamp,
   pretty(e?.data??e?.payload??e?.details??{})
  ].join(" ").toLowerCase();
  return searchable.includes(filter);
 });

 setText("eventCount",
  `${filtered.length} matching event(s) · ${events.length} returned by Fabric`
 );

 $("eventRows").innerHTML=filtered.length
  ? filtered.map((e,i)=>{
     const name=eventName(e);
     const id=txId(e);
     const org=e?.performedBy||e?.organisation||e?.organization||"Not provided";
     const rawTime=e?.timestamp||e?.time||e?.createdAt;
     const time=rawTime
       ? new Date(rawTime).toLocaleString()
       : "Not provided";
     const details=pretty(e?.data??e?.payload??e?.details??{});

     return `<tr>
       <td>${i+1}</td>
       <td><strong>${escapeHtml(name)}</strong></td>
       <td class="mono">${escapeHtml(id)}</td>
       <td>${escapeHtml(org)}</td>
       <td>${escapeHtml(time)}</td>
       <td><div class="detail">${escapeHtml(details.slice(0,500))}</div></td>
     </tr>`;
    }).join("")
  : '<tr><td colspan="6" class="empty">No matching Fabric events were returned.</td></tr>';

 $("recentEvents").innerHTML=events.length
  ? `<div class="barlist">${events.slice(-18).map(e=>
      `<div class="bar" title="${escapeHtml(eventName(e))}" style="height:${Math.max(10,Math.min(100,25+pretty(e).length%75))}%"></div>`
     ).join("")}</div>
     <div class="detail">${events.length} event item(s) returned by chaincode. Open Transactions to inspect.</div>`
  : '<div class="empty">No events returned. Use the transaction explorer to query Fabric.</div>';
}
function escapeHtml(v) {
 return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
async function loadEvents() {
 $("eventRows").innerHTML='<tr><td colspan="6" class="empty">Querying Hospital A peer...</td></tr>';
 try {
  const data=await api("/admin/fabric/transactions/events");
  renderEvents(extractEvents(data));
 } catch(e) { $("eventRows").innerHTML=`<tr><td colspan="3" class="bad">${escapeHtml(e.message)}</td></tr>`; }
}
async function showResult(id,fn) {
 const box=$(id);show(id,true);box.textContent="Contacting Fabric...";
 try {const result=await fn();box.textContent=pretty(result);return result;}
 catch(e){box.textContent="OPERATION FAILED\n"+e.message;throw e;}
}

$("loginForm").addEventListener("submit",async e=>{
 e.preventDefault();setText("message","Authenticating...");
 try {
  token=await login($("username").value.trim(),$("password").value);
  $("password").value="";show("loginPanel",false);show("fabricLanding",false);show("dashboard",true);
  show("headerRefresh",true);show("headerLogout",true);
  setText("sessionState","● ADMIN SESSION ACTIVE");
  start(window.healthcareInitialPage || "overview");
  window.healthcareInitialPage = "overview";
 }catch(err){setText("message",err.message);}
});
function start(initialPage="overview") {
 openPage(initialPage);refresh();loadEvents();
 if(timer)clearInterval(timer);
 timer=setInterval(()=>{refresh();refreshHardhat();},10000);
}
document.querySelectorAll(".nav button").forEach(b=>b.addEventListener("click",()=>openPage(b.dataset.page)));
document.querySelectorAll("[data-go]").forEach(b=>b.addEventListener("click",()=>{if($("dashboard").classList.contains("hidden")){show("loginPanel",true);$("loginPanel").scrollIntoView({behavior:"smooth",block:"center"});$("username")?.focus();}else openPage(b.dataset.go);}));
$("refresh").addEventListener("click",refresh);
$("headerRefresh").addEventListener("click",refresh);
$("headerLogout").addEventListener("click",()=>logout());
$("loadEvents").addEventListener("click",loadEvents);
$("eventFilter").addEventListener("input",()=>renderEvents(lastEvents));
$("submitEvent").addEventListener("click",async()=>{
 const description=$("eventDescription").value.trim();
 if(description.length<3){$("eventResult").textContent="Enter a description of at least 3 characters.";show("eventResult",true);return;}
 $("submitEvent").disabled=true;
 try {
  await showResult("eventResult",()=>api("/admin/fabric/events",{method:"POST",body:JSON.stringify({description})}));
  $("eventDescription").value="";await loadEvents();await refresh();
 }catch{}finally{$("submitEvent").disabled=false;}
});
$("loadConsent").addEventListener("click",async()=>{
 const id=$("consentPatient").value.trim();
 if(!id){$("consentResult").textContent="Enter a patient ID.";show("consentResult",true);return;}
 await showResult("consentResult",()=>api("/admin/fabric/consent/"+encodeURIComponent(id)));
});
$("requestAccess").addEventListener("click",async()=>{
 const patient_id=$("accessPatient").value.trim(),record_id=$("accessRecord").value.trim();
 const box=$("accessResult");
 if(!patient_id||!record_id){
  box.className="result access-unknown";
  box.textContent="Enter both patient ID and record ID.";
  show("accessResult",true);
  return;
 }
 $("requestAccess").disabled=true;
 box.className="result";
 box.textContent="Submitting request to Hyperledger Fabric...";
 show("accessResult",true);
 try {
  const result=await api("/admin/fabric/cross-hospital/access",{
   method:"POST",
   body:JSON.stringify({patient_id,record_id})
  });
  if(result.transaction_committed && result.decision_verified && result.access_allowed===true){
   box.className="result access-granted";
   box.textContent="ACCESS GRANTED\n\nFabric transaction: COMMITTED\nPatient consent: VERIFIED\nHospital: "+(result.requesting_hospital||"HospitalBMSP")+"\nPatient ID: "+patient_id+"\nRecord ID: "+record_id+"\n\n"+(result.message||"Access permitted by on-chain consent.");
  }else if(result.transaction_committed && result.decision_verified && result.access_allowed===false){
   box.className="result access-denied";
   box.textContent="ACCESS DENIED\n\nFabric transaction: COMMITTED\nPatient consent: VERIFIED\nHospital: "+(result.requesting_hospital||"HospitalBMSP")+"\nPatient ID: "+patient_id+"\nRecord ID: "+record_id+"\n\n"+(result.message||"Access denied by on-chain consent.");
  }else{
   box.className="result access-unknown";
   box.textContent="DECISION UNVERIFIED\n\nFabric transaction: "+(result.transaction_committed?"COMMITTED":"NOT CONFIRMED")+"\nPatient consent: NOT VERIFIED\n\n"+(result.message||"The access decision could not be confirmed from the audit log.");
  }
  await loadEvents();
  await refresh();
 }catch(e){
  box.className="result access-unknown";
  box.textContent="REQUEST FAILED\n\n"+e.message;
 }finally{
  $("requestAccess").disabled=false;
 }
});
$("loadAudit").addEventListener("click",async()=>{
 const id=$("auditPatient").value.trim();
 if(!id){$("auditResult").textContent="Enter a patient ID.";show("auditResult",true);return;}
 await showResult("auditResult",()=>api("/admin/fabric/transactions/audit/"+encodeURIComponent(id)));
});

/* Real IPFS upload + Fabric metadata submission */
$("ipfsUploadForm").addEventListener("submit", async event => {
 event.preventDefault();

 const patient = $("ipfsPatient").value.trim();
 const record = $("ipfsRecord").value.trim();
 const file = $("ipfsFile").files[0];
 const box = $("ipfsUploadResult");
 const button = $("ipfsUploadButton");

 if (!patient || !record || !file) return;

 if (file.size > 5 * 1024 * 1024) {
  box.textContent = "Maximum permitted file size is 5 MB.";
  show("ipfsUploadResult", true);
  return;
 }

 const form = new FormData();
 form.append("patient_id", patient);
 form.append("record_id", record);
 form.append("file", file);

 button.disabled = true;
 box.className = "result";
 box.textContent = "Uploading actual document to IPFS and submitting metadata to Fabric...";
 show("ipfsUploadResult", true);

 try {
  const response = await authenticatedFetch(
   "/admin/fabric/documents/upload",
   {method:"POST", body:form}
  );

  const result = await response.json().catch(() => ({}));

  if (!response.ok) {
   throw new Error(result.detail || "Document upload failed.");
  }

  $("ipfsDownloadPatient").value = patient;
  $("ipfsDownloadRecord").value = record;
  $("accessPatient").value = patient;
  $("accessRecord").value = record;

  box.className = "result access-granted";
  box.textContent =
   "UPLOAD SUCCESSFUL\n\n" +
   "Storage: IPFS\n" +
   "Blockchain: Hyperledger Fabric\n" +
   "Hospital: " + (result.hospital || "HospitalAMSP") + "\n" +
   "Patient ID: " + result.patient_id + "\n" +
   "Record ID: " + result.record_id + "\n" +
   "Filename: " + file.name + "\n" +
   "File size: " + result.file_size + " bytes\n\n" +
   "IPFS CID:\n" + result.cid + "\n\n" +
   "SHA-256:\n" + result.sha256 + "\n\n" +
   "Fabric transaction:\n" + result.fabric_transaction_id + "\n\n" +
   "Fabric committed: " + result.fabric_transaction_committed;

  await refresh();

 } catch (error) {
  box.className = "result access-unknown";
  box.textContent = "UPLOAD FAILED\n\n" + error.message;
 } finally {
  button.disabled = false;
 }
});

/* Real Hospital B authorization + IPFS binary retrieval */
$("ipfsDownloadForm").addEventListener("submit", async event => {
 event.preventDefault();

 const patient = $("ipfsDownloadPatient").value.trim();
 const record = $("ipfsDownloadRecord").value.trim();
 const box = $("ipfsDownloadResult");
 const button = $("ipfsDownloadButton");

 if (!patient || !record) return;

 button.disabled = true;
 box.className = "result";
 box.textContent =
  "Hospital B is requesting access...\n" +
  "Checking Fabric authorization, consent and audit...\n" +
  "Retrieving the actual file from IPFS...";
 show("ipfsDownloadResult", true);

 try {
  const response = await authenticatedFetch(
   "/admin/fabric/documents/access",
   {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({
     patient_id: patient,
     record_id: record
    })
   }
  );

  if (!response.ok) {
   const error = await response.json().catch(() => ({}));
   throw new Error(error.detail || "Authorized document retrieval failed.");
  }

  const authorization = response.headers.get("X-Fabric-Authorization");
  const audit = response.headers.get("X-Fabric-Audit-Verified");
  const integrity = response.headers.get("X-IPFS-Integrity");
  const hash = response.headers.get("X-Document-SHA256");
  const channel = response.headers.get("X-Fabric-Channel");

  if (
   authorization !== "GRANTED" ||
   audit !== "true" ||
   integrity !== "SHA256-VERIFIED" ||
   !hash
  ) {
   throw new Error("Required authorization, audit or integrity verification header is missing.");
  }

  const blob = await response.blob();

  if (!blob.size) {
   throw new Error("The retrieved document is empty.");
  }

  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = "verified-medical-record.bin";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 30000);

  box.className = "result access-granted";
  box.textContent =
   "DOCUMENT RETRIEVED AND VERIFIED SUCCESSFULLY\n\n" +
   "Hospital: HospitalBMSP\n" +
   "Patient ID: " + patient + "\n" +
   "Record ID: " + record + "\n" +
   "Fabric authorization: " + authorization + "\n" +
   "Fabric audit verified: " + audit + "\n" +
   "Fabric channel: " + (channel || "Not returned") + "\n" +
   "IPFS integrity: " + integrity + "\n" +
   "Downloaded size: " + blob.size + " bytes\n\n" +
   "Verified SHA-256:\n" + hash + "\n\n" +
   "Download: verified-medical-record.bin\n\n" +
   "The backend confirmed that the downloaded file matches " +
   "the hash stored on Hyperledger Fabric.";

  await refresh();

 } catch (error) {
  box.className = "result access-denied";
  box.textContent = "RETRIEVAL FAILED\n\n" + error.message;
 } finally {
  button.disabled = false;
 }
});

})();


// Clear, predictable navigation back to the landing page without logging out.
(function(){
 const home=()=>{
  const dash=document.getElementById("dashboard"), landing=document.getElementById("fabricLanding"), loginPanel=document.getElementById("loginPanel");
  if(dash)dash.classList.add("hidden"); if(landing)landing.classList.remove("hidden"); if(loginPanel)loginPanel.classList.add("hidden");
  window.scrollTo({top:0,behavior:"smooth"});
 };
 const back=document.getElementById("backToHome"); if(back)back.addEventListener("click",home);
 document.querySelectorAll("[data-home],#brandHome").forEach(a=>a.addEventListener("click",e=>{e.preventDefault();home();}));
 const cta=document.getElementById("accessDashboard"); if(cta)cta.addEventListener("click",()=>{const l=document.getElementById("loginPanel");if(l){l.classList.remove("hidden");l.scrollIntoView({behavior:"smooth",block:"center"});document.getElementById("username")?.focus();}});
})();
