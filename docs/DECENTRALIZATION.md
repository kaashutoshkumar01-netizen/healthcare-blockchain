# Multi-server and decentralized HealthChain

Nothing here is limited to 2 any more. Three independent dimensions scale on their own.

| Dimension | Default | Change with | Tested here |
|---|---|---|---|
| Hospitals (Fabric orgs, one peer each) | 2 (legacy, unchanged) | `NORGS=5` (max 8) | 5 hospitals, real network |
| Fabric orderers (Raft) | 1 (legacy) | `NORDERERS=3` | 3 orderers, real network |
| Hardhat/EVM nodes | 5 | `HH_NODE_COUNT=7` | 5 and 7 nodes |
| Backend servers | 1 | run more, same `DATABASE_URL` | 3 servers, SQLite and PostgreSQL |

## 1. Hyperledger Fabric: many hospitals, many orderers
```
cd hyperledger-fabric/native-network-multiorg
NORGS=5 NORDERERS=3 ./01_setup.sh     # binaries, crypto, genesis (no Docker)
./02_start.sh && ./03_deploy.sh       # peers, orderers, chaincode on every hospital
./04_test.sh                          # end-to-end proof (see TEST_OUTPUT.txt)
```
- Every write must be endorsed (verified and signed) by K hospitals: `OutOf(K, all hospitals)`, default K = majority. Each endorsing peer runs the chaincode on its own copy.
- Raft orderers need a majority alive. 3 orderers survive 1 down; 1 left means writes are refused.
- Tested: majority-signed write commits; write signed by a minority is rejected; hospital E reads hospital A's record; consent grant/revoke works across hospitals; 2 of 5 peers down still commits, 3 of 5 down is refused; restarted peers catch up to the same height; orderer 1 down still commits.

Backend (the app and the Fabric dashboard read the same network):
```
export FABRIC_WORK=<work dir printed by setup> FABRIC_NORGS=5 FABRIC_NORDERERS=3
# optional: FABRIC_POLICY_K=3
```
If none of these are set, the original 2-hospital network (ports 17051/18051...) behaves exactly as before.

## 2. Hardhat/EVM: many nodes verifying each transaction
`cd hardhat-ledger && npm ci && npx hardhat compile && node multinode/cluster.js start 5 && node multinode/gateway.js`

Flow: a transaction enters the **mempool** (pending counter) -> a **proposer** is chosen by stake weight, seeded by the previous block hash -> **every node executes and verifies it separately** -> block is **final** when nodes holding more than 2/3 of the stake report the same hash. A node that is down is skipped; when it returns it **catches up automatically** by replaying the log. A node that disagrees shows DIVERGED. If too few nodes are up, the write is refused with 503 and nothing is written.
- Stake: `HH_STAKES="node1:3,node2:2"` (others 1). Plain node-count quorum: `HH_QUORUM=4`.
- Separate machines: start each node with `HH_HOST` / list them in `HH_NODES` and point the gateway to them.

Honest scope: this is a **permissioned, proof-of-stake-style** replication. It is **not** public-chain proof of work (no mining) and the stake is configured, not economically staked; the gateway is trusted to relay, so it is not Byzantine-fault-tolerant against a malicious gateway. For real PoS/PoW security use Sepolia anchoring (docs/ONCHAIN_ANCHORING.md).

## 3. Many backend servers
Run any number of `uvicorn` processes (or `docker compose up --scale backend=3`) against one database:
- Shared state: SQL database (SQLite WAL on one machine, **PostgreSQL** for real multi-machine), replay-protection nonces and idempotency keys use UNIQUE constraints so two servers cannot both accept the same one, rate limits are counted in the database, the audit ledger chain is re-synced between processes.
- `GET /admin/cluster` (admin) lists live servers (heartbeat); every response carries `X-Served-By`. The Fabric dashboard "All nodes" panel shows them.
- Env: `DATABASE_URL`, `SERVER_ID`, `SHARED_RATE_LIMIT=1`, `SERVER_HEARTBEAT_SECONDS`.
- Test: `pytest backend/test_multiserver.py` (3 real servers; kill one, others keep serving); `MULTISERVER_DB=postgresql://...` runs it on PostgreSQL.

Known limit: `ledger.db`, `ratelimit.db` and the outbox are SQLite files. Servers must share a disk for them (one host / shared volume). Moving them into PostgreSQL is not done.

## Env summary
`FABRIC_NORGS FABRIC_NORDERERS FABRIC_POLICY_K FABRIC_WORK` · `HH_NODE_COUNT HH_STAKES HH_QUORUM HH_HOST HH_CATCHUP_MS` · `DATABASE_URL SERVER_ID SHARED_RATE_LIMIT SERVER_HEARTBEAT_SECONDS`

## 4. Any hospital shares records with any other hospital
Every ordered pair works: A->B, B->A, A->C ... E->D, D->E (and up to 8 hospitals). Nothing is hardcoded to A and B any more.
- Upload: choose the **uploading hospital**. The file is encrypted, the document key is wrapped (X25519) for **every** hospital, and CID + SHA-256 are written to Fabric by that hospital.
- Retrieval: choose the **requesting hospital**. The chaincode checks the patient's on-chain consent and writes the audit entry, the file is fetched, decrypted with that hospital's own key and its SHA-256 is compared with the ledger. Without consent the answer is DENIED (the denial is also on the ledger).
- API: `from_hospital` on `/admin/fabric/documents/upload|access`, `/admin/fabric/storage/upload|retrieve`, `/admin/fabric/cross-hospital/access`; `home_hospital` on `/admin/fabric/patient`.
- Proof on a real network: `FABRIC_ALL_PAIRS=1 pytest backend/test_fabric_all_pairs.py -s` (output saved in `docs/ALL_PAIRS_TEST_OUTPUT_5_HOSPITALS.txt` = 20 of 20 pairs, `..._7_HOSPITALS.txt` = 42 of 42 pairs, plus DENIED without consent for every pair). The file store (IPFS/MinIO) was replaced by memory in that test; Fabric, consent, audit, key wrapping and hashing were real.


## 5. Kaggle synthetic patient dataset in the Hyperledger dashboard

Fabric dashboard > Off-chain storage > "Kaggle patient dataset" panel (API: `GET /fabric/dataset/info|records`, `POST /fabric/dataset/transfer`).
Source: `backend/datasets/real_data/healthcare_patients_dataset.csv` (Kaggle Healthcare Dataset, 55,500 rows; names and values are synthetic, not real people).
A row becomes a canonical JSON record -> patient registered on Fabric (home = sending hospital, all hospitals approved) -> AES-GCM encrypt, key wrapped for every hospital ->
file stored off-chain -> only the SHA-256 and pointer go on the ledger -> receiving hospital asks access (chaincode consent check + audit entry) -> fetch, decrypt, SHA-256 compare ->
the received bytes are compared with the original dataset row (`data_matches_row`). "Run every hospital pair" sweeps all ordered pairs from the UI.
Test: `FABRIC_ALL_PAIRS=1 FABRIC_WORK=... FABRIC_NORGS=7 DATASET_ROWS=0,25000 pytest backend/test_fabric_dataset.py -s`
(output: docs/DATASET_TRANSFER_TEST_OUTPUT_7_HOSPITALS.txt). Honest scope: file store was mocked in the tests; Sepolia is unrelated to this feature.
