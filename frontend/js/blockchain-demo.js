"use strict";
// ---------- SHA-256 (works on http and file pages, no libraries) ----------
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
console.assert(sha256hex("abc")==="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad","SHA-256 self-test failed");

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

// ---------- state ----------
let chain=[],checkpoint=null,mining=false,corrupted=false,sel=1;
const $=id=>document.getElementById(id);
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function genesisBlock(){const b={index:0,timestamp:Date.now()/1000,rec:{info:"Genesis Block - Healthcare Blockchain",type:"GENESIS"},prev:"0",nonce:0};let n=0;do{b.nonce=n++;b.hash=blockHash(b)}while(!b.hash.startsWith(ZEROS));b.stored=b.hash;return b}
function mineSync(b){b.nonce=0;do{b.hash=blockHash(b);if(b.hash.startsWith(ZEROS))break;b.nonce++}while(true);b.stored=b.hash}
async function mineAnimated(b,card){
  mining=true;let n=0;b.nonce=0;
  await new Promise(res=>{(function step(){for(let i=0;i<12;i++){b.nonce=n++;b.hash=blockHash(b);if(b.hash.startsWith(ZEROS)){res();return}}
    if(card){card.querySelector(".nn").textContent=b.nonce;card.querySelector(".hh").textContent=b.hash}requestAnimationFrame(step)})()});
  b.stored=b.hash;b.pending=false;mining=false}

// validity: same rules as HealthcareBlockchain.is_chain_valid
function validate(){const st=chain.map(()=>({bad:false,why:""}));
  for(let i=0;i<chain.length;i++){const c=chain[i];if(c.pending)continue;const calc=blockHash(c);
    if(c.stored!==calc){st[i]={bad:true,why:"content no longer matches its stored hash"};continue}
    if(i>0&&c.prev!==chain[i-1].stored){st[i]={bad:true,why:"previous_hash does not match block "+(i-1)};continue}
    if(!c.stored.startsWith(ZEROS)){st[i]={bad:true,why:"hash lacks the proof-of-work zeros"}}}
  return st}

function render(){
  const st=validate();
  $("chain").innerHTML=chain.map((b,i)=>{const s=st[i];const h=b.stored;
    return `<div class="blk ${s.bad?"bad":"ok"}" data-i="${i}"><b>Block ${b.index}</b> <span class="tag ${s.bad?"t-bad":"t-ok"}">${b.pending?"mining":s.bad?"BROKEN":"valid"}</span>
    <div><b>${esc(b.rec.type)}</b>${b.rec.patient_id!==undefined?`<br>patient ${b.rec.patient_id}, doctor ${b.rec.doctor_id}`:""}</div>
    <div class="hint">previous</div><div class="mono">${esc(short(b.prev,12))}</div>
    <div class="hint">nonce <span class="mono">${b.nonce}</span></div>
    <div class="hint">hash</div><div class="mono"><span class="zero">${esc(h.slice(0,DIFF))}</span>${esc(h.slice(DIFF,16))}…</div>
    ${s.bad?`<div style="color:var(--bad);font-size:.78rem;margin-top:4px">${esc(s.why)}</div>`:""}
    ${i>0?`<div class="row" style="margin:6px 0 0"><button class="ghost tmp" data-i="${i}">Tamper</button></div>`:""}</div>${i<chain.length-1?'<div class="arrow">→</div>':""}`}).join("");
  const firstBad=st.findIndex(x=>x.bad);
  $("verdict").innerHTML=firstBad<0?`<div class="msg ok">Chain is intact: every block matches its hash and links to the one before. No tampering detected.</div>`
    :`<div class="msg bad">Tampering detected at block ${firstBad}: ${esc(st[firstBad].why)}. The attacker cannot simply fix this block's hash: the next block stores the old hash, so they would have to re-mine every later block too.</div>`;
  document.querySelectorAll(".tmp").forEach(btn=>btn.onclick=()=>tamper(+btn.dataset.i));
  renderMerkle();renderCheckpoint();}

function tamper(i){const b=chain[i];const order=["ACCESS_ALLOWED","CONSENT_REVOKED","ACCESS_DENIED"];const cur=order.indexOf(b.rec.type);b.rec={...b.rec,type:order[(cur+1)%order.length]};render()}

