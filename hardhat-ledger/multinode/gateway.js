// Sequencer + HTTP gateway for several replicated Hardhat nodes.
//
// WHAT THIS IS (honest): every event is signed ONCE, then the identical signed transaction is applied to every node with the
// identical block timestamp. Because the nodes run the same deterministic EVM from the same genesis, they must produce the
// same block hash. The gateway compares the hashes after every block. A node that disagrees is reported as DIVERGED.
// WHAT IT IS NOT: a Byzantine-fault-tolerant consensus protocol. The sequencer is a single point of control (it decides the
// order). Hardhat itself has no consensus; real multi-organisation consensus is the Fabric part of this project.
//
// API (127.0.0.1 only; set HH_GATEWAY_KEY to require header X-Gateway-Key):
//   GET /status   GET /blocks?limit=20   POST /event {event_type, patient_id?, data?}   POST /setup   POST /resync
const http = require("http"), fs = require("fs"), path = require("path");
const { ethers } = require("ethers");
const ROOT = path.join(__dirname, ".."), OUT = path.join(ROOT, "out"); fs.mkdirSync(OUT, { recursive: true });
const PORT = parseInt(process.env.HH_GATEWAY_PORT || "8600", 10);
const BASE = parseInt(process.env.HH_BASE_PORT || "8545", 10), COUNT = parseInt(process.env.HH_NODE_COUNT || "3", 10);
const URLS = (process.env.HH_NODES ? process.env.HH_NODES.split(",") : Array.from({ length: COUNT }, (_, i) => `http://127.0.0.1:${BASE + i}`)).map(s => s.trim());
const QUORUM = parseInt(process.env.HH_QUORUM || String(URLS.length), 10);     // default: every node must take part
const KEY = process.env.HH_GATEWAY_KEY || "";
const MNEMONIC = "test test test test test test test test test test test junk";   // Hardhat's public development mnemonic
const wallet = (i) => ethers.HDNodeWallet.fromPhrase(MNEMONIC, undefined, `m/44'/60'/0'/0/${i}`);
const owner = wallet(0), docA = wallet(1), docB = wallet(2);
const art = JSON.parse(fs.readFileSync(path.join(ROOT, "artifacts/contracts/HealthcareLedger.sol/HealthcareLedger.json"), "utf8"));
const iface = new ethers.Interface(art.abi);
const providers0 = URLS.map(u => new ethers.JsonRpcProvider(u, 31337, { staticNetwork: true, batchMaxCount: 1 }));
// ethers caches "latest" and the block number for a moment, which is wrong for a sequencer: ask the node directly
const providers = providers0.map(p => new Proxy(p, { get(t, k) {
  if (k === "getBlockNumber") return async () => parseInt(await t.send("eth_blockNumber", []), 16);
  if (k === "getTransactionCount") return async (a) => parseInt(await t.send("eth_getTransactionCount", [a, "latest"]), 16);
  if (k === "getBlock") return async (n, full) => { const tag = typeof n === "number" ? "0x" + n.toString(16) : n; const b = await t.send("eth_getBlockByNumber", [tag, !!full]);
    if (!b) return null; return { number: parseInt(b.number, 16), hash: b.hash, parentHash: b.parentHash, timestamp: parseInt(b.timestamp, 16), transactions: (b.transactions || []).map(x => x.hash || x), prefetchedTransactions: full ? b.transactions : [] }; };
  const v = t[k]; return typeof v === "function" ? v.bind(t) : v; } }));
const F = { dep: path.join(OUT, "multinode.json"), log: path.join(OUT, "replay.json") };
const rd = (f, d) => { try { return JSON.parse(fs.readFileSync(f, "utf8")); } catch { return d; } };
let dep = rd(F.dep, null), replay = rd(F.log, []);
const save = () => { fs.writeFileSync(F.dep, JSON.stringify(dep, null, 2)); fs.writeFileSync(F.log, JSON.stringify(replay)); };
const FEE = { maxFeePerGas: 20_000_000_000n, maxPriorityFeePerGas: 1_000_000_000n, chainId: 31337, type: 2, gasLimit: 1_500_000n };

let chain = Promise.resolve();                                  // one write at a time = one global order
const serial = (fn) => { const r = chain.then(fn, fn); chain = r.catch(() => {}); return r; };

