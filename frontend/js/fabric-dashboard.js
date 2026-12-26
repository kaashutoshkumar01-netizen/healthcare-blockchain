(() => {
"use strict";

let token = null;
window.hcAssistantToken = () => token;   // lets the Ask AI widget reuse this admin session (getter only, token is never stored)
let timer = null;
let lastEvents = [];
const $ = id => document.getElementById(id);

const pageInfo = {
 portal:["My records","Records you may see, access and transfer through Hyperledger Fabric"],
 overview:["Network overview","Live peer, orderer and ledger health"],
 topology:["Network topology","Hospital membership, peers, ordering service and endorsement"],
 hospitals:["Hospital management","Live monitoring of every hospital peer in the network"],
 hospitalA:["Hospital A monitoring","Peer, chaincode service and ledger status"],
 hospitalB:["Hospital B monitoring","Peer, chaincode service and ledger status"],
 transactions:["Transaction explorer","Real chaincode events queried from Hyperledger Fabric"],
 consent:["Consent management","Read the patient's on-chain consent state"],
 crossAccess:["Cross-hospital access","Submit an access request from any hospital, checked by chaincode"],
 audit:["Blockchain audit","Query the on-chain patient audit trail"],
 storage:["Off-chain medical storage","Storage architecture and implementation verification"],
 hardhat:["Hardhat replicated nodes","Live status, block agreement and replication across every node (stake-weighted proposer, 2/3 finality)"]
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

window.fabApi=(p,o)=>api(p,o);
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
/* Every hospital peer and every orderer node from the status API (works for 2 hospitals and for N). textContent only. */
function nodeCard(title, state, lines) {
 const d=document.createElement("div");d.className="node";
 const s=document.createElement("strong");s.textContent=title;d.appendChild(s);
 const st=document.createElement("span");st.textContent=state?"ONLINE":"OFFLINE";st.className=state?"node-up":"node-down";d.appendChild(st);
 lines.forEach(t=>{const l=document.createElement("div");l.className="link";l.textContent=t;d.appendChild(l);});
 return d;
}
function renderAllNodes(data) {
 const box=$("allNodes");if(!box)return;
 const orgs=Object.entries(data.organisations||{}),nodes=data.orderer?.nodes||[];
 box.replaceChildren();
 orgs.forEach(([name,o])=>box.appendChild(nodeCard(name,!!o.peer_reachable,["Peer "+(o.height==null?"height —":"height "+o.height),"Chaincode service "+(o.chaincode_service_reachable?"up":"down")])));
 nodes.forEach(n=>box.appendChild(nodeCard("Orderer "+n.name,!!n.reachable,["Raft node, port "+n.port])));
 const hg=$("hospGrid");
 if(hg){hg.replaceChildren();orgs.forEach(([name,o])=>hg.appendChild(nodeCard(name,!!o.peer_reachable,["Height "+(o.height==null?"—":o.height),"Chaincode "+(o.chaincode_committed?"v"+o.chaincode_version+" committed":"not committed"),"Chaincode service "+(o.chaincode_service_reachable?"up":"down")])));setText("hospTag",orgs.length+" HOSPITALS");}
 const hd=$("hospDetails");
 if(hd){hd.replaceChildren();orgs.forEach(([name,o])=>{const sec=document.createElement("section");sec.className="panel";const head=document.createElement("div");head.className="panel-head";const h=document.createElement("h2");h.textContent=name;const t=document.createElement("span");t.className="tag";t.textContent=name.replace(/\s+/g,"")+"MSP";head.append(h,t);const body=document.createElement("div");body.innerHTML=statusRows(o);sec.append(head,body);hd.appendChild(sec);});}
 for(const id of ["accessFrom","ipfsFrom","ipfsDownloadFrom"]){const sel=$(id);
  if(sel&&sel.options.length!==orgs.length){const cur=sel.value;sel.replaceChildren();orgs.forEach(([name])=>{const op=document.createElement("option");op.value=name;op.textContent=name;sel.appendChild(op);});if(cur)sel.value=cur;}}
 const e=data.endorsement||{},up=nodes.filter(n=>n.reachable).length;
 setText("nodesTag",orgs.length+" HOSPITALS · "+nodes.length+" ORDERER"+(nodes.length===1?"":"S"));
 setText("nodesNote","A write needs "+(e.needed_per_write??orgs.length)+" of "+orgs.length+" hospitals ("+(e.hospitals_up??"?")+" up) and a Raft majority of orderer nodes ("+up+" of "+nodes.length+" up, "+(data.orderer?.quorum_needed??1)+" needed). Writes are possible: "+(e.writes_possible===undefined?"unknown":(e.writes_possible?"YES":"NO"))+".");
}

/* Overview + topology for every hospital (2 to 8). */
function renderFleet(data) {
 const orgs=Object.entries(data.organisations||{}),e=data.endorsement||{},o=data.orderer||{};
 const hashes=new Set(orgs.map(([,x])=>x.block_hash).filter(Boolean));
 const tg=$("topoGrid");
 if(tg){tg.replaceChildren();orgs.forEach(([n,x])=>tg.appendChild(nodeCard(n,!!x.peer_reachable,[x.peer_reachable?"Peer online":"Peer unavailable","Height "+(x.height==null?"—":x.height)])));setText("topoTag",orgs.length+" ORGANISATIONS");}
 setText("topoOrderer2","Orderer: "+(o.nodes_total>1?(o.nodes_up+" of "+o.nodes_total+" Raft nodes up, "+(o.quorum_ok?"quorum OK":"NO quorum")):(o.reachable?"online":"unavailable")));
 const hr=$("heightRows");
 if(hr){hr.replaceChildren();orgs.forEach(([n,x])=>{const r=document.createElement("div");r.className="statline";const a=document.createElement("span");a.textContent=n+" height";const b=document.createElement("strong");b.textContent=x.height==null?"—":x.height;r.append(a,b);hr.appendChild(r);});}
 setText("hashMatch",hashes.size===1&&orgs.length?"ALL "+orgs.length+" MATCH":(hashes.size?"NOT MATCHED":"—"));
 const hs=$("hospSummaries");
 if(hs){hs.replaceChildren();orgs.forEach(([n,x])=>{const sec=document.createElement("section");sec.className="panel";const hd=document.createElement("div");hd.className="panel-head";const h2=document.createElement("h2");h2.textContent=n+" monitoring";const t=document.createElement("span");t.className="tag";t.textContent=n.replace(/\s+/g,"").toUpperCase()+"MSP";hd.append(h2,t);const bd=document.createElement("div");bd.innerHTML=statusRows(x);sec.append(hd,bd);hs.appendChild(sec);});}
 const tp=$("topoPage");
 if(tp){tp.replaceChildren();orgs.forEach(([n,x])=>tp.appendChild(nodeCard(n,!!x.peer_reachable,[n.replace(/\s+/g,"")+"MSP","Chaincode service "+(x.chaincode_service_reachable?"up":"down"),"Height "+(x.height==null?"—":x.height)])));
  (o.nodes||[]).forEach(nd=>tp.appendChild(nodeCard("Orderer "+nd.name,!!nd.reachable,["Raft node"])));}
 setText("policyText",e.needed_per_write?(e.needed_per_write+" of "+e.hospitals_total+" hospitals must endorse every write ("+e.hospitals_up+" up now). Raft orderers need a majority ("+(o.quorum_needed||1)+" of "+(o.nodes_total||1)+")."):"Every hospital organisation in the channel policy must endorse writes.");
}

async function renderServers() {
 const box=$("allNodes");if(!box||!token)return;
 try {
  const c=await api("/admin/cluster");
  c.servers.forEach(s=>{const d=nodeCard("Backend "+s.server_id,s.alive,["Host "+s.host+", pid "+s.pid,"Up "+Math.round(s.uptime_seconds/60)+" min"+(s.server_id===c.served_by?" · answering you":"")]);box.appendChild(d);});
  setText("serversNote",c.servers_alive+" of "+c.servers_total+" backend servers alive · database: "+c.database);
 } catch (e) { setText("serversNote","Backend server list unavailable: "+e.message); }
}

async function refresh() {
 if(!token)return;
 try {
  const data=await api("/admin/fabric/status");
  const orgs=data.organisations||{};
  const a=orgs["Hospital A"]||{},b=orgs["Hospital B"]||{};
  const online=data.endorsement?!!data.endorsement.writes_possible:(!!data.orderer?.reachable&&!!a.peer_reachable&&!!b.peer_reachable);
  setText("network",online?"CONNECTED":"DEGRADED");valueClass("network",online);
  setText("orderer",data.orderer?.reachable?"ONLINE":"OFFLINE");valueClass("orderer",!!data.orderer?.reachable);
  setText("channel",data.channel);setText("chaincode",data.chaincode);
  setText("consistency",data.ledger_consistent?"MATCHED":"MISMATCH");valueClass("consistency",!!data.ledger_consistent);
  setText("aHeight",a.height);setText("bHeight",b.height);
  setText("hashMatch",data.ledger_consistent?"MATCHED":"NOT MATCHED");
  setText("checked",new Date(data.checked_at*1000).toLocaleString());
  setText("sideChecked",new Date(data.checked_at*1000).toLocaleString());
  setText("sideNetwork",online?"ONLINE":"DEGRADED");
  setText("topOrderer",data.orderer?.reachable?"Orderer online":"Orderer offline");
  setText("topologyOrderer",data.orderer?.reachable?"ONLINE":"OFFLINE");
  renderOrg("a",a);renderOrg("b",b);renderAllNodes(data);renderServers();renderFleet(data);{const n=Object.keys(data.organisations||{}).length||2,o=(data.orderer&&data.orderer.nodes_total)||1;setText("netDetail",n+" hospitals · "+o+" orderer node"+(o>1?"s":""));setText("topoTag",n+" ORGANISATIONS");}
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
  const total = s.total ?? (nodes.length || 3);
  setText("hhOnline", `${online.length} / ${total}`);
  setText("hhHeight", s.height ?? "—");
  setText("hhReplication", agreement === "MATCHED" && online.length === total ? `${total} / ${total} MATCHED` : `${online.length} / ${total} ONLINE`);
  setText("hhContract", s.contract || "Contract not deployed / gateway has no deployment record");
  const lb = s.last_block, mp = s.mempool;
  setText("hhError", (s.note || (s.hint || "Gateway reachable; status received.")) + (s.finality_rule ? " Finality: " + s.finality_rule + "." : "") + (mp ? " Mempool: " + mp.pending + " waiting, " + mp.processed + " processed." : "") + (lb ? " Last block " + lb.block + ": proposer " + lb.proposer + ", " + lb.attesting_nodes + " nodes attested (" + lb.attesting_stake + "/" + lb.total_stake + " stake), " + (lb.finalized ? "FINAL" : "NOT FINAL") + "." : ""));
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
  setText("hhUpdated", "Last checked: " + new Date().toLocaleString());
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
       <td class="mono">${escapeHtml(id)}${/^[a-fA-F0-9]{64}$/.test(id)?` <button type="button" class="secondary" data-prove="${escapeHtml(id)}">Prove</button>`:""}</td>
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
  $("password").value="";
  let role="admin";
  try{const pr=await fetch("/fabric/portal/me",{headers:{Authorization:"Bearer "+token}});
   if(pr.ok){const pj=await pr.json();role=pj.role;}
   else if(pr.status===403){role="admin";}
   else{const pj=await pr.json().catch(()=>({}));if(pr.status===400||pr.status===404){role="staff-noprofile";window._portalErr=pj.detail;}}
  }catch(_){}
  show("loginPanel",false);show("fabricLanding",false);show("dashboard",true);
  show("headerLogout",true);
  document.body.dataset.role=role;
  if(role!=="admin"){
   document.querySelectorAll(".nav button").forEach(b=>b.classList.toggle("hidden",b.dataset.page!=="portal"));
   show("headerRefresh",false);
   setText("sessionState","● "+String(role==="staff-noprofile"?"STAFF":role).toUpperCase()+" SESSION ACTIVE");
   openPage("portal");
   window.dispatchEvent(new CustomEvent("fabric-portal-open",{detail:{token,role}}));
   return;
  }
  document.querySelectorAll(".nav button").forEach(b=>b.classList.toggle("hidden",b.dataset.page==="portal"));
  show("headerRefresh",true);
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
// Real block proof for one Fabric transaction (GET /admin/fabric/tx/{id}); nothing is simulated.
async function proveTx(id) {
 $("proofTx").value=id; show("proofResult",true);
 const box=$("proofResult");
 if(!/^[a-fA-F0-9]{64}$/.test(id)){box.textContent="A Fabric transaction ID is 64 hexadecimal characters.";return;}
 box.textContent="Asking the Fabric peer for the block...";
 try {
  const r=await api("/admin/fabric/tx/"+id), t=r.transaction||{};
  box.textContent=[
   "Source: Hyperledger Fabric peer (not simulated)",
   "Transaction ID: "+r.transaction_id,
   "Channel: "+r.channel+"   Block: #"+r.block_number+"   Position in block: "+t.index+" of "+r.transactions_in_block,
   "Validation: "+(t.validation||"unknown")+(t.validation==="VALID"?"  (committed to the ledger)":"  (NOT applied to world state)"),
   "Block header hash (recomputed): "+r.block_header_hash,
   "Previous block hash: "+r.block_previous_hash,
   "Hash chain check: "+(r.hash_chain_verified?"PASSED":"FAILED")+" - "+r.hash_chain_rule,
   "Chain height: "+r.chain_height
  ].join("\n");
 } catch(e){ box.textContent="PROOF UNAVAILABLE\n"+e.message; }
}
$("proofGo").addEventListener("click",()=>proveTx(($("proofTx").value||"").trim()));
$("eventRows").addEventListener("click",e=>{const b=e.target.closest("[data-prove]");if(b)proveTx(b.dataset.prove);});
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
   body:JSON.stringify({patient_id,record_id,from_hospital:($("accessFrom")&&$("accessFrom").value)||"Hospital B"})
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
 form.append("from_hospital", ($("ipfsFrom")&&$("ipfsFrom").value)||"Hospital A");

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

/* Real hospital authorization + IPFS binary retrieval (any hospital) */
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
  (($("ipfsDownloadFrom")&&$("ipfsDownloadFrom").value)||"Hospital B") + " is requesting access...\n" +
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
     record_id: record,
     from_hospital: ($("ipfsDownloadFrom")&&$("ipfsDownloadFrom").value)||"Hospital B"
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
   "Hospital: " + ((($("ipfsDownloadFrom")&&$("ipfsDownloadFrom").value)||"Hospital B").replace(/\s+/g,"")+"MSP") + "\n" +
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

(() => {
const $ = id => document.getElementById(id);
const setText = (id, v) => { const el=$(id); if(el) el.textContent = v ?? "—"; };
async function renderOnchain() {
  const box=$("onchainBox"); if(!box) return;
  try {
    const list=await (await fetch("/ledger/onchain/anchors",{cache:"no-store"})).json();
    box.textContent="";
    setText("onchainTag", list.length ? list.length+" anchor(s)" : "none yet");
    if(!list.length){ box.className="empty"; box.textContent="No anchor yet. Run foundry-ledger/scripts/anchor.sh with BACKEND_TOKEN set."; return; }
    box.className="";
    list.slice(0,5).forEach(a=>{
      const d=document.createElement("div"); d.className="notice";
      d.textContent=`${a.network} (chain ${a.chain_id}) · ${a.blocks} ledger blocks · root ${String(a.root).slice(0,12)}… · tx ${String(a.tx_hash).slice(0,12)}… · chain block ${a.block_number} · `;
      if(a.explorer_url && /^https:\/\/[a-z.]*etherscan\.io\//.test(a.explorer_url)){ const l=document.createElement("a"); l.href=a.explorer_url; l.target="_blank"; l.rel="noopener noreferrer"; l.textContent="Etherscan"; d.appendChild(l); }
      else d.appendChild(document.createTextNode("local chain"));
      box.appendChild(d);
    });
  } catch(e){ setText("onchainTag","unavailable"); box.className="empty"; box.textContent="Could not load anchors: "+e.message; }
}
async function verifyOnchain() {
  try {
    const m=await (await fetch("/ledger/merkle",{cache:"no-store"})).json(); const v=await (await fetch("/ledger/onchain/verify/"+Math.max(0,m.blocks-1),{cache:"no-store"})).json(); if(v.detail) throw new Error(v.detail);
    setText("onchainNote", v.anchored ? (v.verified_on_chain ? "VERIFIED by the smart contract: latest block is inside an anchored root." : "Root found but the proof did not verify.") : "Latest ledger state is NOT anchored yet. Anchor again.");
  } catch(e){ setText("onchainNote","On-chain check unavailable: "+e.message); }
}
$("onchainVerify")?.addEventListener("click",verifyOnchain); renderOnchain();
})();

/* Hospital-to-hospital transfer panel */
(() => {
const $ = id => document.getElementById(id);
const E = v => String(v == null ? "—" : v).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let rows = [], letters = [];
function fill(sel, vals, cur) { if (!sel) return; sel.replaceChildren(); vals.forEach(v => { const o = document.createElement("option"); o.value = v; o.textContent = "Hospital " + v; sel.appendChild(o); }); if (cur && vals.includes(cur)) sel.value = cur; }
function hospLetters() { const s = $("accessFrom"); return s ? [...s.options].map(o => o.value.replace("Hospital ", "")) : ["A", "B"]; }
async function load() {
  if (!window.fabApi || !$("dsRow")) return;
  try {
    const r = await window.fabApi("/fabric/dataset/records?limit=15&q=" + encodeURIComponent($("dsSearch").value || ""));
    rows = r.records; letters = hospLetters();
    $("dsCount").textContent = r.total.toLocaleString() + " MATCHING";
    $("dsBody").innerHTML = rows.map(x => `<tr><td>${E(x.row)}</td><td>${E(x.Name)}</td><td>${E(x.Age)}/${E(x.Gender)}</td><td>${E(x["Medical Condition"])}</td><td>${E(x.Hospital)}</td><td>${E(x.home_hospital)}</td></tr>`).join("");
    const cur = $("dsRow").value; $("dsRow").replaceChildren();
    rows.forEach(x => { const o = document.createElement("option"); o.value = x.row; o.textContent = "#" + x.row + " " + x.Name + " (home Hospital " + x.home_hospital + ")"; $("dsRow").appendChild(o); });
    if (cur) $("dsRow").value = cur;
    fill($("dsFrom"), letters, $("dsFrom").value); fill($("dsTo"), letters, $("dsTo").value || letters[1]);
    if (!$("dsTo").value) $("dsTo").value = letters[Math.min(1, letters.length - 1)];
  } catch (e) { $("dsInfo").textContent = "Records unavailable: " + e.message; }
}
function line(r) { return `<tr><td>${E(r.at ? new Date(r.at).toLocaleString() : "—")}</td><td>${E(r.from_hospital)} → ${E(r.to_hospital)}</td><td>${E(r.fabric_authorization)}</td><td>${E(r.integrity)}</td><td>${r.audit_verified ? "yes" : "no"}</td><td>${r.data_matches_row ? "<b class=good>MATCH</b>" : "<b class=bad>DIFFERENT</b>"}</td></tr>`; }
async function one(row, from, to) { return window.fabApi("/fabric/dataset/transfer", { method: "POST", body: JSON.stringify({ row: Number(row), from_hospital: from, to_hospital: to }) }); }
$("dsTransfer")?.addEventListener("click", async () => {
  const out = $("dsResult"); out.innerHTML = "Running through Hyperledger Fabric…";
  try {
    const from = $("dsFrom").value, to = $("dsTo").value;
    if (from === to) { out.textContent = "Pick two different hospitals."; return; }
    const r = await one($("dsRow").value, from, to);
    out.innerHTML = `<table><tr><th>Date and time</th><th>Transfer</th><th>Fabric consent</th><th>Integrity</th><th>Audit on ledger</th><th>Received data vs original</th></tr>${line(r)}</table>` +
      `<pre class="mono" style="white-space:pre-wrap;overflow-wrap:anywhere">${E(JSON.stringify(r.received_preview, null, 2))}</pre>`;
  } catch (e) { out.textContent = "Error: " + e.message; }
});
$("dsSearchBtn")?.addEventListener("click", load);
$("dsSearch")?.addEventListener("keydown", e => { if (e.key === "Enter") load(); });
$("dsSweep")?.addEventListener("click", async () => {
  const out = $("dsResult"); const L = hospLetters(); const row = $("dsRow").value; let html = "", ok = 0, n = 0, total = L.length * (L.length - 1);
  out.innerHTML = "";
  for (const a of L) for (const b of L) {
    if (a === b) continue;
    n++; out.innerHTML = `Pair ${n} of ${total}: Hospital ${a} → Hospital ${b}…<table><tr><th>Date and time</th><th>Transfer</th><th>Fabric consent</th><th>Integrity</th><th>Audit on ledger</th><th>Received data vs original</th></tr>${html}</table>`;
    try { const r = await one(row, a, b); if (r.success) ok++; html += line(r); } catch (e) { html += `<tr><td>${E(new Date().toLocaleString())}</td><td>${E(a)} → ${E(b)}</td><td colspan=4>${E(e.message)}</td></tr>`; }
  }
  out.innerHTML = `<b>${ok} of ${total} transfers verified</b> (every ordered hospital pair)<table><tr><th>Date and time</th><th>Transfer</th><th>Fabric consent</th><th>Integrity</th><th>Audit on ledger</th><th>Received data vs original</th></tr>${html}</table>`;
});
document.querySelector('[data-page="storage"]')?.addEventListener("click", () => setTimeout(load, 300));
})();
