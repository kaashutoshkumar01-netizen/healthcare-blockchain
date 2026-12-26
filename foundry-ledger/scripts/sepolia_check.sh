#!/usr/bin/env bash
# Pre-flight before the real Sepolia run. Nothing is sent; it only reads.   RPC_URL=<sepolia rpc> PRIVATE_KEY=0x.. ./scripts/sepolia_check.sh
set -euo pipefail
: "${RPC_URL:?set RPC_URL}"; : "${PRIVATE_KEY:?set PRIVATE_KEY (throw-away wallet)}"
ID=$(cast chain-id --rpc-url "$RPC_URL"); ME=$(cast wallet address --private-key "$PRIVATE_KEY")
BAL=$(cast balance "$ME" --rpc-url "$RPC_URL" --ether)
echo "chain id : $ID  $([ "$ID" = 11155111 ] && echo '(Sepolia, OK)' || echo '(NOT Sepolia!)')"
echo "wallet   : $ME"
echo "balance  : $BAL ETH  $(python3 -c "import sys;print('(OK)' if float(sys.argv[1])>0.005 else '(too low: get test ETH from a Sepolia faucet)')" "$BAL")"
echo "gas price: $(cast gas-price --rpc-url "$RPC_URL") wei"
echo "Block    : $(cast block-number --rpc-url "$RPC_URL")"
