#!/bin/bash
# Each hospital installs and APPROVES the chaincode on its own peer (its own chaincode server).
# Endorsement policy: OutOf(POLICY_K, all hospitals) - a write is valid only when POLICY_K independent hospitals ran and signed it.
set -euo pipefail
source "$(dirname "$0")/env.sh"
CC_SRC="$HERE/../chaincode/healthcare"
cd "$WORK"; rm -rf cc pkg* *.tgz.bak; mkdir -p cc
cp -r "$CC_SRC"/index.js "$CC_SRC"/lib "$CC_SRC"/package.json cc/
( cd cc && npm install --omit=dev --no-audit --no-fund --loglevel=error )
declare -A PKGID
for o in "${ORGS[@]}"; do
  mkdir -p "pkg_$o"; printf '{"address":"%s","dial_timeout":"10s","tls_required":false}' "$(CC_ADDR "$o")" > "pkg_$o/connection.json"
  ( cd "pkg_$o" && tar czf code.tar.gz connection.json && printf '{"type":"ccaas","label":"%s_%s_1.0"}' "$CC_NAME" "$o" > metadata.json && tar czf "../${CC_NAME}_$o.tgz" metadata.json code.tar.gz )
  as_org "$o" "$(ADMIN "$o")"; PKGID[$o]=$(peer lifecycle chaincode calculatepackageid "${CC_NAME}_$o.tgz"); peer lifecycle chaincode install "${CC_NAME}_$o.tgz"
  ( cd cc && CHAINCODE_ID="${PKGID[$o]}" setsid nohup npx fabric-chaincode-node server --chaincode-address="$(CC_ADDR "$o")" --chaincode-id="${PKGID[$o]}" > "$WORK/logs/chaincode_$o.log" 2>&1 & echo $! > "$WORK/cc_$o.pid" )
done
sleep 5
for o in "${ORGS[@]}"; do
  as_org "$o" "$(ADMIN "$o")"
  peer lifecycle chaincode approveformyorg -o "$(ORD_ADDR 0)" --tls --cafile "$ORDERER_CA" --channelID $CHANNEL --name $CC_NAME --version 1.0 --package-id "${PKGID[$o]}" --sequence 1 --signature-policy "$POLICY"
done
sleep 3
as_org a "$(ADMIN a)"; peer lifecycle chaincode checkcommitreadiness --channelID $CHANNEL --name $CC_NAME --version 1.0 --sequence 1 --signature-policy "$POLICY"
PEERS=(); for o in "${ORGS[@]:0:$POLICY_K}"; do PEERS+=(--peerAddresses "$(PEER_ADDR "$o")" --tlsRootCertFiles "$(PEER_TLS_CA "$o")"); done
peer lifecycle chaincode commit -o "$(ORD_ADDR 0)" --tls --cafile "$ORDERER_CA" --channelID $CHANNEL --name $CC_NAME --version 1.0 --sequence 1 --signature-policy "$POLICY" "${PEERS[@]}"
sleep 4
peer lifecycle chaincode querycommitted --channelID $CHANNEL --name $CC_NAME
