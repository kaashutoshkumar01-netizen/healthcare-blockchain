#!/bin/bash
# Binaries (official Fabric release), crypto material for NORDERERS orderers and NORGS hospitals, and the channel genesis block.
set -euo pipefail
source "$(dirname "$0")/env.sh"
chmod +x "$HERE"/*.sh "$HERE"/builder/bin/* 2>/dev/null || true   # a zip download can drop the execute bits
mkdir -p "$WORK"; cd "$WORK"
if [ ! -x fabric/bin/peer ]; then
  echo "downloading Fabric $FABRIC_VERSION binaries from GitHub..."
  curl -sSL -o fabric.tgz "https://github.com/hyperledger/fabric/releases/download/v$FABRIC_VERSION/hyperledger-fabric-linux-amd64-$FABRIC_VERSION.tar.gz"
  mkdir -p fabric && tar xzf fabric.tgz -C fabric
fi
rm -rf crypto cfg channel.block; mkdir -p cfg
export NORGS NORDERERS
python3 - "$WORK" "$HERE/builder" <<'PY'
import os, sys, re
work, builder = sys.argv[1], sys.argv[2]
n, no = int(os.environ["NORGS"]), int(os.environ["NORDERERS"])
L = "abcdefgh"[:n]
# ---- cryptogen config
c = ["OrdererOrgs:", "  - Name: Orderer", "    Domain: example.com", "    EnableNodeOUs: true", "    Specs:"]
for j in range(no):
    c += [f"      - Hostname: {'orderer' if j == 0 else 'orderer%d' % (j + 1)}", "        SANS: [localhost, 127.0.0.1]"]
c.append("PeerOrgs:")
for l in L:
    c += [f"  - Name: Hospital{l.upper()}", f"    Domain: hospital{l}.example.com", "    EnableNodeOUs: true",
          "    Template: {Count: 1, SANS: [localhost, 127.0.0.1]}", "    Users: {Count: 1}"]
open(work + "/cfg/crypto-config.yaml", "w").write("\n".join(c) + "\n")
# ---- configtx
ordhost = lambda j: "orderer" if j == 0 else "orderer%d" % (j + 1)
t = ["Organizations:", "  - &OrdererOrg", "    Name: OrdererOrg", "    ID: OrdererMSP",
     "    MSPDir: crypto/ordererOrganizations/example.com/msp", "    Policies:",
     "      Readers: {Type: Signature, Rule: \"OR('OrdererMSP.member')\"}",
     "      Writers: {Type: Signature, Rule: \"OR('OrdererMSP.member')\"}",
     "      Admins: {Type: Signature, Rule: \"OR('OrdererMSP.admin')\"}",
     "    OrdererEndpoints: [" + ", ".join('"localhost:%d"' % (7050 + 10 * j) for j in range(no)) + "]"]
for l in L:
    M = f"Hospital{l.upper()}MSP"
    t += [f"  - &Hospital{l.upper()}", f"    Name: {M}", f"    ID: {M}", f"    MSPDir: crypto/peerOrganizations/hospital{l}.example.com/msp", "    Policies:",
          f"      Readers: {{Type: Signature, Rule: \"OR('{M}.admin','{M}.peer','{M}.client')\"}}",
          f"      Writers: {{Type: Signature, Rule: \"OR('{M}.admin','{M}.client')\"}}",
          f"      Admins: {{Type: Signature, Rule: \"OR('{M}.admin')\"}}",
          f"      Endorsement: {{Type: Signature, Rule: \"OR('{M}.peer')\"}}"]
t += ["Capabilities:", "  Channel: &ChannelCapabilities {V2_0: true}", "  Orderer: &OrdererCapabilities {V2_0: true}", "  Application: &ApplicationCapabilities {V2_5: true}",
      "Application: &ApplicationDefaults", "  Organizations:", "  Policies:",
      "    Readers: {Type: ImplicitMeta, Rule: \"ANY Readers\"}", "    Writers: {Type: ImplicitMeta, Rule: \"ANY Writers\"}",
      "    Admins: {Type: ImplicitMeta, Rule: \"ANY Admins\"}", "    LifecycleEndorsement: {Type: ImplicitMeta, Rule: \"ANY Endorsement\"}",
      "    Endorsement: {Type: ImplicitMeta, Rule: \"ANY Endorsement\"}", "  Capabilities: *ApplicationCapabilities",
      "Orderer: &OrdererDefaults", "  Addresses: [" + ", ".join('"localhost:%d"' % (7050 + 10 * j) for j in range(no)) + "]",
      "  BatchTimeout: 500ms", "  BatchSize: {MaxMessageCount: 10, AbsoluteMaxBytes: 99 MB, PreferredMaxBytes: 512 KB}",
      "  OrdererType: etcdraft", "  EtcdRaft:", "    Consenters:"]
for j in range(no):
    p = f"crypto/ordererOrganizations/example.com/orderers/{ordhost(j)}.example.com/tls/server.crt"
    t += ["      - Host: localhost", f"        Port: {7050 + 10 * j}", f"        ClientTLSCert: {p}", f"        ServerTLSCert: {p}"]
t += ["  Organizations:", "  Policies:", "    Readers: {Type: ImplicitMeta, Rule: \"ANY Readers\"}", "    Writers: {Type: ImplicitMeta, Rule: \"ANY Writers\"}",
      "    Admins: {Type: ImplicitMeta, Rule: \"MAJORITY Admins\"}", "    BlockValidation: {Type: ImplicitMeta, Rule: \"ANY Writers\"}",
      "  Capabilities: *OrdererCapabilities", "Channel: &ChannelDefaults", "  Policies:",
      "    Readers: {Type: ImplicitMeta, Rule: \"ANY Readers\"}", "    Writers: {Type: ImplicitMeta, Rule: \"ANY Writers\"}",
      "    Admins: {Type: ImplicitMeta, Rule: \"MAJORITY Admins\"}", "  Capabilities: *ChannelCapabilities", "Profiles:", "  HealthChannel:",
      "    <<: *ChannelDefaults", "    Orderer:", "      <<: *OrdererDefaults", "      Organizations: [*OrdererOrg]", "    Application:",
      "      <<: *ApplicationDefaults", "      Organizations: [" + ", ".join("*Hospital" + l.upper() for l in L) + "]"]
open(work + "/cfg/configtx.yaml", "w").write("\n".join(t) + "\n")
PY
cryptogen generate --config="$WORK/cfg/crypto-config.yaml" --output=crypto
cp fabric/config/core.yaml cfg/core.yaml
python3 - "$WORK" "$HERE/builder" <<'PY'
import sys, re
work, builder = sys.argv[1], sys.argv[2]
p = work + "/cfg/core.yaml"; s = open(p).read()
s = re.sub(r"externalBuilders:\n(?:[ ]+(?:- name|path|propagateEnvironment|- CHAINCODE_AS)[^\n]*\n)+",
           "externalBuilders:\n       - name: ccaas\n         path: " + builder + "\n         propagateEnvironment:\n           - CHAINCODE_AS_A_SERVICE_BUILDER_CONFIG\n", s, count=1)
open(p, "w").write(s)
PY
ln -sfn "$WORK/crypto" cfg/crypto
FABRIC_CFG_PATH="$WORK/cfg" configtxgen -profile HealthChannel -outputBlock channel.block -channelID $CHANNEL
echo "setup done: $NORGS hospitals, $NORDERERS orderers, a write needs $POLICY_K hospitals"
