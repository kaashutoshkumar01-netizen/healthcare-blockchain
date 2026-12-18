#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
CC_SRC="$HERE/../chaincode/healthcare"
cd "$WORK"
rm -rf cc pkg; mkdir -p cc pkg
cp -r "$CC_SRC"/index.js "$CC_SRC"/lib "$CC_SRC"/package.json cc/
( cd cc && npm install --omit=dev --no-audit --no-fund --loglevel=error )

# chaincode-as-a-service package: just the address of the chaincode server
printf '{"address":"%s","dial_timeout":"10s","tls_required":false}' "$CC_ADDR" > pkg/connection.json
( cd pkg && tar czf code.tar.gz connection.json && printf '{"type":"ccaas","label":"%s_1.0"}' "$CC_NAME" > metadata.json && tar czf "../$CC_NAME.tgz" metadata.json code.tar.gz )

as_id HospitalAMSP $ORG_A/users/Admin@hospitala.example.com/msp
PKG_ID=$(peer lifecycle chaincode calculatepackageid "$CC_NAME.tgz")
echo "package id: $PKG_ID"
peer lifecycle chaincode install "$CC_NAME.tgz"

# start the chaincode server (the peer connects to it)
cd cc
CHAINCODE_ID="$PKG_ID" setsid nohup npx fabric-chaincode-node server --chaincode-address="$CC_ADDR" --chaincode-id="$PKG_ID" > "$WORK/logs/chaincode.log" 2>&1 &
echo $! > "$WORK/cc.pid"
cd "$WORK"
sleep 4

POLICY="OR('HospitalAMSP.peer','HospitalBMSP.peer')"
peer lifecycle chaincode approveformyorg -o localhost:7050 --tls --cafile "$ORDERER_CA" --channelID $CHANNEL --name $CC_NAME \
  --version 1.0 --package-id "$PKG_ID" --sequence 1 --signature-policy "$POLICY"
sleep 2
peer lifecycle chaincode commit -o localhost:7050 --tls --cafile "$ORDERER_CA" --channelID $CHANNEL --name $CC_NAME \
  --version 1.0 --sequence 1 --signature-policy "$POLICY" --peerAddresses 127.0.0.1:7051 --tlsRootCertFiles "$PEER_TLS_CA"
sleep 2
peer lifecycle chaincode querycommitted --channelID $CHANNEL --name $CC_NAME
