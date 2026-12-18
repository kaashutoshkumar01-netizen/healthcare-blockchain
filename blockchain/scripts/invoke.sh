#!/bin/bash
# UNTESTED by the reviewer. Run after deploy.sh. Uses the standard fabric-samples test-network environment.
# Usage: ./invoke.sh register | grant | access | revoke | audit
set -e
cd ~/fabric-samples/test-network
export PATH=${PWD}/../bin:$PATH
export FABRIC_CFG_PATH=${PWD}/../config/
export CORE_PEER_TLS_ENABLED=true
ORDERER_CA=${PWD}/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem
ORG1=${PWD}/organizations/peerOrganizations/org1.example.com
ORG2=${PWD}/organizations/peerOrganizations/org2.example.com

as_org1() { export CORE_PEER_LOCALMSPID=Org1MSP CORE_PEER_ADDRESS=localhost:7051 \
  CORE_PEER_TLS_ROOTCERT_FILE=$ORG1/peers/peer0.org1.example.com/tls/ca.crt \
  CORE_PEER_MSPCONFIGPATH=$ORG1/users/Admin@org1.example.com/msp; }
as_org2() { export CORE_PEER_LOCALMSPID=Org2MSP CORE_PEER_ADDRESS=localhost:9051 \
  CORE_PEER_TLS_ROOTCERT_FILE=$ORG2/peers/peer0.org2.example.com/tls/ca.crt \
  CORE_PEER_MSPCONFIGPATH=$ORG2/users/Admin@org2.example.com/msp; }
# For grant/revoke, CORE_PEER_MSPCONFIGPATH must point to a user whose certificate has the attribute patient.id=P001
# (see README section "Patient identity"). With the default Admin certificate the chaincode correctly answers "Caller is not patient".

invoke() { peer chaincode invoke -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com --tls --cafile "$ORDERER_CA" \
  -C healthcare-channel -n healthcare \
  --peerAddresses localhost:7051 --tlsRootCertFiles $ORG1/peers/peer0.org1.example.com/tls/ca.crt \
  --peerAddresses localhost:9051 --tlsRootCertFiles $ORG2/peers/peer0.org2.example.com/tls/ca.crt -c "$1"; }

case "$1" in
  register) as_org1; invoke '{"function":"RegisterPatient","Args":["P001","[]"]}'
            invoke '{"function":"CreateMedicalRecord","Args":["P001","R1","cid_demo_1","sha256:demo"]}' ;;
  access)   as_org2; invoke '{"function":"RequestCrossBorderAccess","Args":["P001","Org2","R1"]}' ;;
  grant)    invoke '{"function":"GrantConsent","Args":["P001","Org2"]}' ;;     # as the patient user
  revoke)   invoke '{"function":"RevokeConsent","Args":["P001","Org2"]}' ;;    # as the patient user
  audit)    as_org1; peer chaincode query -C healthcare-channel -n healthcare -c '{"function":"GetAuditLog","Args":["P001"]}' ;;
  *) echo "usage: $0 register|grant|access|revoke|audit"; exit 1 ;;
esac
