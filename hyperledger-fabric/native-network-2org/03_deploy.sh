#!/bin/bash
# Each hospital installs and APPROVES the chaincode on its own peer (its own chaincode server); the commit needs both.
# Endorsement policy: AND of both hospitals, so every write is signed by two independent organisations.
set -euo pipefail
source "$(dirname "$0")/env.sh"
CC_SRC="$HERE/../chaincode/healthcare"
cd "$WORK"; rm -rf cc pkg*; mkdir -p cc
cp -r "$CC_SRC"/index.js "$CC_SRC"/lib "$CC_SRC"/package.json cc/
( cd cc && npm install --omit=dev --no-audit --no-fund --loglevel=error )
mkpkg() {  # mkpkg <org letter> <address>  -> $WORK/healthcare_<org>.tgz
  mkdir -p "pkg_$1"; printf '{"address":"%s","dial_timeout":"10s","tls_required":false}' "$2" > "pkg_$1/connection.json"
  ( cd "pkg_$1" && tar czf code.tar.gz connection.json && printf '{"type":"ccaas","label":"%s_%s_1.0"}' "$CC_NAME" "$1" > metadata.json && tar czf "../${CC_NAME}_$1.tgz" metadata.json code.tar.gz )
}
mkpkg a $CC_ADDR_A; mkpkg b $CC_ADDR_B
as_a "$ADMIN_A"; ID_A=$(peer lifecycle chaincode calculatepackageid "${CC_NAME}_a.tgz"); peer lifecycle chaincode install "${CC_NAME}_a.tgz"
as_b "$ADMIN_B"; ID_B=$(peer lifecycle chaincode calculatepackageid "${CC_NAME}_b.tgz"); peer lifecycle chaincode install "${CC_NAME}_b.tgz"
echo "package ids: A=$ID_A B=$ID_B"
cd cc
CHAINCODE_ID="$ID_A" setsid nohup npx fabric-chaincode-node server --chaincode-address="$CC_ADDR_A" --chaincode-id="$ID_A" > "$WORK/logs/chaincode_a.log" 2>&1 & echo $! > "$WORK/cc_a.pid"
CHAINCODE_ID="$ID_B" setsid nohup npx fabric-chaincode-node server --chaincode-address="$CC_ADDR_B" --chaincode-id="$ID_B" > "$WORK/logs/chaincode_b.log" 2>&1 & echo $! > "$WORK/cc_b.pid"
cd "$WORK"; sleep 4
POLICY="AND('HospitalAMSP.peer','HospitalBMSP.peer')"
as_a "$ADMIN_A"; peer lifecycle chaincode approveformyorg -o localhost:7050 --tls --cafile "$ORDERER_CA" --channelID $CHANNEL --name $CC_NAME --version 1.0 --package-id "$ID_A" --sequence 1 --signature-policy "$POLICY"
as_b "$ADMIN_B"; peer lifecycle chaincode approveformyorg -o localhost:7050 --tls --cafile "$ORDERER_CA" --channelID $CHANNEL --name $CC_NAME --version 1.0 --package-id "$ID_B" --sequence 1 --signature-policy "$POLICY"
sleep 2
as_a "$ADMIN_A"; peer lifecycle chaincode checkcommitreadiness --channelID $CHANNEL --name $CC_NAME --version 1.0 --sequence 1 --signature-policy "$POLICY"
peer lifecycle chaincode commit -o localhost:7050 --tls --cafile "$ORDERER_CA" --channelID $CHANNEL --name $CC_NAME --version 1.0 --sequence 1 --signature-policy "$POLICY" \
  --peerAddresses $PEER_A_ADDR --tlsRootCertFiles "$PEER_A_TLS_CA" --peerAddresses $PEER_B_ADDR --tlsRootCertFiles "$PEER_B_TLS_CA"
sleep 3
peer lifecycle chaincode querycommitted --channelID $CHANNEL --name $CC_NAME
