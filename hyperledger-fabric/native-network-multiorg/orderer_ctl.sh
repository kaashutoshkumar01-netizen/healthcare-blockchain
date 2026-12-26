#!/bin/bash
# start or stop one Raft orderer node: orderer_ctl.sh start|stop <j>   (j = 0..NORDERERS-1)
source "$(dirname "$0")/env.sh"
cmd=$1; j=$2; D="$(ORD_DIR "$j")"; P=$(ORD_PORT "$j"); PID="$WORK/orderer_$j.pid"
if [ "$cmd" = stop ]; then
  [ -f "$PID" ] && { kill -- "-$(cat "$PID")" 2>/dev/null || kill "$(cat "$PID")" 2>/dev/null; rm -f "$PID"; }
  fuser -k -n tcp "$P" >/dev/null 2>&1; sleep 1; exit 0
fi
if fuser -n tcp "$P" >/dev/null 2>&1; then echo "orderer $j already running"; exit 0; fi
mkdir -p "$WORK/data/orderer_$j" "$WORK/logs"
(
export FABRIC_CFG_PATH="$WORK/fabric/config"
export ORDERER_GENERAL_LISTENADDRESS=127.0.0.1 ORDERER_GENERAL_LISTENPORT=$P
export ORDERER_GENERAL_LOCALMSPID=OrdererMSP ORDERER_GENERAL_LOCALMSPDIR=$D/msp ORDERER_GENERAL_BOOTSTRAPMETHOD=none
export ORDERER_GENERAL_TLS_ENABLED=true ORDERER_GENERAL_TLS_PRIVATEKEY=$D/tls/server.key ORDERER_GENERAL_TLS_CERTIFICATE=$D/tls/server.crt ORDERER_GENERAL_TLS_ROOTCAS=$D/tls/ca.crt
export ORDERER_GENERAL_CLUSTER_CLIENTCERTIFICATE=$D/tls/server.crt ORDERER_GENERAL_CLUSTER_CLIENTPRIVATEKEY=$D/tls/server.key ORDERER_GENERAL_CLUSTER_ROOTCAS=$D/tls/ca.crt
export ORDERER_CHANNELPARTICIPATION_ENABLED=true ORDERER_ADMIN_TLS_ENABLED=true ORDERER_ADMIN_TLS_CERTIFICATE=$D/tls/server.crt ORDERER_ADMIN_TLS_PRIVATEKEY=$D/tls/server.key
export ORDERER_ADMIN_TLS_ROOTCAS=$D/tls/ca.crt ORDERER_ADMIN_TLS_CLIENTROOTCAS=$D/tls/ca.crt ORDERER_ADMIN_LISTENADDRESS=127.0.0.1:$(ORD_ADMIN_PORT "$j")
export ORDERER_FILELEDGER_LOCATION=$WORK/data/orderer_$j/ledger ORDERER_CONSENSUS_WALDIR=$WORK/data/orderer_$j/wal ORDERER_CONSENSUS_SNAPDIR=$WORK/data/orderer_$j/snap ORDERER_OPERATIONS_LISTENADDRESS=127.0.0.1:$((9460 + j))
setsid nohup orderer >> "$WORK/logs/orderer_$j.log" 2>&1 &
echo $! > "$PID"
)
