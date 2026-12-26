"use strict";
const K=new Uint32Array([0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2]);
function sha256(bytes){
  const l=bytes.length,n=((l+9+63)>>6)<<6,m=new Uint8Array(n);m.set(bytes);m[l]=0x80;
  const dv=new DataView(m.buffer);dv.setUint32(n-4,(l*8)>>>0);dv.setUint32(n-8,Math.floor(l*8/4294967296));
  let h0=0x6a09e667,h1=0xbb67ae85,h2=0x3c6ef372,h3=0xa54ff53a,h4=0x510e527f,h5=0x9b05688c,h6=0x1f83d9ab,h7=0x5be0cd19;const w=new Uint32Array(64);
  for(let i=0;i<n;i+=64){
    for(let t=0;t<16;t++)w[t]=dv.getUint32(i+t*4);
    for(let t=16;t<64;t++){const a=w[t-15],b=w[t-2];const s0=((a>>>7)|(a<<25))^((a>>>18)|(a<<14))^(a>>>3);const s1=((b>>>17)|(b<<15))^((b>>>19)|(b<<13))^(b>>>10);w[t]=(w[t-16]+s0+w[t-7]+s1)>>>0}
    let a=h0,b=h1,c=h2,d=h3,e=h4,f=h5,g=h6,h=h7;
    for(let t=0;t<64;t++){const S1=((e>>>6)|(e<<26))^((e>>>11)|(e<<21))^((e>>>25)|(e<<7));const ch=(e&f)^(~e&g);const t1=(h+S1+ch+K[t]+w[t])>>>0;const S0=((a>>>2)|(a<<30))^((a>>>13)|(a<<19))^((a>>>22)|(a<<10));const mj=(a&b)^(a&c)^(b&c);const t2=(S0+mj)>>>0;h=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0}
    h0=(h0+a)>>>0;h1=(h1+b)>>>0;h2=(h2+c)>>>0;h3=(h3+d)>>>0;h4=(h4+e)>>>0;h5=(h5+f)>>>0;h6=(h6+g)>>>0;h7=(h7+h)>>>0}
  const out=new Uint8Array(32),o=new DataView(out.buffer);[h0,h1,h2,h3,h4,h5,h6,h7].forEach((x,i)=>o.setUint32(i*4,x));return out}
const enc=new TextEncoder();
const hex=b=>[...b].map(x=>x.toString(16).padStart(2,"0")).join("");
const unhex=h=>Uint8Array.from(h.match(/../g).map(x=>parseInt(x,16)));
const sha256hex=s=>hex(sha256(enc.encode(s)));


// ---------- block hashing, same recipe as backend/blockchain.py ----------
function pyJSON(v){ // sorted keys, ", " and ": " separators like Python json.dumps(sort_keys=True)
  if(v===null||typeof v!=="object")return JSON.stringify(v);
  if(Array.isArray(v))return "["+v.map(pyJSON).join(", ")+"]";
  return "{"+Object.keys(v).sort().map(k=>JSON.stringify(k)+": "+pyJSON(v[k])).join(", ")+"}"}
const blockHash=b=>sha256hex(pyJSON({index:b.index,timestamp:b.timestamp,patient_record:b.rec,previous_hash:b.prev,nonce:b.nonce}));
const DIFF=2, ZEROS="0".repeat(DIFF);

// ---------- Merkle tree, same recipe as backend/ledger_proof.py ----------
const cat=(...a)=>{const o=new Uint8Array(a.reduce((s,x)=>s+x.length,0));let p=0;a.forEach(x=>{o.set(x,p);p+=x.length});return o};
const leaf=h=>sha256(cat(Uint8Array.of(0),unhex(h)));
const node=(l,r)=>sha256(cat(Uint8Array.of(1),l,r));
function levels(hashes){let lv=hashes.map(leaf);const all=[lv];while(lv.length>1){const nx=[];for(let i=0;i<lv.length;i+=2)nx.push(i+1<lv.length?node(lv[i],lv[i+1]):lv[i]);lv=nx;all.push(lv)}return all}
function proofFor(all,idx){const path=[];let i=idx;for(const lv of all.slice(0,-1)){const s=i^1;if(s<lv.length)path.push({hash:hex(lv[s]),side:s<i?"left":"right"});i>>=1}return path}
function verifySteps(blockHashHex,path,root){let cur=leaf(blockHashHex);const steps=[{label:"leaf = SHA256(0x00 + block hash)",val:hex(cur)}];
  for(const s of path){const sib=unhex(s.hash);cur=s.side==="left"?node(sib,cur):node(cur,sib);steps.push({label:"combine with "+s.side+" sibling "+s.hash.slice(0,8)+"…",val:hex(cur)})}
  return {steps,ok:hex(cur)===root,computed:hex(cur)}}
