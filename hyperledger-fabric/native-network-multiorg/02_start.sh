#!/bin/bash
# NORDERERS Raft orderer nodes and NORGS peers (one per hospital, each with its own ledger and MSP), all joined to the channel.
set -euo pipefail
source "$(dirname "$0")/env.sh"
"$HERE/stop.sh" >/dev/null 2>&1 || true
rm -rf "$WORK/data"; mkdir -p "$WORK/data" "$WORK/logs"; rm -f "$WORK"/logs/*.log
cd "$WORK"
for ((j = 0; j < NORDERERS; j++)); do "$HERE/orderer_ctl.sh" start $j; done
sleep 4
for o in "${ORGS[@]}"; do "$HERE/peer_ctl.sh" start "$o"; done
sleep 6
for ((j = 0; j < NORDERERS; j++)); do
  D="$(ORD_DIR $j)"
  osnadmin channel join --channelID $CHANNEL --config-block "$WORK/channel.block" -o 127.0.0.1:$(ORD_ADMIN_PORT $j) --ca-file $D/tls/ca.crt --client-cert $D/tls/server.crt --client-key $D/tls/server.key
done
sleep 5
for o in "${ORGS[@]}"; do as_org "$o" "$(ADMIN "$o")"; peer channel join -b "$WORK/channel.block"; done
sleep 3
for o in "${ORGS[@]}"; do as_org "$o" "$(ADMIN "$o")"; echo "Hospital$(up "$o") peer channels:"; peer channel list; done
