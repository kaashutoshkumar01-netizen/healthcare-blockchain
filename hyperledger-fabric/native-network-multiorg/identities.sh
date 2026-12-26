#!/bin/bash
# Make a patient identity: a client certificate signed by the HospitalA CA that carries the attribute patient.id=<ID>. usage: identities.sh P001
set -euo pipefail
source "$(dirname "$0")/env.sh"
ID="$1"; OUT="$WORK/identities/patient-$ID"; A=$(ORGDIR a)
rm -rf "$OUT"; mkdir -p "$OUT/msp"/{signcerts,keystore,cacerts,admincerts}
CA_CERT=$(ls $A/ca/*-cert.pem); CA_KEY=$(ls $A/ca/*_sk)
openssl ecparam -name prime256v1 -genkey -noout 2>/dev/null | openssl pkcs8 -topk8 -nocrypt -out "$OUT/msp/keystore/key_sk"
openssl req -new -key "$OUT/msp/keystore/key_sk" -subj "/C=IN/O=HospitalA/OU=client/CN=patient-$ID" -out "$OUT/csr.pem"
HEX=$(printf '%s' "{\"attrs\":{\"patient.id\":\"$ID\"}}" | od -An -tx1 | tr -d ' \n')
printf 'basicConstraints = CA:FALSE\nkeyUsage = critical, digitalSignature\n1.2.3.4.5.6.7.8.1 = DER:%s\n' "$HEX" > "$OUT/ext.cnf"
openssl x509 -req -in "$OUT/csr.pem" -CA "$CA_CERT" -CAkey "$CA_KEY" -CAcreateserial -days 90 -sha256 -extfile "$OUT/ext.cnf" -out "$OUT/msp/signcerts/cert.pem" 2>/dev/null
cp "$CA_CERT" "$OUT/msp/cacerts/ca.hospitala.example.com-cert.pem"
cp "$A/users/User1@hospitala.example.com/msp/config.yaml" "$OUT/msp/config.yaml"
echo "$OUT/msp"
