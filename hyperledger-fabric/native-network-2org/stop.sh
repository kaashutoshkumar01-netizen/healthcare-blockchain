#!/bin/bash
source "$(dirname "$0")/env.sh"
for f in orderer peer_a peer_b cc_a cc_b; do
  if [ -f "$WORK/$f.pid" ]; then kill -- "-$(cat "$WORK/$f.pid")" 2>/dev/null || kill "$(cat "$WORK/$f.pid")" 2>/dev/null; rm -f "$WORK/$f.pid"; fi
done
fuser -k 9999/tcp 9998/tcp >/dev/null 2>&1 || true
echo stopped