const short=(h,n=10)=>h.slice(0,n)+"…";


// ================= live monitor =================
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const CAT={CONSENT:["CONSENT_GRANTED","CONSENT_REVOKED","CONSENT_EXPIRED"],ACCESS:["ACCESS_GRANTED"],DENIED:["ACCESS_DENIED"],EMERGENCY:["EMERGENCY_ACCESS","EMERGENCY_ACCESS_GRANTED"],
 DATA:["LAB_RESULT_ADDED","PRESCRIPTION_CREATED","PRESCRIPTION_DISPENSED","DOCUMENT_ADDED","CLAIM_SUBMITTED"],ALERT:["DATA_INTEGRITY_FAILED","DOCUMENT_INTEGRITY_FAILED","REFRESH_TOKEN_REUSE_DETECTED"]};
function catOf(ev){for(const k in CAT)if(CAT[k].includes(ev))return k;if(/^CLAIM_|^PRESCRIPTION_|^LAB_|^DOCUMENT_/.test(ev))return"DATA";if(/EMERGENCY/.test(ev))return"EMERGENCY";if(/CONSENT/.test(ev))return"CONSENT";if(/TRAVEL/.test(ev))return"TRAVEL";return"OTHER"}
let base=(location.protocol.startsWith("http")?location.origin:"http://127.0.0.1:8000"),seen=new Set(),rows=[],filter="ALL",paused=false,first=true,root=null,sel=null,timer=null;
let refreshing=null;
const j=async (p,retried=false)=>{
  const token=sessionStorage.getItem("hb_token");
  const headers=token?{Authorization:"Bearer "+token}:{};
  const r=await fetch(base+p,{headers,credentials:"same-origin"});
  if(r.status===401 && !retried && sessionStorage.getItem("hb_refresh")){
    if(!refreshing){
      refreshing=fetch(base+"/auth/refresh",{
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({refresh_token:sessionStorage.getItem("hb_refresh")})
      }).then(async res=>{
        if(!res.ok)throw new Error("Session refresh failed");
        const data=await res.json();
        sessionStorage.setItem("hb_token",data.access_token);
        sessionStorage.setItem("hb_refresh",data.refresh_token);
        sessionStorage.setItem("hb_rexp",String(Date.now()+data.refresh_expires_in*1000));
      }).finally(()=>{refreshing=null;});
    }
    await refreshing;
    return j(p,true);
  }
  if(!r.ok)throw new Error(p+" "+r.status);
  return r.json();
};
const hhmmss=t=>new Date(t*1000).toISOString().replace("T"," ").slice(0,19);
const ago=t=>{const s=Math.max(0,Math.round(Date.now()/1000-t));return s<60?s+"s ago":s<3600?Math.round(s/60)+" min ago":Math.round(s/3600)+" h ago"};
const hs=(h)=>`<span class="zero">${h.slice(0,2)}</span>${h.slice(2,12)}…`;

