#!/usr/bin/env bash
# Ask the chain directly (no backend) whether a Merkle root is anchored:  RPC_URL=... CONTRACT_ADDRESS=0x.. ./scripts/verify.sh <root-hex>
set -euo pipefail
: "${RPC_URL:?}"; : "${CONTRACT_ADDRESS:?}"; R="0x${1#0x}"
cast call "$CONTRACT_ADDRESS" "findBatch(bytes32)(bool,uint256)" "$R" --rpc-url "$RPC_URL"
