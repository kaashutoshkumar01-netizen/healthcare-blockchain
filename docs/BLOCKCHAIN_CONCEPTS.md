# Blockchain concepts: what this project uses, what it does not, what it needs

Checked against the code (`backend/blockchain.py`, `ledger_bridge.py`, `node_server.py`, `security.py`, `offchain_store.py`, `hospital_node.py`, `hyperledger-fabric/`).

## 1. Needed and used (explain these)

| Concept | Plain meaning | Where in this project | Why it is needed |
|---|---|---|---|
| **Hash (SHA-256)** | A fixed-size fingerprint of any data. Change one character and the fingerprint changes completely. One-way: you cannot get the data back. | `Block.calculate_hash()` in `blockchain.py` hashes index, time, record, previous hash and nonce with SHA-256. Also `sha256_hash()` in `security.py`. | It is how tampering is detected. |
| **Hash pointer** | A pointer that stores *where* something is **and** its hash, so you can check it was not changed. | Every block stores `previous_hash` = the hash of the block before it. | This is the link that makes it a chain: edit an old block and every later pointer breaks. |
| **Linking (chain)** | Blocks joined by hash pointers, newest to oldest, back to the first block. | `add_patient_record()` sets `previous_hash` to the latest block's hash. | An attacker would have to redo every later block. |
| **Genesis block** | The first block; its previous hash is "0". | `_create_genesis_block()`; `is_chain_valid()` checks it. | Every chain needs a starting point. |
| **Block** | A box holding one or more records, a timestamp, the previous hash, a nonce and its own hash. | `Block` class. In this app each block holds **one event** (consent granted, access denied, emergency, appointment). Only ids, never names or diagnoses. | The unit of the ledger. |
| **Ledger** | An append-only list of events nobody edits afterwards. | `ledger_bridge.py` writes events to a SQLite-backed `HealthcareBlockchain`. Shown on the Ledger status panel and read back in the patient's "Who accessed my data". | The audit trail: proves who saw what and when. |
| **Chain validation** | Re-hash every block and check every link and the difficulty. | `is_chain_valid()`; the app shows "Integrity VALID". | How anyone checks the ledger was not tampered with. |
| **Nonce + Proof of Work (mining)** | Try numbers (the nonce) until the block hash starts with a set number of zeros. | `Block.mine(difficulty=2)`; the app uses difficulty 2. | **Honest note:** at difficulty 2 this takes milliseconds. It makes editing slightly more costly but gives **no real security**, because one server runs the whole chain. It is there to show the concept. The real protection is hash linking plus validation (plus the Fabric copy). |
| **Miner** | The node that does the proof of work and adds the block. | In the app the server itself mines (`mine()`); in `node_server.py` each node mines. | Needed only because PoW is demonstrated. |
| **Consensus (longest valid chain)** | How separate copies agree on one history. | `node_server.py` `resolve_conflicts()`: ask every peer for its chain, adopt the longest one that validates. Used in the multi-node simulation (`run_node_simulation.py`, `run_real_network_demo.py`). | Shows how hospitals would agree without a central owner. |
| **Distributed ledger / decentralised** | Many parties each hold a copy; no single owner. | **Simulated** by `node_server.py` (several nodes, each with its own chain). The web app itself uses **one** ledger on one server. | Core idea of the research. Say clearly which part is simulated. |
| **Permissioned blockchain** | Only known, authorised parties may take part (hospitals, labs...). | The app: logins and roles. `hyperledger-fabric/`: real Fabric with identities (MSP), TLS. | Right model for health data; open public chains are not suitable. |
| **Ordering + endorsement + commit (Hyperledger Fabric)** | Fabric's way of agreeing: peers endorse a transaction, an orderer puts it in order (Raft), peers commit it. | Optional mirror (`fabric_mirror.py`, `hyperledger-fabric/native-network`): 1 peer, 1 orderer, channel `healthchannel`. Tested on one machine. | Gives a real permissioned network option. Not a production multi-hospital setup. |
| **Smart contract (chaincode)** | Rules that run on the blockchain network. | `hyperledger-fabric/chaincode/healthcare`. In the Python app the same rules live in the FastAPI code (consent checks). | Enforces "no consent, no access". |
| **Off-chain storage + content hash (CID)** | Big or private data stays off the chain; only its hash goes on. | `offchain_store.py`; the ledger holds ids only; `hospital_node.py` stores `data_hash` and later compares it to the database. | Privacy (laws such as DPDP) and size. Blockchain is not a place for medical records. |
| **Encryption (Fernet/AES), password hashing (bcrypt)** | Keep data secret; never store passwords in clear. | `security.py` (Fernet) in the simulation; `auth.py` (bcrypt) in the app. | Security is not the same as the chain: a chain proves integrity, encryption gives secrecy. |
| **Consent version and hash of approval list** | A counter plus a hash of the allowed hospitals. | `cbcp.py` (Cross-Border Consent Protocol). | The research contribution: revoke by bumping the version. |
| **Merkle tree, Merkle root, proof of membership** | `backend/ledger_proof.py`: Merkle tree over all block hashes; `/ledger/merkle`, `/ledger/proof/{n}`; the Ledger panel's "Check one block" re-computes the proof in the browser. From the book *Bitcoin and Cryptocurrency Technologies*, section 1.2. | Shows that one block is in the ledger with only about log2(n) hashes, without listing the rest. See `LEDGER_PROOFS.md`. |
| **Digital signature (Ed25519), public key as identity** | Every new block is signed by the server key; `/ledger/public-key`; signature counts in the status panel. Book sections 1.3 and 1.4. | Proves a block came from this server's key. Older blocks stay "unsigned" (never signed after the fact). |
| **Signed anchor of the chain head** | `/ledger/anchor`, admin `POST /admin/ledger/anchor`, optional copy to Fabric. Book section 1.2: the head hash must be stored where the attacker cannot change it. | Detects a full rebuild of the chain: the old anchor no longer matches. |
| **Immutability and tamper evidence** | History cannot be changed without detection. | Chain validation, plus the "SQL data hash differs from blockchain" check in `hospital_node.py`. | Note: it is **tamper-evident**, not magically unchangeable; the owner of a single copy could rebuild the chain. That is why several copies matter. |