async function tick(){
  if(paused)return;
  try{
    const [st,stats,blocks,mk]=await Promise.all([j("/ledger/status"),j("/ledger/stats"),j("/ledger/blocks?limit=60"),j("/ledger/merkle")]);
    root=mk.root;
    $("conn").className="dot on";$("connt").textContent="live";
    $("t-blocks").textContent=st.blocks;
    $("t-valid").textContent=st.valid?"Intact":"BROKEN";$("t-valid").className=st.valid?"good":"bad";
    $("t-sig").textContent=st.signatures?`${st.signatures.signed} signed`+(st.signatures.bad?`, ${st.signatures.bad} BAD`:""):"-";
    $("t-rate").textContent=stats.blocks_last_minute+" / min";
    $("t-root").textContent=mk.root.slice(0,16)+"…";$("t-root").title=mk.root;
    $("t-last").textContent=stats.last_timestamp?ago(stats.last_timestamp):"-";
    $("t-since").textContent=stats.first_timestamp?new Date(stats.first_timestamp*1000).toISOString().slice(0,10):"-";
    $("alert").innerHTML=st.valid?"":`<div class="msg bad">${esc(st.message)}</div>`;
    // new rows
    const fresh=[];for(const b of blocks){if(!seen.has(b.index)){seen.add(b.index);fresh.push(b.index)}}
    rows=blocks;renderFeed(first?[]:fresh);first=false;
    renderCounts(stats);
  }catch(e){$("conn").className="dot off";$("connt").textContent="server not reachable: "+e.message}
}
function renderFeed(fresh){
  const list=rows.filter(b=>filter==="ALL"||catOf(b.event)===filter);
  $("feed").innerHTML=list.map(b=>{const c=catOf(b.event);return `<tr class="r ${fresh.includes(b.index)?"new":""} ${sel===b.index?"sel":""}" data-i="${b.index}"><td class="mono">${b.index}</td><td class="mono">${hhmmss(b.timestamp)}<div class="hint">${ago(b.timestamp)}</div></td><td><span class="ev c-${c}">${esc(b.event.replace(/_/g," "))}</span></td><td class="mono">${hs(b.hash)}</td><td class="mono hide-s">${b.previous_hash.slice(0,10)}…</td></tr>`}).join("")||`<tr><td colspan="5" class="hint">No events yet.</td></tr>`;
  document.querySelectorAll("#feed tr.r").forEach(tr=>tr.onclick=()=>openBlock(+tr.dataset.i));
}
function renderCounts(stats){
  const max=Math.max(1,...Object.values(stats.by_event));
  $("counts").innerHTML=Object.entries(stats.by_event).slice(0,10).map(([k,v])=>`<div class="bar"><span>${esc(k.replace(/_/g," "))}</span><i class="c-${catOf(k)}" style="width:${Math.max(4,v/max*100)}%"></i><b>${v}</b></div>`).join("");
  const sig=stats.security_signals,keys=Object.keys(sig);
  $("signals").innerHTML=keys.length?keys.map(k=>`<div class="sig ${/INTEGRITY|REUSE/.test(k)?"red":""}"><b>${sig[k]}</b> ${esc(k.replace(/_/g," ").toLowerCase())}</div>`).join(""):'<div class="hint">No security signals yet.</div>';
}
document.querySelectorAll(".chip").forEach(c=>c.onclick=()=>{filter=c.dataset.f;document.querySelectorAll(".chip").forEach(x=>x.classList.toggle("on",x===c));renderFeed([])});
$("pause").onclick=()=>{paused=!paused;$("pause").textContent=paused?"Resume live feed":"Pause live feed";if(!paused)tick()};
$("big").onclick=()=>document.body.classList.toggle("big");

async function ed25519Verify(pub,sigB64,msg){ // WebCrypto Ed25519 (modern Chrome/Edge/Safari); returns null if unsupported
  try{const raw=Uint8Array.from(atob(pub.replace(/-/g,"+").replace(/_/g,"/")),c=>c.charCodeAt(0)),sig=Uint8Array.from(atob(sigB64.replace(/-/g,"+").replace(/_/g,"/")),c=>c.charCodeAt(0));
    const key=await crypto.subtle.importKey("raw",raw,{name:"Ed25519"},false,["verify"]);return await crypto.subtle.verify({name:"Ed25519"},key,sig,enc.encode(msg))}catch(e){return null}}

