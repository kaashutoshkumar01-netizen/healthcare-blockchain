# shared settings for the two-organisation network (sourced by the other scripts)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${WORK:-$HERE/work}"
FABRIC_VERSION="${FABRIC_VERSION:-2.5.10}"
export PATH="$WORK/fabric/bin:$PATH"
CHANNEL=healthchannel
CC_NAME=healthcare
CC_ADDR_A=127.0.0.1:9999
CC_ADDR_B=127.0.0.1:9998
ORG_A=$WORK/crypto/peerOrganizations/hospitala.example.com
ORG_B=$WORK/crypto/peerOrganizations/hospitalb.example.com
ORD=$WORK/crypto/ordererOrganizations/example.com/orderers/orderer.example.com
ORDERER_CA=$ORD/tls/ca.crt
PEER_A_TLS_CA=$ORG_A/peers/peer0.hospitala.example.com/tls/ca.crt
PEER_B_TLS_CA=$ORG_B/peers/peer0.hospitalb.example.com/tls/ca.crt
PEER_A_ADDR=127.0.0.1:7051
PEER_B_ADDR=127.0.0.1:8051
# act as an identity on one hospital's own peer: as_a <msp dir> | as_b <msp dir>
as_a() { export FABRIC_CFG_PATH="$WORK/cfg" CORE_PEER_TLS_ENABLED=true CORE_PEER_TLS_ROOTCERT_FILE="$PEER_A_TLS_CA" CORE_PEER_ADDRESS=$PEER_A_ADDR CORE_PEER_LOCALMSPID=HospitalAMSP CORE_PEER_MSPCONFIGPATH="$1"; }
as_b() { export FABRIC_CFG_PATH="$WORK/cfg" CORE_PEER_TLS_ENABLED=true CORE_PEER_TLS_ROOTCERT_FILE="$PEER_B_TLS_CA" CORE_PEER_ADDRESS=$PEER_B_ADDR CORE_PEER_LOCALMSPID=HospitalBMSP CORE_PEER_MSPCONFIGPATH="$1"; }
ADMIN_A=$ORG_A/users/Admin@hospitala.example.com/msp
ADMIN_B=$ORG_B/users/Admin@hospitalb.example.com/msp
USER_A=$ORG_A/users/User1@hospitala.example.com/msp
USER_B=$ORG_B/users/User1@hospitalb.example.com/msp
