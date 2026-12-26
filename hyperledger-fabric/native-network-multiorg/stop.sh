#!/bin/bash
source "$(dirname "$0")/env.sh"
for f in "$WORK"/orderer_*.pid "$WORK"/peer_*.pid "$WORK"/cc_*.pid; do
  [ -f "$f" ] && { kill -- "-$(cat "$f")" 2>/dev/null || kill "$(cat "$f")" 2>/dev/null; rm -f "$f"; }
done
for ((i = 0; i < 8; i++)); do fuser -k $((9999 - i))/tcp $((7051 + 1000 * i))/tcp >/dev/null 2>&1 || true; done
for ((j = 0; j < 7; j++)); do fuser -k $((7050 + 10 * j))/tcp >/dev/null 2>&1 || true; done
echo stopped
