// Start / stop / list several Hardhat nodes on this machine (default 5 nodes: ports 8545 ... 8549; any N from 3 to 15).
//   node multinode/cluster.js start [N]     node multinode/cluster.js stop     node multinode/cluster.js list
// Every node uses the same config (same chain id and same genesis date), so they start from the SAME genesis block.
// On several machines: run `npx hardhat node --hostname 0.0.0.0 --port 8545` on each and list them in HH_NODES="http://ip1:8545,http://ip2:8545".
const { spawn, execSync } = require("child_process");
const fs = require("fs"), path = require("path"), net = require("net");
const ROOT = path.join(__dirname, ".."), RUN = path.join(ROOT, "out", "cluster"); fs.mkdirSync(RUN, { recursive: true });
const HOST = process.env.HH_HOST || "127.0.0.1";     // 0.0.0.0 on a machine that serves nodes to other machines (use a firewall)
const BASE = parseInt(process.env.HH_BASE_PORT || "8545", 10);
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch { return false; } };
const open = (port) => new Promise(r => { const s = net.connect(port, "127.0.0.1"); s.on("connect", () => { s.destroy(); r(true); }); s.on("error", () => r(false)); });
function pids() { return fs.readdirSync(RUN).filter(f => f.endsWith(".pid")).map(f => ({ port: +f.split(".")[0], pid: +fs.readFileSync(path.join(RUN, f), "utf8") })); }
async function start(n) {
  for (let i = 0; i < n; i++) {
    const port = BASE + i;
    if (await open(port)) { console.log("node", i + 1, "already listening on", port); continue; }
    const log = fs.openSync(path.join(RUN, `node${i + 1}.log`), "a");
    const p = spawn(path.join(ROOT, "node_modules", ".bin", "hardhat"), ["node", "--hostname", HOST, "--port", String(port)],
      { cwd: ROOT, detached: true, stdio: ["ignore", log, log], env: process.env });
    p.unref(); fs.writeFileSync(path.join(RUN, `${port}.pid`), String(p.pid));
    console.log(`node ${i + 1} starting on 127.0.0.1:${port} (pid ${p.pid})`);
  }
  for (let t = 0; t < 60; t++) { let ok = true; for (let i = 0; i < n; i++) if (!(await open(BASE + i))) ok = false; if (ok) { console.log(`${n} nodes are up`); return; } await new Promise(r => setTimeout(r, 500)); }
  console.log("some nodes did not start; see out/cluster/node*.log"); process.exit(1);
}
async function stop() {
  for (const { port, pid } of pids()) { try { process.kill(-pid, "SIGTERM"); } catch { try { process.kill(pid, "SIGTERM"); } catch {} } fs.unlinkSync(path.join(RUN, `${port}.pid`)); console.log("stopped node on", port); }
}
(async () => {
  const [cmd, a] = process.argv.slice(2);
  if (cmd === "start") await start(parseInt(a || process.env.HH_NODE_COUNT || "5", 10));
  else if (cmd === "stop") await stop();
  else if (cmd === "list") for (const { port, pid } of pids()) console.log(port, pid, alive(pid) ? "running" : "dead");
  else console.log("usage: node multinode/cluster.js start [N] | stop | list");
})();
