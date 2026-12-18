// The ledger shown in the terminal. One line per block with its events, and a live check that every block's parentHash
// equals the hash of the block before it.   npx hardhat run scripts/ledger_terminal.js --network localhost   (WATCH=1 keeps running)
const { ethers, OUT, readJSON, short } = require("./common");
const C = { r: "\x1b[31m", g: "\x1b[32m", y: "\x1b[33m", b: "\x1b[36m", d: "\x1b[2m", x: "\x1b[0m", B: "\x1b[1m" };
async function main() {
  const dep = readJSON("deployment.json"); if (!dep) throw new Error("Run npm run deploy first");
  const L = await ethers.getContractAt("HealthcareLedger", dep.address), iface = L.interface, p = ethers.provider;
  const names = { [dep.owner]: "owner", [dep.docA]: "Dr Hospital A", [dep.docB]: "Dr Hospital B", [dep.lab]: "Lab", [dep.insurer]: "Insurer" };
  const who = (a) => names[a] || "patient " + a.slice(0, 8);
  let prev = null, n = Number(process.env.FROM || 0), bad = 0;
  const line = async (num) => {
    const b = await p.getBlock(num); const ok = prev === null || b.parentHash === prev; if (!ok) bad++;
    const logs = await p.getLogs({ fromBlock: num, toBlock: num, address: dep.address });
    const ev = logs.map(l => { try { const d = iface.parseLog(l); return d.name + "(" + d.args.slice(0, 3).map(a => typeof a === "string" && a.startsWith("0x") && a.length === 66 ? short(a, 8) : typeof a === "string" && a.startsWith("0x") ? who(ethers.getAddress(a)) : String(a)).join(", ") + ")"; } catch { return "?"; } });
    const kind = ev.some(e => /Denied/.test(e)) ? C.r : ev.some(e => /Emergency/.test(e)) ? C.y : C.g;
    const t = new Date(b.timestamp * 1000).toISOString().slice(11, 19);
    console.log(`${C.B}#${String(num).padStart(4)}${C.x} ${C.d}${t}${C.x} hash ${C.b}${short(b.hash, 12)}${C.x} parent ${ok ? C.g : C.r}${short(b.parentHash, 12)}${C.x} txs ${b.transactions.length} ${kind}${ev.join("; ") || (num === 0 ? "genesis" : "(deploy / plain transaction)")}${C.x}${ok ? "" : C.r + "  <-- CHAIN BROKEN" + C.x}`);
    prev = b.hash;
  };
  console.log(`${C.B}Healthcare ledger (local Hardhat chain)  contract ${dep.address}${C.x}`);
  const head = await p.getBlockNumber();
  if (n > 0) { prev = (await p.getBlock(n - 1)).hash; }
  for (; n <= head; n++) await line(n);
  console.log(`\nBlocks 0..${head}: ${bad === 0 ? C.g + "every parentHash matches: chain intact" : C.r + bad + " broken link(s)"}${C.x}`);
  if (process.env.WATCH === "1") {
    console.log(C.d + "watching for new blocks (Ctrl+C to stop)…" + C.x);
    for (;;) { const h = await p.getBlockNumber(); while (n <= h) await line(n++); await new Promise(r => setTimeout(r, 700)); }
  }
}
main().catch(e => { console.error(e); process.exit(1); });
