#!/bin/bash
# Benchmark of the two-organisation network. usage: ./05_measure.sh > FABRIC_BENCHMARK.md   (optional: N_SEQ=60 N_CONC=20 CLIENTS="4 8")
set -uo pipefail
source "$(dirname "$0")/env.sh"
as_a "$USER_A"
export ORDERER_CA CHANNEL CC_NAME PEER_A_ADDR PEER_A_TLS_CA PEER_B_ADDR PEER_B_TLS_CA
python3 "$HERE/measure.py"
