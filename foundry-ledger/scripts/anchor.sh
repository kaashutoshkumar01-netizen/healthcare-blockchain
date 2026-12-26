#!/usr/bin/env bash
# Anchor the backend ledger's Merkle root on a chain with Foundry (cast). Same job as hardhat-ledger/scripts/anchor_ledger.js.
#   local : anvil &                      RPC_URL=http://127.0.0.1:8545 PRIVATE_KEY=<anvil key> ./scripts/anchor.sh
#   Sepolia: RPC_URL=$SEPOLIA_RPC_URL PRIVATE_KEY=0x<throw-away key> [CONTRACT_ADDRESS=0x..] [BACKEND_TOKEN=<admin token>] ./scripts/anchor.sh
# Needs: forge, cast, curl, python3. The key is read from the environment only; it is never printed or written to a file.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${RPC_URL:?set RPC_URL (for Sepolia: your Sepolia RPC URL)}"
: "${PRIVATE_KEY:?set PRIVATE_KEY in this shell (throw-away wallet only)}"
export ETH_RPC_URL="$RPC_URL"
KEY=(--private-key "$PRIVATE_KEY")   # for a stronger setup use an encrypted keystore: cast wallet import, then --account <name>
BACKEND_URL="${BACKEND_URL:-http://127.0.0.1:8001}"
FORGE_ARGS=(); [ -n "${SOLC_PATH:-}" ] && FORGE_ARGS=(--offline --use "$SOLC_PATH")

M=$(curl -fsS "$BACKEND_URL/ledger/merkle") || { echo "Backend not reachable at $BACKEND_URL"; exit 1; }
ROOT=$(python3 -c 'import json,sys;print(json.loads(sys.argv[1])["root"])' "$M")
BLOCKS=$(python3 -c 'import json,sys;print(json.loads(sys.argv[1])["blocks"])' "$M")
CHAIN_ID=$(cast chain-id); ME=$(cast wallet address --private-key "$PRIVATE_KEY")
echo "Chain id $CHAIN_ID, wallet $ME"
echo "Ledger: $BLOCKS blocks, Merkle root $ROOT"

if [ -z "${CONTRACT_ADDRESS:-}" ]; then
  CONTRACT_ADDRESS=$(forge create src/HealthcareLedger.sol:HealthcareLedger --broadcast --json "${KEY[@]}" "${FORGE_ARGS[@]}" \
    | python3 -c 'import json,sys;print(json.load(sys.stdin)["deployedTo"])')
  echo "Deployed HealthcareLedger at $CONTRACT_ADDRESS   (reuse it: export CONTRACT_ADDRESS=$CONTRACT_ADDRESS)"
fi
# register this wallet as anchor service (only works for the owner; ignored if already registered)
cast send "$CONTRACT_ADDRESS" "registerStaff(address,uint8,string,bool)" "$ME" 1 "Ledger anchor service" false "${KEY[@]}" >/dev/null 2>&1 || true

RC=$(cast send "$CONTRACT_ADDRESS" "anchorBatch(bytes32,uint32)" "0x$ROOT" "$BLOCKS" "${KEY[@]}" --json)
TX=$(python3 -c 'import json,sys;print(json.load(sys.stdin)["transactionHash"])' <<<"$RC")
OUT=$(python3 - "$RC" "$CHAIN_ID" "$CONTRACT_ADDRESS" "$ROOT" "$BLOCKS" <<'PY'
import json, sys
rc = json.loads(sys.argv[1]); chain = int(sys.argv[2])
bn = int(rc["blockNumber"], 16) if isinstance(rc["blockNumber"], str) else int(rc["blockNumber"])
def n(x): return int(x, 16) if isinstance(x, str) and x.startswith("0x") else int(x)
fee = n(rc["gasUsed"]) * n(rc.get("effectiveGasPrice", 0))
ex = {11155111: "https://sepolia.etherscan.io"}.get(chain)
print(json.dumps({"chain_id": chain, "network": {11155111: "sepolia", 31337: "anvil"}.get(chain, "chain-%d" % chain),
  "contract": sys.argv[3], "tx_hash": rc["transactionHash"], "block_number": bn, "block_hash": rc["blockHash"],
  "block_timestamp": 0, "gas_used": str(n(rc["gasUsed"])), "fee_wei": str(fee),
  "root": sys.argv[4], "blocks": int(sys.argv[5]), "explorer_url": (ex + "/tx/" + rc["transactionHash"]) if ex else None}))
PY
)
TS=$(cast block "$(python3 -c 'import json,sys;print(json.loads(sys.argv[1])["block_number"])' "$OUT")" --field timestamp)
OUT=$(python3 -c 'import json,sys;d=json.loads(sys.argv[1]);d["block_timestamp"]=int(sys.argv[2]);print(json.dumps(d))' "$OUT" "$TS")
echo; echo "ANCHORED ON-CHAIN"; python3 -c 'import json,sys;[print("  %-16s %s"%(k,v)) for k,v in json.loads(sys.argv[1]).items()]' "$OUT"

if [ -n "${BACKEND_TOKEN:-}" ]; then
  if curl -fsS -X POST "$BACKEND_URL/ledger/onchain/anchors" -H "Content-Type: application/json" \
       -H "Authorization: Bearer $BACKEND_TOKEN" -d "$OUT" >/dev/null; then echo "Saved in the backend."; else echo "Backend did not accept the record."; fi
else
  echo; echo "Tip: set BACKEND_TOKEN (admin login token) to save this anchor and show it on /app/merkle.html"
fi