async function addBlock(rec){if(mining)return;
  const last=chain[chain.length-1];const b={index:chain.length,timestamp:Date.now()/1000,rec,prev:last.stored,nonce:0,pending:true};b.hash=b.stored=blockHash(b);
  chain.push(b);const st=validate();render();const card=document.querySelector(`.blk[data-i="${b.index}"]`);if(card){card.className="blk mining";card.insertAdjacentHTML("beforeend",`<div class="hint">mining… nonce <span class="nn mono">0</span></div><div class="mono hh"></div>`)}
  await mineAnimated(b,card);render();card&&card.scrollIntoView&&$("chain").scrollTo({left:1e6,behavior:"smooth"})}

const EVS=["CONSENT_GRANTED","RECORD_ACCESSED","ACCESS_DENIED","EMERGENCY_ACCESS","CONSENT_REVOKED"];
$("add").onclick=()=>addBlock({type:$("ev").value,patient_id:+$("pid").value,doctor_id:+$("did").value});
$("add5").onclick=async()=>{for(let i=0;i<5;i++)await addBlock({type:EVS[Math.floor(Math.random()*EVS.length)],patient_id:100+Math.floor(Math.random()*9),doctor_id:1+Math.floor(Math.random()*9)})};
$("reset").onclick=()=>{init()};
$("ckpt").onclick=()=>{const hs=chain.map(b=>b.stored);const all=levels(hs);checkpoint={height:chain.length,head:hs[hs.length-1],root:hex(all[all.length-1][0])};renderCheckpoint()};
$("remine").onclick=()=>{let fix=false;for(let i=1;i<chain.length;i++){const c=chain[i];c.prev=chain[i-1].stored;
    if(fix||blockHash(c)!==c.stored){mineSync(c);fix=true}}render()};
function renderCheckpoint(){
  if(!checkpoint){$("ckmsg").className="hint";return}
  const hs=chain.map(b=>b.stored).slice(0,checkpoint.height);let match=false;
  if(hs.length===checkpoint.height){const all=levels(hs);match=hex(all[all.length-1][0])===checkpoint.root}
  $("ckmsg").className="msg "+(match?"ok":"bad");
  $("ckmsg").innerHTML=`Checkpoint saved at height ${checkpoint.height}, root <span class="mono">${checkpoint.root.slice(0,16)}…</span><br>`+
   (match?"Current ledger still matches the checkpoint."
    :"<b>Rewrite detected.</b> Even if the chain looks valid again, the first "+checkpoint.height+" blocks no longer produce the Merkle root saved earlier. The attacker would have to change every copy of that checkpoint too.")}

function renderMerkle(){
  const done=chain.filter(b=>!b.pending);const hs=done.map(b=>b.stored);const all=levels(hs);const root=hex(all[all.length-1][0]);
  const pick=$("pick");if(pick.options.length!==done.length){pick.innerHTML=done.map((b,i)=>`<option value="${i}">Block ${i} (${esc(b.rec.type)})</option>`).join("");pick.value=String(Math.min(sel,done.length-1))}
  sel=+pick.value;const path=proofFor(all,sel);
  // tree picture
  const onPath=all.map(()=>new Set()),sibs=all.map(()=>new Set());let i=sel;for(let l=0;l<all.length;l++){onPath[l].add(i);if(l<all.length-1){const s=i^1;if(s<all[l].length)sibs[l].add(s)}i>>=1}
  $("tree").innerHTML=all.map((lv,l)=>`<div class="lvl">${lv.map((h,k)=>`<div class="nd ${onPath[l].has(k)?"path":sibs[l].has(k)?"sib":""} ${l===all.length-1?"root":""}">${l===all.length-1?"ROOT ":""}${hex(h).slice(0,8)}</div>`).join("")}</div>`).join("");
  let shown=path.map(p=>({...p}));if(corrupted&&shown.length){const h=shown[0].hash;shown[0].hash=(h[0]==="0"?"1":"0")+h.slice(1)}
  const v=verifySteps(hs[sel],shown,root);
  $("proof").innerHTML=`<h3>Verifier's view for block ${sel}</h3><p class="hint">The verifier receives only: the block hash, ${shown.length} sibling hashes (yellow) and the root. Nothing about other blocks.</p>
   <table><thead><tr><th>Step</th><th>Computation</th><th>Result</th></tr></thead><tbody>${v.steps.map((s,k)=>`<tr><td>${k}</td><td>${esc(s.label)}</td><td class="mono">${s.val.slice(0,20)}…</td></tr>`).join("")}</tbody></table>
   <div class="msg ${v.ok?"ok":"bad"}">Computed root <span class="mono">${v.computed.slice(0,16)}…</span> ${v.ok?"=":"≠"} ledger root <span class="mono">${root.slice(0,16)}…</span> → proof ${v.ok?"VALID":"INVALID"}</div>`}
