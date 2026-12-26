# Shared settings for the N-hospital network (sourced by the other scripts).
#   NORGS     number of hospitals (default 5: HospitalA..HospitalE, max 8)
#   NORDERERS number of Raft orderer nodes (default 3)
#   POLICY_K  how many hospitals must endorse a write (default: a majority, NORGS/2+1)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${WORK:-$HERE/work}"
FABRIC_VERSION="${FABRIC_VERSION:-2.5.10}"
export PATH="$WORK/fabric/bin:$PATH"
CHANNEL=healthchannel
CC_NAME=healthcare
NORGS="${NORGS:-5}"; NORDERERS="${NORDERERS:-3}"
[ "$NORGS" -ge 2 ] && [ "$NORGS" -le 8 ] || { echo "NORGS must be 2..8"; exit 1; }
[ "$NORDERERS" -ge 1 ] && [ "$NORDERERS" -le 7 ] || { echo "NORDERERS must be 1..7"; exit 1; }
POLICY_K="${POLICY_K:-$((NORGS / 2 + 1))}"
LETTERS=(a b c d e f g h)
ORGS=("${LETTERS[@]:0:$NORGS}")                     # a b c d e
idx()    { local i; for i in "${!LETTERS[@]}"; do [ "${LETTERS[$i]}" = "$1" ] && { echo "$i"; return; }; done; }
up()     { echo "${1^^}"; }
MSP()    { echo "Hospital$(up "$1")MSP"; }
DOM()    { echo "hospital$1.example.com"; }
ORGDIR() { echo "$WORK/crypto/peerOrganizations/$(DOM "$1")"; }
PEERDIR(){ echo "$(ORGDIR "$1")/peers/peer0.$(DOM "$1")"; }
PEER_PORT(){ echo $((7051 + 1000 * $(idx "$1"))); }
PEER_ADDR(){ echo "127.0.0.1:$(PEER_PORT "$1")"; }
PEER_TLS_CA(){ echo "$(PEERDIR "$1")/tls/ca.crt"; }
CC_ADDR(){ echo "127.0.0.1:$((9999 - $(idx "$1")))"; }
ADMIN(){ echo "$(ORGDIR "$1")/users/Admin@$(DOM "$1")/msp"; }
USER1(){ echo "$(ORGDIR "$1")/users/User1@$(DOM "$1")/msp"; }
# orderer j = 0..NORDERERS-1
ORD_HOST(){ [ "$1" = 0 ] && echo orderer || echo "orderer$(($1 + 1))"; }
ORD_DIR(){ echo "$WORK/crypto/ordererOrganizations/example.com/orderers/$(ORD_HOST "$1").example.com"; }
ORD_PORT(){ if [ "$1" -eq 0 ]; then echo 17050; else echo $((7050 + 10 * $1)); fi; }
ORD_ADMIN_PORT(){ echo $((7053 + 10 * $1)); }
ORD_ADDR(){ echo "localhost:$(ORD_PORT "$1")"; }
ORDERER_CA="$(ORD_DIR 0)/tls/ca.crt"
CA_A_DIR="$(ORGDIR a)"
POLICY="OutOf($POLICY_K$(for o in "${ORGS[@]}"; do printf ",'%s.peer'" "$(MSP "$o")"; done))"
# act as an identity on one hospital's own peer: as_org <letter> <msp dir>
as_org() { export FABRIC_CFG_PATH="$WORK/cfg" CORE_PEER_TLS_ENABLED=true CORE_PEER_TLS_ROOTCERT_FILE="$(PEER_TLS_CA "$1")" CORE_PEER_ADDRESS="$(PEER_ADDR "$1")" CORE_PEER_LOCALMSPID="$(MSP "$1")" CORE_PEER_MSPCONFIGPATH="$2"; }