async function nodeInfo(i) {
  const n = { name: "node" + (i + 1), url: URLS[i], port: +URLS[i].split(":").pop(), online: false, height: null, hash: null };
  try { const h = await providers[i].getBlockNumber(); n.online = true; n.height = h; n.hash = (await providers[i].getBlock(h)).hash; } catch (e) { n.error = String(e.message || e).slice(0, 80); }
  return n;
}
async function status() {
  const nodes = await Promise.all(URLS.map((_, i) => nodeInfo(i)));
  const up = nodes.filter(n => n.online);
  let agreement = "UNKNOWN", height = null;
  if (up.length) {
    const common = Math.min(...up.map(n => n.height)); height = Math.max(...up.map(n => n.height));
    const hashes = await Promise.all(up.map(async n => (await providers[nodes.indexOf(n)].getBlock(common)).hash));
    const same = hashes.every(h => h === hashes[0]);
    const equalHeights = up.every(n => n.height === up[0].height);
    agreement = !same ? "DIVERGED" : (up.length < nodes.length ? "DEGRADED" : (equalHeights ? "MATCHED" : "BEHIND"));
    nodes.forEach(n => { if (n.online) n.hash_at_common_height = hashes[up.indexOf(n)]; });
  }
  return { configured: !!dep, gateway: `http://127.0.0.1:${PORT}`, contract: dep && dep.address, nodes, online: up.length, quorum: QUORUM, agreement, height,
    note: "Replicated nodes with one sequencer: same signed transaction + same timestamp on every node, block hashes compared. Not BFT consensus." };
}

// Apply one signed transaction to every node with the SAME timestamp. Returns the per-node receipts.
async function apply(raw, ts, nodesToUse) {
  const res = await Promise.all(nodesToUse.map(async (i) => {
    try {
      await providers[i].send("evm_setNextBlockTimestamp", [ts]);
      const txh = await providers[i].send("eth_sendRawTransaction", [raw]);
      const rc = await providers[i].getTransactionReceipt(txh);
      const blk = await providers[i].getBlock(rc.blockNumber);
      return { node: "node" + (i + 1), ok: rc.status === 1, block: rc.blockNumber, hash: blk.hash, tx: txh, gasUsed: rc.gasUsed.toString() };
    } catch (e) { return { node: "node" + (i + 1), ok: false, error: String((e.info && e.info.error && e.info.error.message) || e.shortMessage || e.message || e).slice(0, 160) }; }
  }));
  return res;
}
async function nextTs() { const last = (await providers[0].getBlock("latest")).timestamp; return Math.max(Math.floor(Date.now() / 1000), last + 1); }

function send(w, to, data) {
  return serial(async () => {
    const online = []; for (let i = 0; i < providers.length; i++) { try { await providers[i].getBlockNumber(); online.push(i); } catch {} }
    if (online.length < QUORUM) throw Object.assign(new Error(`only ${online.length} of ${providers.length} nodes online (quorum ${QUORUM})`), { code: 503 });
    const nonce = await providers[online[0]].getTransactionCount(w.address, "latest");
    const tx = { ...FEE, to: to || null, data, nonce, value: 0n };
    const raw = await w.signTransaction(tx), ts = await nextTs();
    const results = await apply(raw, ts, online);
    const okRes = results.filter(r => r.ok);
    const agreed = okRes.length === results.length && okRes.every(r => r.hash === okRes[0].hash && r.block === okRes[0].block);
    if (okRes.length) { replay.push({ ts, raw }); save(); }
    return { agreed, nodes_used: online.length, nodes_total: providers.length, block: okRes[0] && okRes[0].block, block_hash: okRes[0] && okRes[0].hash, timestamp: ts, results };
  });
}

async function setup() {
  if (dep) return { already: true, address: dep.address };
  const factory = new ethers.ContractFactory(art.abi, art.bytecode);
  const r = await send(owner, null, (await factory.getDeployTransaction()).data);
  const rc = await providers[0].getTransactionReceipt(r.results[0].tx);
  dep = { address: rc.contractAddress, owner: owner.address, docA: docA.address, docB: docB.address, nodes: URLS, createdAt: new Date().toISOString() };
  save();
  for (const [w, h, em] of [[docA, "Hospital A", true], [docB, "Hospital B", false]]) {
    const q = await send(owner, dep.address, iface.encodeFunctionData("registerStaff", [w.address, 1, h, em]));
    if (!q.agreed) throw new Error("registerStaff failed: " + JSON.stringify(q.results[0]));
  }
  return { address: dep.address, deploy: r };
}

