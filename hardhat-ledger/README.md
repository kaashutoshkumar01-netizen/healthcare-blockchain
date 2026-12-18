# Healthcare ledger on a local Hardhat blockchain (Solidity + Node.js + server.py, for VirtualBox Ubuntu)

A second, separate implementation of the project for the "blockchain terminal" demonstration. The main project uses a Python hash-chained
ledger and Hyperledger Fabric (see the architecture diagram). **This folder uses Ethereum-style tools instead: Hardhat, Solidity, Node.js.**
Do not mix the two when explaining: say "Fabric version" or "Hardhat version".

| Your list | Where it is |
|---|---|
| Hardhat | `hardhat.config.js`, `npx hardhat node` is the live blockchain terminal |
| Node.js | `scripts/*.js` (deploy, load data, ledger viewer, Merkle, tamper) |
| Solidity code | `contracts/HealthcareLedger.sol` (consent, records, access, emergency, Merkle batch) |
| localhost | node on `127.0.0.1:8545`, web page on `http://localhost:5000` |
| server.py | `server.py`, standard-library Python, serves the live ledger page and `/api/*` |
| Kaggle data | `data/kaggle_healthcare_sample_2000.csv`: first 2,000 rows of the Kaggle "Healthcare Dataset" (the full 55,500 rows are in `backend/datasets/real_data/` of the main project). The values are synthetic (see `data/SOURCES.md`) |
| Mini-WiFi | `mininet_wifi_hospitals.py` (optional, **not tested** where this was written) |

## What goes on the chain, and what does not
Only ids, fingerprints (keccak256 of the row) and events: consent granted/revoked, record anchored, access allowed, **access denied** (written, not reverted), emergency access (with reason), Merkle batch root. No names, diagnoses or billing amounts. The rows stay in `out/loaded_rows.json`, which plays the part of the hospital database.

## VirtualBox setup
Ubuntu 22.04/24.04 VM, 2 CPUs, 4 GB RAM, 20 GB disk, network NAT. To open the page from the host computer's browser add a port forward (Settings, Network, Advanced, Port Forwarding) host 5000 to guest 5000 and start with `HOST=0.0.0.0`. Inside the VM just use `http://localhost:5000`.

```
unzip hardhat-ledger.zip && cd hardhat-ledger
./setup_ubuntu.sh            # Node.js 20, npm packages, compiles the contract (needs internet)
```

## Run it: three terminals (this is the live demonstration)
```
Terminal 1:  npx hardhat node                 # the BLOCKCHAIN TERMINAL: prints every transaction and block as it is mined
Terminal 2:  npm run deploy && N=40 npm run load   # puts real dataset rows on the chain, one transaction per block
Terminal 3:  npm run watch                    # the ledger in the terminal, new blocks appear live, parent-hash check on every line
Browser:     npm run export & python3 server.py    ->  http://localhost:5000   (or WATCH=1 npm run export to keep it updating)
```
Shortcut for everything but the live terminal: `./run_demo.sh 40`.
If the machine has no internet and `npx hardhat compile` cannot download the compiler: `OFFLINE_SOLC=1 npx hardhat compile` (uses the compiler from npm).

## What to show ma'am (about 8 minutes)
1. **Terminal 1** scrolling while Terminal 2 loads: "each consent, record and access is a transaction; each transaction is a block".
2. **Terminal 3** `npm run ledger`: block number, time, hash, **parent hash** (green tick: equals the previous block's hash), events. Red lines are refused accesses, yellow lines are emergency accesses (taken from the dataset's "Emergency" admissions).
3. **Merkle proof** `npm run merkle`: the 40 rows were anchored as one Merkle root; prove one row with 6 hashes, **the Solidity contract checks it**; edit the row and the contract says false.
4. **Tamper** `npm run tamper`: edit the database row after it was anchored, `verifyRecord` returns false; the chain cannot be edited (re-anchoring reverts: "record exists").
5. **Browser** page: the same ledger with filters (Denied, Emergency, Merkle batch).
6. Optional: Mini-WiFi, two hospital Wi-Fi networks reaching the ledger server.

## Tests
`npx hardhat test`: 7 tests (consent ownership, anchoring needs consent and cannot be overwritten, refusal is logged, expiry and revoke, emergency rules, staff rules, Merkle proof). All pass. `TEST_OUTPUT.txt` has the real output of the demo commands.

## Honest limits
* Hardhat is a **single-node development blockchain**: one machine, no real consensus, no decentralisation, free test ETH. It shows the mechanism well; it is not a production network. The Fabric kit (`hyperledger-fabric/multi-machine`) is the multi-organisation one.
* Hash-chain blocks come from Hardhat itself (parentHash links, transaction root). Do not call the Merkle batch a "Hardhat feature": it is our contract's Merkle root over the row fingerprints.
* The Kaggle values are synthetic, so this tests data shape and flow, not clinical truth. The dataset has no patient ids; ids here are generated.
* This variant has no PostgreSQL, IPFS or login: those belong to the main application. Wallet keys for patients are random and kept in memory only.
* Mini-WiFi script was not run (needs your VM). Everything else was run against a live `hardhat node`.
