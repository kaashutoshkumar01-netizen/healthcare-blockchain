#!/bin/bash
# One Raft orderer and TWO peers (one per hospital, each with its own ledger and MSP), both joined to the channel.
set -euo pipefail
source "$(dirname "$0")/env.sh"
"$HERE/stop.sh" >/dev/null 2>&1 || true
rm -rf "$WORK/data"; mkdir -p "$WORK/data/orderer" "$WORK/logs"; rm -f "$WORK"/logs/*.log
cd "$WORK"
(
export FABRIC_CFG_PATH="$WORK/fabric/config"
export ORDERER_GENERAL_LISTENADDRESS=127.0.0.1 ORDERER_GENERAL_LISTENPORT=7050
export ORDERER_GENERAL_LOCALMSPID=OrdererMSP ORDERER_GENERAL_LOCALMSPDIR=$ORD/msp ORDERER_GENERAL_BOOTSTRAPMETHOD=none
export ORDERER_GENERAL_TLS_ENABLED=true ORDERER_GENERAL_TLS_PRIVATEKEY=$ORD/tls/server.key ORDERER_GENERAL_TLS_CERTIFICATE=$ORD/tls/server.crt ORDERER_GENERAL_TLS_ROOTCAS=$ORD/tls/ca.crt
export ORDERER_GENERAL_CLUSTER_CLIENTCERTIFICATE=$ORD/tls/server.crt ORDERER_GENERAL_CLUSTER_CLIENTPRIVATEKEY=$ORD/tls/server.key ORDERER_GENERAL_CLUSTER_ROOTCAS=$ORD/tls/ca.crt
export ORDERER_CHANNELPARTICIPATION_ENABLED=true ORDERER_ADMIN_TLS_ENABLED=true ORDERER_ADMIN_TLS_CERTIFICATE=$ORD/tls/server.crt ORDERER_ADMIN_TLS_PRIVATEKEY=$ORD/tls/server.key
export ORDERER_ADMIN_TLS_ROOTCAS=$ORD/tls/ca.crt ORDERER_ADMIN_TLS_CLIENTROOTCAS=$ORD/tls/ca.crt ORDERER_ADMIN_LISTENADDRESS=127.0.0.1:7053
export ORDERER_FILELEDGER_LOCATION=$WORK/data/orderer/ledger ORDERER_CONSENSUS_WALDIR=$WORK/data/orderer/wal ORDERER_CONSENSUS_SNAPDIR=$WORK/data/orderer/snap ORDERER_OPERATIONS_LISTENADDRESS=127.0.0.1:9443
setsid nohup orderer > "$WORK/logs/orderer.log" 2>&1 &
echo $! > "$WORK/orderer.pid"
)
sleep 3
"$HERE/peer_ctl.sh" start a; "$HERE/peer_ctl.sh" start b
sleep 5
osnadmin channel join --channelID $CHANNEL --config-block "$WORK/channel.block" -o 127.0.0.1:7053 --ca-file $ORD/tls/ca.crt --client-cert $ORD/tls/server.crt --client-key $ORD/tls/server.key
sleep 2
as_a "$ADMIN_A"; peer channel join -b "$WORK/channel.block"
as_b "$ADMIN_B"; peer channel join -b "$WORK/channel.block"
sleep 2
as_a "$ADMIN_A"; echo "HospitalA peer channels:"; peer channel list
as_b "$ADMIN_B"; echo "HospitalB peer channels:"; peer channel list