async function event(body) {
  if (!dep) await setup();
  const type = String(body.event_type || "EVENT").slice(0, 64);
  const subject = body.patient_id != null ? ethers.id("PATIENT:" + body.patient_id) : ethers.ZeroHash;
  const hash = body.data_hash && /^0x[0-9a-fA-F]{64}$/.test(body.data_hash) ? body.data_hash : ethers.id(JSON.stringify(body.data || {}, Object.keys(body.data || {}).sort()));
  const r = await send(docA, dep.address, iface.encodeFunctionData("recordEvent", [type, subject, hash]));
  return { event_type: type, subject, data_hash: hash, ...r };
}

async function blocks(limit) {
  const h = await providers[0].getBlockNumber(), out = [];
  for (let n = h; n > 0 && out.length < limit; n--) {
    const b = await providers[0].getBlock(n, true), t = b.prefetchedTransactions[0] && { data: b.prefetchedTransactions[0].input, to: b.prefetchedTransactions[0].to };
    let what = "tx"; let args = null;
    if (t) { try { const p = iface.parseTransaction({ data: t.data }); what = p ? p.name : "deploy"; if (p && p.name === "recordEvent") args = { eventType: p.args[0], subject: p.args[1], dataHash: p.args[2] }; } catch { what = t.to ? "call" : "deploy"; } }
    out.push({ number: n, hash: b.hash, parent: b.parentHash, timestamp: b.timestamp, tx_count: b.transactions.length, kind: what, ...args });
  }
  return out;
}

// bring a lagging or diverged node back: reset it to genesis and replay every signed transaction from the log
async function resync() {
  const st = await status(), fixed = [];
  const counts = {}; st.nodes.filter(n => n.online).forEach(n => { counts[n.hash_at_common_height] = (counts[n.hash_at_common_height] || 0) + 1; });
  const majority = Object.keys(counts).sort((x, y) => counts[y] - counts[x])[0];
  for (let i = 0; i < providers.length; i++) {
    const n = st.nodes[i]; if (!n.online) continue;
    // a node is wrong if its history differs from the majority, or it has more / fewer blocks than the signed log
    const expected = replay.length;
    const mine = (await providers[i].getBlock(Math.min(n.height, st.height === null ? 0 : st.nodes.filter(x => x.online).reduce((m, x) => Math.min(m, x.height), 1e9)))).hash;
    if (n.height === expected && mine === majority) continue;
    await providers[i].send("hardhat_reset", []);               // back to the identical genesis block
    for (let k = 0; k < replay.length; k++) { await providers[i].send("evm_setNextBlockTimestamp", [replay[k].ts]); await providers[i].send("eth_sendRawTransaction", [replay[k].raw]); }
    fixed.push(n.name);
  }
  return { resynced: fixed, status: await status() };
}

const server = http.createServer(async (req, res) => {
  const u = new URL(req.url, "http://x");
  const json = (c, o) => { res.writeHead(c, { "Content-Type": "application/json" }); res.end(JSON.stringify(o)); };
  if (KEY && req.headers["x-gateway-key"] !== KEY) return json(401, { error: "bad gateway key" });
  try {
    if (req.method === "GET" && u.pathname === "/status") return json(200, await status());
    if (req.method === "GET" && u.pathname === "/blocks") return json(200, { blocks: await blocks(Math.min(+u.searchParams.get("limit") || 20, 100)) });
    let body = ""; for await (const c of req) { body += c; if (body.length > 20000) return json(413, { error: "too large" }); }
    const b = body ? JSON.parse(body) : {};
    if (req.method === "POST" && u.pathname === "/event") return json(200, await event(b));
    if (req.method === "POST" && u.pathname === "/setup") return json(200, await setup());
    if (req.method === "POST" && u.pathname === "/diverge") {
      if (providers.length < 2) return json(400, { error: "At least two nodes are required" });
      const result = await serial(async () => {
        await providers[1].getBlockNumber();
        const before = await providers[1].getBlockNumber();
        await providers[1].send("hardhat_mine", ["0x1"]);
        const after = await providers[1].getBlockNumber();
        return { tested: true, target: "node2", action: "mined_one_extra_block",
          before_height: before, after_height: after, status: await status() };
      });
      return json(200, result);
    }
    if (req.method === "POST" && u.pathname === "/resync") return json(200, await resync());
    json(404, { error: "not found" });
  } catch (e) { json(e.code === 503 ? 503 : 500, { error: String(e.message || e).slice(0, 200) }); }
});
server.listen(PORT, "127.0.0.1", () => console.log(`Hardhat gateway on http://127.0.0.1:${PORT} -> ${URLS.length} nodes: ${URLS.join(", ")} (quorum ${QUORUM})`));
