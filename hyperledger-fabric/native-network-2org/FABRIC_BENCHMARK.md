# Fabric two-organisation benchmark

Machine: Linux-6.18.44-fc-v445-x86_64-with-glibc2.39, 2 CPU(s). Hyperledger Fabric 2.5, one Raft orderer (BatchTimeout 500 ms), two peers (HospitalA, HospitalB) on the SAME machine, endorsement policy AND of both hospitals, chaincode as a service, LevelDB, TLS on. Run: 2026-11-13.
Both hospitals share one computer, so there is no real network delay. Real hospitals on different networks will be slower.

## One client, 60 writes in a row (submit, both endorse, order, commit, event)

| Succeeded | p50 (ms) | p95 (ms) | max (ms) | writes/s |
|---|---|---|---|---|
| 60/60 | 581 | 594 | 603 | 1.7 |

## Several clients at once (each writes a different key, so no read/write conflicts)

| Clients | Writes | Succeeded | Wall time (s) | Writes/s | p50 (ms) | p95 (ms) |
|---|---|---|---|---|---|---|
| 4 | 80 | 80 | 12.6 | 6.3 | 636 | 664 |
| 8 | 160 | 160 | 14.5 | 11.0 | 726 | 779 |

## Read (one query on HospitalA's own peer, 40 calls)

p50 57 ms, p95 75 ms (includes CLI start-up).

Blocks written during this run: 100.

## How to read this

- A write waits for the orderer's batch timeout (500 ms here) plus endorsement by two peers and commit, so about half a second is the floor for one write.
- More clients raise writes per second until the single orderer and two peers on one machine are the limit.
- Not measured: peers on different machines, more than two organisations, a multi-node Raft orderer, large payloads, private data, the web application writing through the mirror.
