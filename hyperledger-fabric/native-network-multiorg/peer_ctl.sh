#!/bin/bash
# start or stop one hospital's peer: peer_ctl.sh start|stop <letter a..h>
source "$(dirname "$0")/env.sh"
cmd=$1; org=$2; i=$(idx "$org"); P=$(PEER_PORT "$org"); CCP=$((P + 1)); [ "$org" = "a" ] && CCP=15052; OPS=$((9444 + i)); DIR=$(PEERDIR "$org")
if [ "$cmd" = stop ]; then
  [ -f "$WORK/peer_$org.pid" ] && { kill -- "-$(cat "$WORK/peer_$org.pid")" 2>/dev/null || kill "$(cat "$WORK/peer_$org.pid")" 2>/dev/null; rm -f "$WORK/peer_$org.pid"; }
  fuser -k -n tcp $P >/dev/null 2>&1; sleep 1; exit 0
fi
if fuser -n tcp $P >/dev/null 2>&1; then echo "peer $org already running"; exit 0; fi
mkdir -p "$WORK/data/peer_$org/snapshots" "$WORK/logs"
(
export FABRIC_CFG_PATH="$WORK/cfg"
export CORE_PEER_ID=peer0.hospital$org CORE_PEER_ADDRESS=127.0.0.1:$P CORE_PEER_LISTENADDRESS=127.0.0.1:$P
export CORE_PEER_CHAINCODELISTENADDRESS=127.0.0.1:$CCP CORE_PEER_GOSSIP_BOOTSTRAP= CORE_PEER_GOSSIP_EXTERNALENDPOINT=127.0.0.1:$P
export CORE_PEER_LOCALMSPID=$(MSP "$org") CORE_PEER_MSPCONFIGPATH=$DIR/msp CORE_PEER_FILESYSTEMPATH=$WORK/data/peer_$org CORE_PEER_TLS_ENABLED=true
export CORE_PEER_TLS_CERT_FILE=$DIR/tls/server.crt CORE_PEER_TLS_KEY_FILE=$DIR/tls/server.key CORE_PEER_TLS_ROOTCERT_FILE=$DIR/tls/ca.crt
export CORE_LEDGER_SNAPSHOTS_ROOTDIR="$WORK/data/peer_$org/snapshots" CORE_OPERATIONS_LISTENADDRESS=127.0.0.1:$OPS
setsid nohup peer node start >> "$WORK/logs/peer_$org.log" 2>&1 &
echo $! > "$WORK/peer_$org.pid"
)
