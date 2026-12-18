#!/bin/bash
# One-time setup on Ubuntu 22.04/24.04 (VirtualBox VM). Needs internet. Installs Node.js 20, Python 3, and the project packages.
set -e
sudo apt-get update
sudo apt-get install -y curl git python3 build-essential
if ! command -v node >/dev/null || [ "$(node -v | cut -d. -f1 | tr -d v)" -lt 18 ]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi
cd "$(dirname "$0")"
npm install
npx hardhat compile
echo "Setup done. Node $(node -v), npm $(npm -v). Next: ./run_demo.sh  (or follow README.md)"