$("pick").onchange=()=>{corrupted=false;sel=+$("pick").value;renderMerkle()};
$("corrupt").onclick=()=>{corrupted=!corrupted;$("corrupt").textContent=corrupted?"Restore the proof":"Corrupt the proof";renderMerkle()};

function init(){chain=[genesisBlock()];checkpoint=null;corrupted=false;$("corrupt").textContent="Corrupt the proof";$("pick").innerHTML="";
  const seed=[{type:"CONSENT_GRANTED",patient_id:101,doctor_id:7},{type:"RECORD_ACCESSED",patient_id:101,doctor_id:7},{type:"ACCESS_DENIED",patient_id:102,doctor_id:9}];
  seed.forEach(r=>{const b={index:chain.length,timestamp:Date.now()/1000,rec:r,prev:chain[chain.length-1].stored,nonce:0};mineSync(b);chain.push(b)});sel=2;render();$("pick").value="2";renderMerkle();$("ckmsg").className="hint";$("ckmsg").textContent="No checkpoint saved yet. Add a few events, press \"Save checkpoint\", then tamper and re-mine."}

// ---------- real ledger ----------
$("srv").value=(location.protocol.startsWith("http")?location.origin:"http://127.0.0.1:8000");
$("load").onclick=async()=>{
  const base=$("srv").value.replace(/\/$/,"");const out=$("live");out.innerHTML='<p class="hint">Loading…</p>';
  try{
    const j=async p=>{const r=await fetch(base+p);if(!r.ok)throw new Error(p+" returned "+r.status);return r.json()};
    const [status,blocks,mk,key]=await Promise.all([j("/ledger/status"),j("/ledger/blocks?limit=20"),j("/ledger/merkle"),j("/ledger/public-key")]);
    // chain links inside the loaded window (blocks come newest first)
    let linkOk=true,zeroOk=true,firstBad=null;for(let i=0;i<blocks.length;i++){if(!blocks[i].hash.startsWith(ZEROS)&&blocks[i].index!==0){zeroOk=false}
      if(i+1<blocks.length&&blocks[i].previous_hash!==blocks[i+1].hash){linkOk=false;firstBad=firstBad??blocks[i].index}}
    const idx=blocks.length?blocks[Math.min(2,blocks.length-1)].index:0;
    const pr=await j("/ledger/proof/"+idx);const v=verifySteps(pr.block_hash,pr.path,mk.root);
    const sv=await fetch(base+"/ledger/verify-proof",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({block_hash:pr.block_hash,root:pr.root,path:pr.path})}).then(r=>r.json());
    out.innerHTML=`<div class="msg ${status.valid?"ok":"bad"}"><b>Server says:</b> ${esc(status.message)} (${status.blocks} blocks)</div>
     <div class="msg ${linkOk&&zeroOk?"ok":"bad"}"><b>Browser check of the last ${blocks.length} blocks:</b> ${linkOk?"every previous_hash equals the hash of the block before":"link broken at block "+firstBad}; ${zeroOk?"all hashes show the proof-of-work zeros":"a hash is missing its zeros"}.</div>
     <div class="msg ${v.ok?"ok":"bad"}"><b>Merkle proof for real block ${pr.index}:</b> ${pr.path.length} sibling hashes recombined in this browser give <span class="mono">${v.computed.slice(0,16)}…</span>, ledger root <span class="mono">${mk.root.slice(0,16)}…</span> → ${v.ok?"VALID":"INVALID"}. Server's own check also says ${sv.valid?"valid":"invalid"}.</div>
     <p class="hint">Block signatures: ${status.signatures?`${status.signatures.signed} signed, ${status.signatures.bad} bad`:"not reported"}. Signing key (${esc(key.algorithm)}) id <span class="mono">${esc(key.key_id)}</span>. Public key <span class="mono">${esc(key.public_key)}</span></p>
     <table><thead><tr><th>#</th><th>Event</th><th>Hash</th><th>Previous</th></tr></thead><tbody>${blocks.map(b=>`<tr><td>${b.index}</td><td>${esc(b.event)}</td><td class="mono"><span class="zero">${b.hash.slice(0,2)}</span>${b.hash.slice(2,14)}…</td><td class="mono">${b.previous_hash.slice(0,12)}…</td></tr>`).join("")}</tbody></table>`;
  }catch(e){out.innerHTML=`<div class="msg warn">Could not read the ledger: ${esc(e.message)}. Start the server, and open this page from it (<span class="mono">/app/blockchain-demo.html</span>). If the page is opened from a file, the server needs CORS_ORIGINS set to allow it.</div>`}};
init();
