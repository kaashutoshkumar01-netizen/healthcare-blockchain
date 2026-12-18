# Hyperledger Fabric with two hospitals - what ran, what it measured

Date of run: 2026-11-13. Sandbox: Linux, 2 CPU. Fabric 2.5.10, Raft orderer (1 node, BatchTimeout 500 ms), peers HospitalA (:7051) and HospitalB (:8051), chaincode as a service, LevelDB, TLS on, endorsement policy AND of both hospitals. Scripts: `hyperledger-fabric/native-network-2org/`.

## Result: 15 of 15 checks passed (run twice on the same ledger; full log in `native-network-2org/TEST_OUTPUT.txt`)
- Write needs both hospitals; HospitalA alone is rejected and leaves no trace.
- HospitalB's own peer returns what HospitalA wrote.
- Cross-hospital consent works: denied, then allowed after the patient's grant, denied again after revoke.
- Both peers keep the same block height; a stopped peer blocks writes (cost of the AND policy) and catches up after restart.

## Measured (see `FABRIC_BENCHMARK.md`)
| Test | Result |
|---|---|
| 1 client, 60 writes in a row | 60/60 ok, p50 581 ms, p95 594 ms |
| 4 clients at once, 80 writes | 80/80 ok, 6.3 writes/s, p50 636 ms |
| 8 clients at once, 160 writes | 160/160 ok, 11.0 writes/s, p50 726 ms |
Compare: the web app's own hash-chained ledger appends ~410-460 blocks/s on the same kind of machine. Fabric is slower per write because two peers endorse and the orderer batches; what it adds is separate organisations that each hold a copy and must both sign.

## Honest status
- The earlier gap "Fabric was single-peer" is closed: two organisations with their own peers and ledgers ran and passed.
- **Not closed: two machines.** Both hospitals shared one computer, so no real network delay, failure or firewall was tested. Do not write "tested on two machines" in the report.
- One orderer node only. Web application is not yet wired to the two-peer network.
- Suggested wording for the paper: "A two-organisation Hyperledger Fabric 2.5 network (two peers, Raft orderer, AND endorsement policy) was run on a single machine; 15 functional checks passed and write latency was about 0.6 s. Deployment across separate machines remains future work."
