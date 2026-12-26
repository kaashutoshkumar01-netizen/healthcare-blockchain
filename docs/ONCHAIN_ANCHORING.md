# On-chain anchoring and the Merkle proof page

**What it proves.** The ledger's Merkle root (one hash for all blocks) is written into a real blockchain transaction.
Anyone can then check that a given ledger block belongs to that root, and the smart contract itself runs the same check.
Only hashes go on the chain. No patient data.

## Pieces
| Piece | File | Job |
|---|---|---|
| Contract | `hardhat-ledger/contracts/HealthcareLedger.sol` | `anchorBatch(root, count)` stores the root; `verifyLedgerProof(...)` re-runs the backend's proof on-chain; `findBatch(root)` |
| Anchor script | `hardhat-ledger/scripts/anchor_ledger.js` | Reads the root from the backend, sends the transaction, prints tx hash, block, gas, fee, explorer link, saves it in the backend |
| Backend | `backend/onchain.py` | Saves anchors (admin only), lists them, and `GET /ledger/onchain/verify/{index}` asks the chain |
| Web page | `frontend/merkle.html` (+ `js/merkle.js`, `css/merkle.css`) | Browser recomputes the proof step by step, then asks the chain |

## Run it locally (no internet, no wallet)
```bash
cd hardhat-ledger && npx hardhat node                      # terminal 1 (use OFFLINE_SOLC=1 if the compiler cannot download)
export ONCHAIN_RPC_URL=http://127.0.0.1:8545               # terminal 2: start the backend with this set
TOKEN=<admin login token>
BACKEND_TOKEN=$TOKEN npx hardhat run scripts/anchor_ledger.js --network localhost
# open http://127.0.0.1:8001/app/merkle.html  ->  "Verify this block on-chain"
```

## Run it on Sepolia (a real public test network)
1. Make a **new throw-away wallet** (for example in MetaMask). Never use a wallet that holds real money.
2. Get free test ETH from a Sepolia faucet.
3. Get a Sepolia RPC URL (free plan at Alchemy, Infura or similar).
4. Run:
```bash
cd hardhat-ledger
export SEPOLIA_RPC_URL=https://...   PRIVATE_KEY=0x<throw-away key>
BACKEND_TOKEN=$TOKEN npx hardhat run scripts/anchor_ledger.js --network sepolia
# the first run deploys the contract and prints its address; reuse it next time:
export CONTRACT_ADDRESS=0x...
```
5. The script prints the transaction hash and a `https://sepolia.etherscan.io/tx/...` link. Start the backend with
   `ONCHAIN_RPC_URL=$SEPOLIA_RPC_URL`, then open `/app/merkle.html`.

Keep `PRIVATE_KEY` in your shell or a `.env` file that is not committed.

## What is tested
`backend/test_onchain.py` starts a real Hardhat node and a real backend, anchors the root, and checks that the contract
accepts the proof for **every** block, refuses duplicates, refuses non-admins, and reports "not anchored" once the ledger
has grown past the anchored root. `hardhat-ledger/test/HealthcareLedger.test.js` checks a tampered proof fails on-chain.

## Limits
- Tested on local Hardhat. The Sepolia run needs your wallet and RPC; the code path is the same, only the URL and key change.
- An anchor covers the blocks that existed at that moment. Anchor again after the ledger grows.
- The chain proves *when* a root existed and that blocks match it; it does not prove the medical content was true.

## Foundry version
`foundry-ledger/` has the same contract with Foundry tests (incl. fuzz), `anchor.sh` and a Sepolia pre-flight. See `foundry-ledger/README.md`. Tested on anvil with the real backend (`backend/test_foundry_onchain.py`); Sepolia itself is for you to run.
