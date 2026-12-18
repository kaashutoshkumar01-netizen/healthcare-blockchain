#!/bin/bash
# UNTESTED by the reviewer (no Docker available). Run on Ubuntu with Docker, Go, Node and fabric-samples installed.
# Deploys the JavaScript chaincode (the one backend/blockchain_client.py calls) on channel healthcare-channel.
set -e
cd ~/fabric-samples/test-network
./network.sh down
./network.sh up createChannel -c healthcare-channel -ca        # -ca starts Fabric CAs (needed for patient certificates)
./network.sh deployCC \
  -c healthcare-channel \
  -ccn healthcare \
  -ccl javascript \
  -ccp ~/healthcare-blockchain/hyperledger-fabric/chaincode/healthcare \
  -ccep "OR('Org1MSP.peer','Org2MSP.peer')"
echo "Org1 = Hospital A, Org2 = Hospital B in this test network. Approved-hospital names in consent are 'Org1' and 'Org2'."
