// End-to-end check of the replicated Hardhat nodes: node multinode/test_multinode.js
// Starts its own N nodes (default 5, set HH_TEST_NODES=7 for seven) and a gateway on spare ports.
const { spawnSync, spawn } = require("child_process"); const path = require("path"), fs = require("fs");
const N = parseInt(process.env.HH_TEST_NODES || "5", 10), BASE = 9545, QUORUM_NEEDED = Math.floor(N * 2 / 3) + 1;
const ROOT = path.join(__dirname, ".."); const env = { ...process.env, HH_BASE_PORT: String(BASE), HH_GATEWAY_PORT: "9600", HH_NODE_COUNT: String(N), HH_CATCHUP_MS: "1500", HH_STAKES: "node1:3,node2:2" };
delete env.HH_QUORUM;
const sh = (...a) => spawnSync("node", a, { cwd: ROOT, env, encoding: "utf8" });
let fails = 0; const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) fails++; };
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const call = async (p, b) => (await fetch("http://127.0.0.1:9600" + p, { method: b ? "POST" : "GET", headers: { "Content-Type": "application/json" }, body: b ? JSON.stringify(b) : undefined })).json();
const killNode = (i) => { const pid = +fs.readFileSync(path.join(ROOT, "out/cluster/" + (BASE + i) + ".pid"), "utf8"); try { process.kill(-pid, "SIGTERM"); } catch {} };
(async () => {
  for (const f of ["multinode.json", "replay.json"]) { try { fs.unlinkSync(path.join(ROOT, "out", f)); } catch {} }
  sh("multinode/cluster.js", "stop"); sh("multinode/cluster.js", "start", String(N));
  const gw = spawn("node", ["multinode/gateway.js"], { cwd: ROOT, env, stdio: "ignore" }); await sleep(2500);
  try {
    await call("/setup", {});
    const proposers = new Set();
    for (let i = 0; i < 6; i++) { const r = await call("/event", { event_type: "CONSENT_GRANTED", patient_id: 100 + i }); proposers.add(r.proposer);
      ok(r.agreed && r.finalized && r.nodes_used === N && r.attesting_nodes === N, `event ${i + 1}: every one of ${N} nodes verified it by itself and reports the same block hash (block ${r.block}, proposer ${r.proposer})`); }
    ok(proposers.size >= 2, `the proposer rotates (stake-weighted): ${[...proposers].join(", ")}`);
    let s = await call("/status"); ok(s.agreement === "MATCHED" && s.height === 9, `status MATCHED at height ${s.height} (${s.online}/${s.total} nodes, ${s.finality_rule})`);
    ok(new Set(s.nodes.map(n => n.hash)).size === 1, `all ${N} nodes report the identical latest block hash`);
    ok(s.mempool && s.mempool.processed >= 8 && s.last_block && s.last_block.finalized, "mempool counters and last block finality are reported");
    // a rogue node that mined its own block is detected, then repaired
    const { ethers } = require("ethers"); await new ethers.JsonRpcProvider(`http://127.0.0.1:${BASE + 1}`).send("hardhat_mine", ["0x1"]);
    const rg = await call("/event", { event_type: "AFTER_ROGUE", patient_id: 1 });
    s = await call("/status"); ok(s.agreement === "DIVERGED", `a rogue node that mined its own block is detected: ${s.agreement}`);
    const rs = await call("/resync", {}); ok(rs.status.agreement === "MATCHED" && rs.resynced.length >= 1, `resync repaired ${rs.resynced.join(",")}: ${rs.status.agreement}`);
    // nodes fail: the network keeps working while more than 2/3 of the stake is up
    // stakes: node1=3, node2=2, the rest 1 each; the block is final while the nodes that are up hold MORE than 2/3 of the total stake
    const stake = (i) => (i === 0 ? 3 : i === 1 ? 2 : 1), total = Array.from({ length: N }, (_, i) => stake(i)).reduce((a, b) => a + b, 0);
    let upStake = total, down = 0, refused = false;
    for (let k = N - 1; k >= 2 && !refused; k--) {
      const stillEnough = (upStake - stake(k)) * 3 > total * 2;
      killNode(k); upStake -= stake(k); down++; await sleep(1500);
      const w = await call("/event", { event_type: stillEnough ? "NODES_DOWN_STILL_OK" : "TOO_MANY_DOWN", patient_id: 2 + k });
      if (stillEnough) ok(w.finalized && w.nodes_used === N - down, `${down} node(s) DOWN: the other ${w.nodes_used} still finalize the block (${upStake} of ${total} stake is more than 2/3)`);
      else { ok(/not enough for quorum/.test(w.error || ""), `${down} nodes down (only ${upStake} of ${total} stake): the write is refused and nothing is written: ` + (w.error || "").slice(0, 60)); refused = true; }
      if (down === 1) { s = await call("/status"); ok(s.agreement === "DEGRADED", `status shows DEGRADED while a node is down: ${s.agreement}`); }
    }
    ok(refused, "the network refused writes once the 2/3 stake majority was lost");
    // restart the failed nodes EMPTY (Hardhat keeps no disk state): they must catch up from the signed log by themselves
    sh("multinode/cluster.js", "start", String(N)); await sleep(2500);
    w = await call("/event", { event_type: "AFTER_RESTART", patient_id: 4 });
    ok(w.finalized && w.nodes_used === N, `nodes restarted: the write goes to all ${N} nodes again (caught up: ${(w.caught_up || []).join(",") || "by the background loop"})`);
    await sleep(2500); s = await call("/status");
    ok(s.agreement === "MATCHED" && new Set(s.nodes.map(n => n.height)).size === 1, `after restart every node has the same chain: ${s.agreement}, height ${s.height}`);
  } catch (e) { console.log("ERR", e); fails++; }
  gw.kill(); sh("multinode/cluster.js", "stop"); console.log(fails ? `\n${fails} FAILED` : "\nALL PASSED"); process.exit(fails ? 1 : 0);
})();
