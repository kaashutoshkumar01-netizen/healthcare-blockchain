"""Latency and throughput of the two-organisation Fabric network (every write endorsed by BOTH hospitals).
Each number includes the start-up of the `peer` command-line tool (about 0.1 s), so a real SDK client would be faster.
Env: set by 05_measure.sh. Prints a Markdown report."""
import concurrent.futures as cf, json, os, platform, statistics, subprocess, sys, time

E = os.environ
N_SEQ, N_CONC, CLIENTS = int(E.get("N_SEQ", 60)), int(E.get("N_CONC", 20)), [int(x) for x in E.get("CLIENTS", "4 8").split()]
CMD = ["peer", "chaincode", "invoke", "-o", "localhost:7050", "--tls", "--cafile", E["ORDERER_CA"], "-C", E["CHANNEL"], "-n", E["CC_NAME"],
       "--peerAddresses", E["PEER_A_ADDR"], "--tlsRootCertFiles", E["PEER_A_TLS_CA"], "--peerAddresses", E["PEER_B_ADDR"], "--tlsRootCertFiles", E["PEER_B_TLS_CA"],
       "--waitForEvent", "--waitForEventTimeout", "60s"]


def invoke(i, tag):
    t = time.perf_counter()
    r = subprocess.run(CMD + ["-c", json.dumps({"function": "RecordEvent", "Args": ["BENCH_" + tag, json.dumps({"i": i})]})], capture_output=True, text=True)
    return (time.perf_counter() - t) * 1000, ("status:200" in (r.stdout + r.stderr))


def pct(xs, q):
    xs = sorted(xs); return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def block_height():
    r = subprocess.run(["peer", "channel", "getinfo", "-c", E["CHANNEL"]], capture_output=True, text=True)
    return int(r.stdout.split('"height":')[1].split(",")[0]) if '"height":' in r.stdout else None


L = ["# Fabric two-organisation benchmark", "",
     f"Machine: {platform.platform()}, {os.cpu_count()} CPU(s). Hyperledger Fabric 2.5, one Raft orderer (BatchTimeout 500 ms), two peers (HospitalA, HospitalB) on the SAME machine, endorsement policy AND of both hospitals, chaincode as a service, LevelDB, TLS on. Run: {time.strftime('%Y-%m-%d')}.",
     "Both hospitals share one computer, so there is no real network delay. Real hospitals on different networks will be slower.", ""]
h0 = block_height()
lat = []
ok = 0
for i in range(N_SEQ):
    ms, good = invoke(i, "seq"); lat.append(ms); ok += good
L += [f"## One client, {N_SEQ} writes in a row (submit, both endorse, order, commit, event)", "",
      "| Succeeded | p50 (ms) | p95 (ms) | max (ms) | writes/s |", "|---|---|---|---|---|",
      f"| {ok}/{N_SEQ} | {pct(lat, .5):.0f} | {pct(lat, .95):.0f} | {max(lat):.0f} | {1000 / statistics.mean(lat):.1f} |", ""]
L += ["## Several clients at once (each writes a different key, so no read/write conflicts)", "", "| Clients | Writes | Succeeded | Wall time (s) | Writes/s | p50 (ms) | p95 (ms) |", "|---|---|---|---|---|---|---|"]
for c in CLIENTS:
    total = c * N_CONC
    t = time.perf_counter()
    with cf.ThreadPoolExecutor(c) as ex:
        res = list(ex.map(lambda i: invoke(i, f"c{c}"), range(total)))
    wall = time.perf_counter() - t
    ls = [r[0] for r in res]; good = sum(r[1] for r in res)
    L.append(f"| {c} | {total} | {good} | {wall:.1f} | {good / wall:.1f} | {pct(ls, .5):.0f} | {pct(ls, .95):.0f} |")
qcmd = ["peer", "chaincode", "query", "-C", E["CHANNEL"], "-n", E["CC_NAME"], "-c", '{"function":"GetConsent","Args":["P001"]}']
ql = []
for _ in range(40):
    t = time.perf_counter(); subprocess.run(qcmd, capture_output=True); ql.append((time.perf_counter() - t) * 1000)
h1 = block_height()
L += ["", f"## Read (one query on HospitalA's own peer, 40 calls)", "", f"p50 {pct(ql, .5):.0f} ms, p95 {pct(ql, .95):.0f} ms (includes CLI start-up).", "",
      f"Blocks written during this run: {h1 - h0 if h0 and h1 else '?'}.", "",
      "## How to read this", "",
      "- A write waits for the orderer's batch timeout (500 ms here) plus endorsement by two peers and commit, so about half a second is the floor for one write.",
      "- More clients raise writes per second until the single orderer and two peers on one machine are the limit.",
      "- Not measured: peers on different machines, more than two organisations, a multi-node Raft orderer, large payloads, private data, the web application writing through the mirror."]
print("\n".join(L))
