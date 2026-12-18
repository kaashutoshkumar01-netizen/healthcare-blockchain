// End-to-end check of the replicated nodes: node multinode/test_multinode.js   (starts its own 3 nodes and gateway on spare ports)
const { spawnSync, spawn } = require("child_process"); const path = require("path"), fs = require("fs");
const ROOT = path.join(__dirname, ".."); const env = { ...process.env, HH_BASE_PORT: "9545", HH_GATEWAY_PORT: "9600", HH_NODE_COUNT: "3" };
const sh = (...a) => spawnSync("node", a, { cwd: ROOT, env, encoding: "utf8" });
let fails = 0; const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) fails++; };
const call = async (p, b) => (await fetch("http://127.0.0.1:9600" + p, { method: b ? "POST" : "GET", headers: { "Content-Type": "application/json" }, body: b ? JSON.stringify(b) : undefined })).json();
(async () => {
  for (const f of ["multinode.json", "replay.json"]) { try { fs.unlinkSync(path.join(ROOT, "out", f)); } catch {} }
  sh("multinode/cluster.js", "start", "3");
  const gw = spawn("node", ["multinode/gateway.js"], { cwd: ROOT, env, stdio: "ignore" }); await new Promise(r => setTimeout(r, 2000));
  try {
    await call("/setup", {});
    for (let i = 0; i < 4; i++) { const r = await call("/event", { event_type: "CONSENT_GRANTED", patient_id: 100 + i }); ok(r.agreed && r.nodes_used === 3, `event ${i + 1}: same block hash on 3/3 nodes (block ${r.block})`); }
    let s = await call("/status"); ok(s.agreement === "MATCHED" && s.height === 7, `status MATCHED at height ${s.height}`);
    const hashes = new Set(s.nodes.map(n => n.hash)); ok(hashes.size === 1, "all three nodes report the identical latest block hash");
    const { ethers } = require("ethers"); await new ethers.JsonRpcProvider("http://127.0.0.1:9546").send("hardhat_mine", ["0x1"]);
    await call("/event", { event_type: "AFTER_ROGUE", patient_id: 1 });
    s = await call("/status"); ok(s.agreement === "DIVERGED", `a rogue node that mined its own block is detected: ${s.agreement}`);
    const rs = await call("/resync", {}); ok(rs.status.agreement === "MATCHED" && rs.resynced.length === 1, `resync repaired ${rs.resynced.join(",")}: ${rs.status.agreement}`);
  } catch (e) { if (e.code !== undefined && e.code !== "ESRCH") { console.log("ERR", e); fails++; } }
  // one node down: with the default quorum (all nodes) writes are refused
  const pid = +fs.readFileSync(path.join(ROOT, "out/cluster/9547.pid"), "utf8"); try { process.kill(-pid, "SIGTERM"); } catch {} await new Promise(r => setTimeout(r, 1500));
  const w = await call("/event", { event_type: "X", patient_id: 1 }); ok(/quorum/.test(w.error || ""), "with one node down, writes are refused (quorum = all nodes): " + (w.error || "").slice(0, 60));
  gw.kill(); sh("multinode/cluster.js", "stop"); console.log(fails ? `\n${fails} FAILED` : "\nALL PASSED"); process.exit(fails ? 1 : 0);
})();
