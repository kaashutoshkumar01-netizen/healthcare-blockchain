---
title: Blockchain concepts: used, not used
markmap:
  colorFreezeLevel: 2
  maxWidth: 300
---

# Blockchain concepts

## Used here
- Hash (SHA-256)
  - Fingerprint of a block
- Hash pointer
  - previous_hash links blocks
- Linking: the chain
- Genesis block
- Block: one event, ids only
- Ledger: append-only audit trail
- Validation: re-hash all blocks
- Nonce and proof of work
  - Difficulty 2, demo only
- Miner: the node that adds blocks
- Consensus
  - Longest valid chain (simulation)
  - Raft ordering (Fabric mirror)
- Distributed ledger
  - Simulated by several nodes
- Permissioned network
- Smart contract (chaincode)
- Off-chain storage + content hash
- Encryption and bcrypt (not the chain)

## Not used, not needed
- Merkle tree and root
  - One event per block
- Proof of stake: needs coins
- Proof of authority
  - Closest: permissioned Fabric
- Other proofs: elapsed time, burn, capacity
- Cryptocurrency, gas, wallets
- Public chains, forks, 51% attack
- Sharding, layer 2, NFTs, DAOs

## Future work
- Digital signatures per hospital
- Byzantine fault tolerant consensus
- Merkle root when batching events
- Zero-knowledge proofs

## Honest limits
- Web app: one ledger, one server
- Tamper-evident, not unchangeable
- Fabric: one peer, one machine
