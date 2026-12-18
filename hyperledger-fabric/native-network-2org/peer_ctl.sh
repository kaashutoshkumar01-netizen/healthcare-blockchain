#!/bin/bash
# start or stop one hospital's peer: peer_ctl.sh start|stop a|b
source "$(dirname "$0")/env.sh"
cmd=$1; org=$2
if [ "$org" = a ]; then P=7051; CCP=7052; OPS=9444; MSP=HospitalAMSP; DIR=$ORG_A/peers/peer0.hospitala.example.com; ID=peer0.hospitala; OTHER=127.0.0.1:8051
else P=8051; CCP=8052; OPS=9445; MSP=HospitalBMSP; DIR=$ORG_B/peers/peer0.hospitalb.example.com; ID=peer0.hospitalb; OTHER=127.0.0.1:7051; fi
if [ "$cmd" = stop ]; then
  [ -f "$WORK/peer_$org.pid" ] && { kill -- "-$(cat "$WORK/peer_$org.pid")" 2>/dev/null || kill "$(cat "$WORK/peer_$org.pid")" 2>/dev/null; rm -f "$WORK/peer_$org.pid"; }
  # also kill whatever still listens on this peer's port (a stale pid file must never leave a peer running)
  fuser -k -n tcp $P >/dev/null 2>&1; sleep 1
  exit 0
fi
if fuser -n tcp $P >/dev/null 2>&1; then echo "peer $org already running"; exit 0; fi
mkdir -p "$WORK/data/peer_$org" "$WORK/logs"
(
export FABRIC_CFG_PATH="$WORK/cfg"
export CORE_PEER_ID=$ID CORE_PEER_ADDRESS=127.0.0.1:$P CORE_PEER_LISTENADDRESS=127.0.0.1:$P
export CORE_PEER_CHAINCODELISTENADDRESS=127.0.0.1:$CCP CORE_PEER_GOSSIP_BOOTSTRAP= CORE_PEER_GOSSIP_EXTERNALENDPOINT=127.0.0.1:$P
export CORE_PEER_LOCALMSPID=$MSP CORE_PEER_MSPCONFIGPATH=$DIR/msp CORE_PEER_FILESYSTEMPATH=$WORK/data/peer_$org CORE_PEER_TLS_ENABLED=true
export CORE_PEER_TLS_CERT_FILE=$DIR/tls/server.crt CORE_PEER_TLS_KEY_FILE=$DIR/tls/server.key CORE_PEER_TLS_ROOTCERT_FILE=$DIR/tls/ca.crt
mkdir -p "$WORK/data/peer_$org/snapshots"
export CORE_LEDGER_SNAPSHOTS_ROOTDIR="$WORK/data/peer_$org/snapshots"
export CORE_OPERATIONS_LISTENADDRESS=127.0.0.1:$OPS
setsid nohup peer node start >> "$WORK/logs/peer_$org.log" 2>&1 &
echo $! > "$WORK/peer_$org.pid"
)
