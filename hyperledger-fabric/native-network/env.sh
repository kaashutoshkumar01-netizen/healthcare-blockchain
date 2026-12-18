# shared settings (sourced by the other scripts)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${WORK:-$HERE/work}"
FABRIC_VERSION="${FABRIC_VERSION:-2.5.10}"
export PATH="$WORK/fabric/bin:$PATH"
CHANNEL=healthchannel
CC_NAME=healthcare
CC_ADDR=127.0.0.1:9999
ORG_A=$WORK/crypto/peerOrganizations/hospitala.example.com
ORG_B=$WORK/crypto/peerOrganizations/hospitalb.example.com
ORD=$WORK/crypto/ordererOrganizations/example.com/orderers/orderer.example.com
ORDERER_CA=$ORD/tls/ca.crt
PEER_TLS_CA=$ORG_A/peers/peer0.hospitala.example.com/tls/ca.crt
# act as an identity: as_id <MSPID> <msp dir>
as_id() {
  export FABRIC_CFG_PATH="$WORK/cfg" CORE_PEER_TLS_ENABLED=true CORE_PEER_TLS_ROOTCERT_FILE="$PEER_TLS_CA" CORE_PEER_ADDRESS=127.0.0.1:7051
  export CORE_PEER_LOCALMSPID="$1" CORE_PEER_MSPCONFIGPATH="$2"
}
