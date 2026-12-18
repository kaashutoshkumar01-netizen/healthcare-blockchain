#!/bin/bash
# Starts everything in the background and loads the Kaggle healthcare rows:  ./run_demo.sh [number_of_rows]
# For the live "blockchain terminal" look, run `npx hardhat node` yourself in its own terminal instead (see README).
cd "$(dirname "$0")"; N="${1:-40}"; mkdir -p out
pkill -f "hardhat node" 2>/dev/null; pkill -f "python3 server.py" 2>/dev/null; sleep 1
nohup npx hardhat node > out/hardhat-node.log 2>&1 &
sleep 6
npx hardhat run scripts/deploy.js --network localhost
N=$N npx hardhat run scripts/load_kaggle_data.js --network localhost
WATCH=1 nohup npx hardhat run scripts/export_ledger.js --network localhost > out/export.log 2>&1 &
sleep 3
HOST="${HOST:-127.0.0.1}" nohup python3 server.py > out/server.log 2>&1 &
sleep 1
echo; echo "Ledger page: http://localhost:5000   (blockchain node log: out/hardhat-node.log)"
echo "Terminal ledger: npm run ledger      Merkle proof: npm run merkle      Tamper demo: npm run tamper"
