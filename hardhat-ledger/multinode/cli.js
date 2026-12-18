// Terminal view of the replicated Hardhat nodes (talks to the gateway).
//   node multinode/cli.js status | setup | send EVENT [patient_id] | blocks [N] | diverge | resync | watch
const PORT = process.env.HH_GATEWAY_PORT || "8600", BASE = `http://127.0.0.1:${PORT}`;
const H = process.env.HH_GATEWAY_KEY ? { "X-Gateway-Key": process.env.HH_GATEWAY_KEY } : {};
const call = async (p, body) => (await fetch(BASE + p, { method: body ? "POST" : "GET", headers: { "Content-Type": "application/json", ...H }, body: body ? JSON.stringify(body) : undefined })).json();
const s = (h) => (h ? h.slice(0, 12) + "…" : "-");
function show(st) {
  console.log(`\nHARDHAT REPLICATED NODES   contract ${st.contract || "(not deployed)"}   agreement: ${st.agreement}`);
  console.log("node    port  online  height  block hash (at common height)");
  st.nodes.forEach(n => console.log(`${n.name.padEnd(7)} ${String(n.port).padEnd(5)} ${(n.online ? "yes" : "NO").padEnd(7)} ${String(n.height ?? "-").padEnd(7)} ${s(n.hash_at_common_height || n.hash)}`));
  console.log(st.note);
}
(async () => {
  const [cmd, a, b] = process.argv.slice(2);
  if (cmd === "status") show(await call("/status"));
  else if (cmd === "setup") console.log(JSON.stringify(await call("/setup", {}), null, 1).slice(0, 600));
  else if (cmd === "send") { const r = await call("/event", { event_type: a || "DASHBOARD_AUDIT", patient_id: b ? +b : undefined }); console.log(r.error || `block ${r.block} agreed on ${r.nodes_used}/${r.nodes_total} nodes: ${r.agreed}  hash ${s(r.block_hash)}`); }
  else if (cmd === "blocks") (await call("/blocks?limit=" + (a || 10))).blocks.forEach(x => console.log(`#${String(x.number).padEnd(4)} ${new Date(x.timestamp * 1000).toISOString()}  ${s(x.hash)}  ${x.kind}${x.eventType ? " " + x.eventType : ""}`));
  else if (cmd === "diverge") { const { ethers } = require("ethers"); const p = new ethers.JsonRpcProvider(`http://127.0.0.1:${+(process.env.HH_BASE_PORT || 8545) + 1}`); await p.send("hardhat_mine", ["0x1"]); console.log("node2 secretly mined one extra block (a rogue node)"); show(await call("/status")); }
  else if (cmd === "resync") { const r = await call("/resync", {}); console.log("resynced:", r.resynced.join(", ") || "none"); show(r.status); }
  else if (cmd === "watch") { setInterval(async () => { console.clear(); show(await call("/status")); }, 2000); }
  else console.log("usage: node multinode/cli.js status|setup|send EVENT [patient]|blocks [N]|diverge|resync|watch");
})().catch(e => { console.error("gateway not reachable:", e.message); process.exit(1); });
