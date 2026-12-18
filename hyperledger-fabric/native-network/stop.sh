#!/bin/bash
source "$(dirname "$0")/env.sh"
# each service was started with setsid, so its pid is also its process-group id: kill the whole group (incl. node children)
for f in orderer peer cc; do
  if [ -f "$WORK/$f.pid" ]; then kill -- "-$(cat "$WORK/$f.pid")" 2>/dev/null || kill "$(cat "$WORK/$f.pid")" 2>/dev/null; rm -f "$WORK/$f.pid"; fi
done
fuser -k 9999/tcp >/dev/null 2>&1 || true   # chaincode server port
echo stopped
