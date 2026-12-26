# Fabric with N hospitals and M orderers (no Docker)

| | |
|---|---|
| Hospitals | `NORGS` organisations (default 5, max 8), each with its own MSP/CA, peer, ledger copy and chaincode server |
| Orderers | `NORDERERS` Raft nodes (default 3); a majority must be alive |
| Endorsement | `OutOf(K, every hospital)`, `K = POLICY_K`, default majority (NORGS/2+1) |
| Fabric | 2.5.10 official binaries, chaincode as a service |

```bash
cd hyperledger-fabric/native-network-multiorg
export WORK=$HOME/fabric-n          # a few hundred MB
NORGS=5 NORDERERS=3 ./run_all.sh    # setup, start, deploy, test
./stop.sh
```
Steps: `01_setup.sh` `02_start.sh` `03_deploy.sh` `04_test.sh`. `peer_ctl.sh stop|start <a..h>` and `orderer_ctl.sh stop|start <n>` stop/start one node.

`TEST_OUTPUT.txt` is the real output of `04_test.sh` on 5 hospitals + 3 orderers (19 passed, 0 failed): majority-endorsed write commits, minority-endorsed rejected, cross-hospital read, consent grant/revoke, peers/orderer down and recovery, equal ledger heights.

Backend: `export FABRIC_WORK=$WORK FABRIC_NORGS=5 FABRIC_NORDERERS=3` (see docs/DECENTRALIZATION.md). The original 2-hospital network in `../native-network-2org` is untouched.