async function openBlock(i){
  sel=i;renderFeed([]);const box=$("detail");box.hidden=false;box.innerHTML='<p class="hint">Loading block '+i+'…</p>';
  try{
    const [d,pr,prev]=await Promise.all([j("/ledger/block/"+i),j("/ledger/proof/"+i),i>0?j("/ledger/block/"+(i-1)):null]);
    const v=verifySteps(pr.block_hash,pr.path,pr.root);
    const linkOk=prev?d.previous_hash===prev.hash:d.previous_hash==="0";
    const zeroOk=i===0||d.hash.startsWith("00");
    let sigTxt="not signed";let sigCls="warn";
    if(d.signature&&d.signature.signature){const w=await ed25519Verify(d.signature.public_key,d.signature.signature,d.signature.message);
      sigTxt=(w===null?`server verified: ${d.signature.valid?"valid":"INVALID"} (this browser has no Ed25519 support)`:`verified in this browser: ${w?"VALID":"INVALID"}; server: ${d.signature.valid?"valid":"invalid"}`);sigCls=(w===null?d.signature.valid:w)?"ok":"bad"}
    const fields=Object.entries(d.fields).map(([k,v])=>`<tr><td>${esc(k)}</td><td class="mono">${esc(v)}</td></tr>`).join("");
    box.innerHTML=`<h3>Block ${d.index} · ${esc(d.event.replace(/_/g," "))} <button class="ghost" id="closeD">Close</button></h3>
     <div class="grid2"><div><table><tbody><tr><td>Time (UTC)</td><td class="mono">${new Date(d.timestamp*1000).toISOString()}</td></tr><tr><td>Nonce</td><td class="mono">${d.nonce}</td></tr>
      <tr><td>Hash</td><td class="mono">${d.hash}</td></tr><tr><td>Previous hash</td><td class="mono">${esc(d.previous_hash)}</td></tr>${fields}
      <tr><td>Stored on chain</td><td class="hint">${d.field_names.length?esc(d.field_names.join(", ")):"nothing else"} (ids only; no names or medical data)</td></tr></tbody></table></div>
     <div><div class="msg ${linkOk?"ok":"bad"}">Link: previous_hash ${linkOk?"equals":"DIFFERS from"} the hash of block ${i-1}</div>
      <div class="msg ${zeroOk?"ok":"bad"}">Proof of work: hash starts with 00 → ${zeroOk?"yes":"NO"}</div>
      <div class="msg ${sigCls}">Ed25519 signature: ${esc(sigTxt)}</div>
      <div class="msg ${v.ok?"ok":"bad"}">Merkle proof (${pr.path.length} sibling hashes, recomputed in this browser): ${v.ok?"VALID":"INVALID"}</div></div></div>
     <h4>Merkle path to the root</h4><div class="path">${v.steps.map((s,k)=>`<div class="pn ${k===v.steps.length-1?"root":""}"><b>${k===0?"leaf":k===v.steps.length-1?"ROOT":"level "+k}</b><span class="mono">${s.val.slice(0,14)}…</span><small>${k===0?"SHA256(0x00 + block hash)":esc(s.label)}</small></div>${k<v.steps.length-1?'<span class="ar">→</span>':""}`).join("")}</div>
     <p class="hint">Ledger root: <span class="mono">${pr.root}</span> · computed: <span class="mono">${v.computed}</span></p>`;
    $("closeD").onclick=()=>{box.hidden=true;sel=null;renderFeed([])};box.scrollIntoView({behavior:"smooth",block:"nearest"});
  }catch(e){box.innerHTML='<div class="msg warn">'+esc(e.message)+'</div>'}
}
$("verifyAll").onclick=async()=>{
  const out=$("vall");out.innerHTML='<span class="hint">Checking…</span>';
  try{const bl=(await j("/ledger/blocks?limit=500")).slice().reverse();let bad=null,zeros=0;
    for(let k=0;k<bl.length;k++){if(bl[k].index!==0&&!bl[k].hash.startsWith("00"))bad=bad??("block "+bl[k].index+" lacks proof-of-work zeros");else zeros++;
      if(k>0&&bl[k].previous_hash!==bl[k-1].hash)bad=bad??("link broken at block "+bl[k].index)}
    out.innerHTML=bad?`<div class="msg bad">${esc(bad)}</div>`:`<div class="msg ok">${bl.length} most recent blocks: every link and every proof-of-work check passed in this browser.</div>`}catch(e){out.innerHTML='<div class="msg warn">'+esc(e.message)+'</div>'}};
if(location.search.includes("big"))document.body.classList.add("big");
tick();timer=setInterval(tick,2000);
