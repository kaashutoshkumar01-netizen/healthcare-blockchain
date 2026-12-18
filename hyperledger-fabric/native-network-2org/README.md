# Fabric with TWO hospitals (two organisations, two peers)

The older `../native-network` has one peer. This one has what "sharing between hospitals" needs:

| | |
|---|---|
| Organisations | HospitalA and HospitalB, each with its own certificate authority (MSP), its own peer, its own copy of the ledger, its own chaincode server |
| Orderer | one Raft orderer (single node) |
| Endorsement policy | `AND('HospitalAMSP.peer','HospitalBMSP.peer')` - a write is valid only if BOTH hospitals' peers ran it and signed |
| Fabric | 2.5.10 official binaries, no Docker, chaincode as a service |

## Run (Ubuntu or any Linux x86-64; needs curl, python3, internet for the first download)

```bash
cd hyperledger-fabric/native-network-2org
export WORK=$HOME/fabric2org        # anywhere with a few hundred MB
./run_all.sh                        # setup, start, deploy, 15 checks, benchmark -> FABRIC_BENCHMARK.md
./stop.sh                           # stop all processes
```
Single steps: `01_setup.sh`, `02_start.sh`, `03_deploy.sh`, `04_test.sh`, `05_measure.sh`. `peer_ctl.sh stop|start a|b` stops or starts one hospital's peer. `04_test.sh` can be repeated (it uses a new patient id each time).

## What `04_test.sh` checks (15)
1. A write endorsed by both hospitals is committed.
2. A write endorsed by HospitalA alone is rejected.
3. HospitalB's own peer returns data that HospitalA's client wrote.
4. The rejected write left no trace.
5. Cross-hospital consent: before consent HospitalB is denied; after the patient grants, HospitalB is allowed and gets the record pointer and hash; after revoke it is denied again.
6. Both peers hold the same number of blocks.
7. With HospitalB's peer stopped, writes fail (even HospitalA-only ones, because the policy needs both) - this is the availability cost of requiring both hospitals.
8. After HospitalB's peer restarts, writes work and it catches up to the same height.

## Limits - read before you claim anything
- **Both hospitals ran on ONE machine.** Separate organisations, keys, peers, ledgers and chaincode servers, but no real network between them. A run on two machines has NOT been done. The scripts bind to 127.0.0.1; to use two machines you must change listen/advertise addresses, add the machines' host names to the certificates (`crypto-config.yaml` SANs) and open the ports (7050, 7051, 8051, 9999, 9998). Treat that as work still to do.
- One orderer node: if it stops, nobody can write. A production network runs 3+ orderer nodes, often run by a third party.
- Not tested: more than two organisations, private data collections, the FastAPI web app writing to this two-peer network (the existing mirror still targets the single-peer network), peer or orderer crashes during a write.
- Timing numbers are in `FABRIC_BENCHMARK.md` and include the start-up of the `peer` command-line tool.
