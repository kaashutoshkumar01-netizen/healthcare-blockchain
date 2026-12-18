#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
"$HERE/stop.sh" >/dev/null 2>&1 || true
# Preserve existing orderer and peer ledger data across restarts.
# Never delete WORK/data during normal startup.
mkdir -p "$WORK/data/orderer" "$WORK/data/peer" "$WORK/logs"
cd "$WORK"

# ---- orderer (Raft, single node) ----
(
export FABRIC_CFG_PATH="$WORK/fabric/config"
export ORDERER_GENERAL_LISTENADDRESS=127.0.0.1 ORDERER_GENERAL_LISTENPORT=7050
export ORDERER_GENERAL_LOCALMSPID=OrdererMSP ORDERER_GENERAL_LOCALMSPDIR=$ORD/msp
export ORDERER_GENERAL_BOOTSTRAPMETHOD=none
export ORDERER_GENERAL_TLS_ENABLED=true ORDERER_GENERAL_TLS_PRIVATEKEY=$ORD/tls/server.key ORDERER_GENERAL_TLS_CERTIFICATE=$ORD/tls/server.crt ORDERER_GENERAL_TLS_ROOTCAS=$ORD/tls/ca.crt
export ORDERER_GENERAL_CLUSTER_CLIENTCERTIFICATE=$ORD/tls/server.crt ORDERER_GENERAL_CLUSTER_CLIENTPRIVATEKEY=$ORD/tls/server.key ORDERER_GENERAL_CLUSTER_ROOTCAS=$ORD/tls/ca.crt
export ORDERER_CHANNELPARTICIPATION_ENABLED=true
export ORDERER_ADMIN_TLS_ENABLED=true ORDERER_ADMIN_TLS_CERTIFICATE=$ORD/tls/server.crt ORDERER_ADMIN_TLS_PRIVATEKEY=$ORD/tls/server.key ORDERER_ADMIN_TLS_ROOTCAS=$ORD/tls/ca.crt ORDERER_ADMIN_TLS_CLIENTROOTCAS=$ORD/tls/ca.crt ORDERER_ADMIN_LISTENADDRESS=127.0.0.1:7053
export ORDERER_FILELEDGER_LOCATION=$WORK/data/orderer/ledger ORDERER_CONSENSUS_WALDIR=$WORK/data/orderer/wal ORDERER_CONSENSUS_SNAPDIR=$WORK/data/orderer/snap
export ORDERER_OPERATIONS_LISTENADDRESS=127.0.0.1:9443
setsid nohup orderer > "$WORK/logs/orderer.log" 2>&1 &
echo $! > "$WORK/orderer.pid"
)
sleep 3

# ---- peer (HospitalA) ----
(
export FABRIC_CFG_PATH="$WORK/cfg"
export CORE_PEER_ID=peer0.hospitala CORE_PEER_ADDRESS=127.0.0.1:7051 CORE_PEER_LISTENADDRESS=127.0.0.1:7051
export CORE_PEER_CHAINCODELISTENADDRESS=127.0.0.1:7052 CORE_PEER_GOSSIP_BOOTSTRAP=127.0.0.1:7051 CORE_PEER_GOSSIP_EXTERNALENDPOINT=127.0.0.1:7051
export CORE_PEER_LOCALMSPID=HospitalAMSP CORE_PEER_MSPCONFIGPATH=$ORG_A/peers/peer0.hospitala.example.com/msp
export CORE_PEER_FILESYSTEMPATH=$WORK/data/peer CORE_PEER_TLS_ENABLED=true
export CORE_PEER_TLS_CERT_FILE=$ORG_A/peers/peer0.hospitala.example.com/tls/server.crt CORE_PEER_TLS_KEY_FILE=$ORG_A/peers/peer0.hospitala.example.com/tls/server.key CORE_PEER_TLS_ROOTCERT_FILE=$PEER_TLS_CA
export CORE_OPERATIONS_LISTENADDRESS=127.0.0.1:9444
setsid nohup peer node start > "$WORK/logs/peer.log" 2>&1 &
echo $! > "$WORK/peer.pid"
)
sleep 4

# ---- channel ----
osnadmin channel join --channelID $CHANNEL --config-block "$WORK/channel.block" -o 127.0.0.1:7053 \
  --ca-file $ORD/tls/ca.crt --client-cert $ORD/tls/server.crt --client-key $ORD/tls/server.key
sleep 2
as_id HospitalAMSP $ORG_A/users/Admin@hospitala.example.com/msp
peer channel join -b "$WORK/channel.block"
sleep 2
peer channel list
