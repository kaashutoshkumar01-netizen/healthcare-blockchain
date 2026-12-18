#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/env.sh"
mkdir -p "$WORK"; cd "$WORK"
if [ ! -x fabric/bin/peer ]; then
  echo "downloading Fabric $FABRIC_VERSION binaries from GitHub..."
  curl -sSL -o fabric.tgz "https://github.com/hyperledger/fabric/releases/download/v$FABRIC_VERSION/hyperledger-fabric-linux-amd64-$FABRIC_VERSION.tar.gz"
  mkdir -p fabric && tar xzf fabric.tgz -C fabric
fi
if [ -e "$WORK/crypto" ] || [ -e "$WORK/channel.block" ]; then
  echo "Existing Fabric identities or channel block detected."
  echo "Refusing to overwrite existing network setup."
  exit 1
fi
mkdir -p cfg
cryptogen generate --config="$HERE/crypto-config.yaml" --output=crypto
# the NodeOU config.yaml cryptogen writes is reused for the attribute identities
cp fabric/config/core.yaml cfg/core.yaml
sed -i "s#rootDir: /var/hyperledger/production/snapshots#rootDir: $WORK/data/peer/snapshots#" cfg/core.yaml
python3 - "$WORK" "$HERE/builder" <<'PY'
import sys, re
work, builder = sys.argv[1], sys.argv[2]
p = work + "/cfg/core.yaml"
s = open(p).read()
s = re.sub(r"externalBuilders:\n(?:[ ]+(?:- name|path|propagateEnvironment|- CHAINCODE_AS)[^\n]*\n)+",
           "externalBuilders:\n       - name: ccaas\n         path: " + builder + "\n         propagateEnvironment:\n           - CHAINCODE_AS_A_SERVICE_BUILDER_CONFIG\n", s, count=1)
open(p, "w").write(s)
PY
grep -n "externalBuilders" -A4 cfg/core.yaml | head -6
# configtx.yaml paths are relative to $WORK
cp "$HERE/configtx.yaml" cfg/configtx.yaml
ln -sfn "$WORK/crypto" cfg/crypto   # configtx paths are relative to the config dir
FABRIC_CFG_PATH="$WORK/cfg" configtxgen -profile HealthChannel -outputBlock channel.block -channelID $CHANNEL
echo "setup done"