## 2. Not used, and not needed for this project (do not claim these)

| Concept | Why it is not here | Why not needed |
|---|---|---|
| **Proof of Stake (PoS)** | Not implemented. Validators lock up coins to be chosen. | Needs a cryptocurrency and anonymous validators. Hospitals are known, so it makes no sense. |
| **Proof of Authority (PoA)** | Not implemented as such. | The closest idea is what a permissioned network already does: a fixed list of trusted, known validators. Fabric's Raft ordering service plays that role. Mention it as the better choice than PoW for hospitals. |
| **Other proofs** (Proof of Elapsed Time, Proof of Burn, Proof of Capacity, Proof of History) | Not implemented. | Designed for public coins or special hardware. |
| **BFT consensus (PBFT, Tendermint)** | Not implemented. Fabric's Raft is crash-fault tolerant only, not Byzantine. | Useful if hospitals do not trust each other; future work. |
| **Per-hospital / per-user signing keys** | Blocks are signed by ONE server key (see section 1). Individual hospitals or users do not sign. | Would make each event provably from one hospital; future work for a real multi-hospital network. |
| **Cryptocurrency, coins, gas, wallets, tokens, transaction fees** | None. | Not part of a health-records system. |
| **Public blockchains (Bitcoin, Ethereum), forks, 51% attack, halving** | Not used. (The longest-chain rule is borrowed from Bitcoin.) | Privacy and law rule out putting health data on a public chain. |
| **Sharding, layer-2, sidechains, oracles, NFTs, DAOs** | Not used. | Not needed at this scale. |
| **Zero-knowledge proofs, homomorphic encryption** | Not used. | Advanced privacy tools; future work. |
| **Full IPFS** | Only a simulated store (`offchain_store.py`). | The idea (hash as address) is shown; real IPFS is optional. |

## 3. The simplest correct story for your teacher
1. Each event is turned into a **block** and fingerprinted with **SHA-256**.
2. Each block holds the **hash pointer** to the previous block, so the blocks are **linked** into a **ledger** that is tamper-evident.
3. Blocks are added by **mining** (a small **proof of work**), and **validation** re-checks every hash and link.
4. Several hospital nodes would each hold a copy and agree by **consensus** (longest valid chain in the simulation; Raft ordering in Fabric). This is **distributed and permissioned**.
5. Only ids and hashes go on the chain. The real data stays **off-chain**, protected by **consent**, **encryption** and **login**.
6. Also built (from the Bitcoin book): Merkle root with proofs, signed blocks, signed anchors. Not used: PoS, PoA, BFT, per-hospital signatures, cryptocurrency. Say why, and name them as future work.

## 4. Questions teachers ask, with honest answers
- **Is it really decentralised?** The simulation is; the web app runs one ledger on one server, with an optional single-machine Fabric mirror. It is a prototype of the idea.
- **Why is proof of work difficulty only 2?** For speed. It shows the mechanism, not security.
- **Why a Merkle tree if each block holds one event?** The tree is built over the block hashes, so one root summarises the whole ledger and one block can be proven with log2(n) hashes (`LEDGER_PROOFS.md`).
- **Why not PoS or PoA?** PoS needs coins. PoA/permissioned fits hospitals; Fabric already gives that.
- **Can an admin edit the ledger?** Editing a block breaks validation ("Integrity INVALID"). With one copy, someone could rebuild the whole chain; the signed anchor kept outside the server catches that, and more copies would help further.
