// Writes out/ledger.json (blocks + decoded events) for server.py / the web page.  WATCH=1 keeps it updated.
const { ethers, OUT, readJSON, writeJSON } = require("./common");
async function snapshot() {
  const dep = readJSON("deployment.json"), L = await ethers.getContractAt("HealthcareLedger", dep.address), p = ethers.provider, iface = L.interface;
  const head = await p.getBlockNumber(), blocks = []; let prev = null, intact = true;
  const names = { [dep.owner]: "owner", [dep.docA]: "Dr Hospital A", [dep.docB]: "Dr Hospital B", [dep.lab]: "Lab", [dep.insurer]: "Insurer" };
  for (let n = 0; n <= head; n++) {
    const b = await p.getBlock(n), logs = await p.getLogs({ fromBlock: n, toBlock: n, address: dep.address });
    const events = logs.map(l => { try { const d = iface.parseLog(l); return { name: d.name, args: d.fragment.inputs.map((x, i) => [x.name, String(d.args[i])]).filter(a => a[0] !== "reason" || true).map(([k, v]) => [k, names[v] || v]) }; } catch { return { name: "?", args: [] }; } });
    const linked = prev === null || b.parentHash === prev; if (!linked) intact = false; prev = b.hash;
    blocks.push({ number: n, timestamp: b.timestamp, hash: b.hash, parentHash: b.parentHash, txRoot: b.transactionsRoot, txs: b.transactions.length, gasUsed: String(b.gasUsed), linked, events });
  }
  writeJSON("ledger.json", { contract: dep.address, head, intact, generatedAt: Date.now() / 1000, blocks });
  return head;
}
(async () => { let h = await snapshot(); console.log("exported", h + 1, "blocks to out/ledger.json");
  if (process.env.WATCH === "1") for (;;) { await new Promise(r => setTimeout(r, 1500)); h = await snapshot(); } })().catch(e => { console.error(e); process.exit(1); });
