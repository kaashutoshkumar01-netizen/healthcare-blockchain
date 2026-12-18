#!/bin/bash
# Prints the exports that make the FastAPI backend mirror its ledger onto this test network:
#   eval "$(./backend_env.sh)"  then start uvicorn as usual.
source "$(dirname "$0")/env.sh"
cat <<ENV
export FABRIC_MIRROR=1
export FABRIC_PEER_BIN=$WORK/fabric/bin/peer
export FABRIC_CFG_PATH=$WORK/cfg
export FABRIC_MSP_ID=HospitalAMSP
export FABRIC_MSP_DIR=$ORG_A/users/User1@hospitala.example.com/msp
export FABRIC_PEER_ADDR=127.0.0.1:7051
export FABRIC_PEER_TLS_CA=$PEER_TLS_CA
export FABRIC_ORDERER_ADDR=localhost:7050
export FABRIC_ORDERER_CA=$ORDERER_CA
ENV
