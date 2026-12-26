# foundry-ledger: HealthChain contract with Foundry + Ethereum Sepolia

The **same `HealthcareLedger` contract** as `../hardhat-ledger`, built, tested and deployed with Foundry.
It stores only hashes (ledger Merkle roots, record fingerprints, consent/audit events). **No patient data goes on-chain.**

| Part | What |
|---|---|
| `src/HealthcareLedger.sol` | consent, record anchoring, `anchorBatch(root,count)`, on-chain Merkle proof `verifyLedgerProof` (same sha256 hashing as the backend) |
| `test/HealthcareLedger.t.sol` | 15 tests: consent, expiry, access control, duplicates, emergency access, Merkle proofs for every block, **fuzz tests** (512 random runs each) |
| `script/Deploy.s.sol` | `forge script` deploy; key from `PRIVATE_KEY` env only |
| `scripts/anchor.sh` | reads the Merkle root from the backend, deploys (or reuses) the contract, anchors it, prints tx hash / gas / Etherscan link, saves it in the backend |
| `scripts/sepolia_check.sh` | read-only pre-flight: chain id, wallet balance |
| `scripts/verify.sh` | ask the chain directly whether a root is anchored |

Both dashboards (main app admin page and the Hyperledger dashboard) have a "Public chain anchor" panel that lists anchors (network, tx, Etherscan link) and asks the chain to verify the latest block. The backend (`/ledger/onchain/*`) and the web page `/app/merkle.html` work unchanged with this contract: the ABI is identical.

## Install Foundry (once)
```
curl -L https://foundry.paradigm.xyz | bash && foundryup
```

## 1. Tests
```
forge test -vv
```
(If the Solidity compiler cannot be downloaded: `forge test --offline --use /path/to/solc-0.8.24`.)

## 2. Local chain (no wallet, no internet)
```
anvil &                                              # local chain, prints funded test accounts
# start the backend with:  export ONCHAIN_RPC_URL=http://127.0.0.1:8545
export RPC_URL=http://127.0.0.1:8545 PRIVATE_KEY=<first anvil key>
BACKEND_TOKEN=<admin login token> ./scripts/anchor.sh
# open http://127.0.0.1:8001/app/merkle.html -> "Verify this block on-chain"
```

## 3. Ethereum Sepolia (real public test network)
1. Make a **new throw-away wallet** (MetaMask). Never a wallet with real money.
2. Get free test ETH from a Sepolia faucet. Get a Sepolia RPC URL (Alchemy / Infura free plan).
3. In your shell only (never in a file that is committed, never in a zip):
```
export RPC_URL=https://eth-sepolia.g.alchemy.com/v2/<key>   PRIVATE_KEY=0x<throw-away key>
./scripts/sepolia_check.sh                      # must say Sepolia OK and balance OK
BACKEND_TOKEN=<admin token> ./scripts/anchor.sh # deploys, anchors, prints the Etherscan link
export CONTRACT_ADDRESS=0x...                   # printed by the first run; reuse it next time
```
4. Start the backend with `ONCHAIN_RPC_URL=$RPC_URL` and open `/app/merkle.html`: the browser recomputes the proof, then the Sepolia contract verifies it.
5. Optional, publish the source on Etherscan: `forge verify-contract <address> src/HealthcareLedger.sol:HealthcareLedger --chain sepolia --etherscan-api-key $ETHERSCAN_API_KEY`.

## Tested (honest)
| Check | Result |
|---|---|
| `forge test` | 15 passed, fuzz 512 runs each (Foundry 1.2.3, solc 0.8.24) |
| anvil + real backend + `anchor.sh` | passed (`backend/test_foundry_onchain.py`): root anchored, **contract accepts the proof of every block**, duplicate anchor refused, non-admin refused, key never printed, unanchored after ledger growth |
| **Sepolia** | **not run by the authors** (no wallet and no Sepolia RPC in their sandbox). The code path is identical to anvil; only RPC URL and key change. Run `sepolia_check.sh` then `anchor.sh` yourself and keep the Etherscan link as your proof. |

## Limits
An anchor covers the blocks that existed at that moment; anchor again after the ledger grows. The chain proves when a root existed, not that medical content was true.
Sepolia is a test network, but it is a real public proof-of-stake chain verified by independent validators, which is what the private Fabric/Hardhat nodes cannot show on their own.
