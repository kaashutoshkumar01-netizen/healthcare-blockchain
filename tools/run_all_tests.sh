#!/usr/bin/env bash
# tools/run_all_tests.sh                    -> whole suite; the 4 live-Fabric tests are skipped on purpose (they write PERMANENT records)
# LIVE_FABRIC_TEST=1 tools/run_all_tests.sh -> builds a THROWAWAY 5-hospital Fabric network on shifted ports (default +20000, its own
#                                              folder ~/fab-test), runs the 4 live tests there, stops it again. Your live network is never touched.
set -uo pipefail
cd "$(dirname "$0")/.."
source venv/bin/activate 2>/dev/null || true
[ -f /tmp/hmac.key ] || { head -c 32 /dev/urandom > /tmp/hmac.key; chmod 600 /tmp/hmac.key; }
export HEALTHCARE_SECRET_KEY=test-secret-key-for-ci-0123456789abcdef PATIENT_RECORD_HMAC_KEY_FILE=/tmp/hmac.key
if [ "${LIVE_FABRIC_TEST:-0}" != 1 ]; then exec python -m pytest backend/ -q "$@"; fi

die(){ echo "STOP: $*"; exit 1; }
NET="$PWD/hyperledger-fabric/native-network-multiorg"
grep -q PORT_OFFSET "$NET/env.sh" && grep -q PORT_OFFSET "$NET/stop.sh" || die "the Fabric scripts are not port-offset patched yet; this mode would use your LIVE ports. Refusing."
TW="${FABRIC_TEST_WORK:-$HOME/fab-test}"; OFF="${FABRIC_TEST_PORT_OFFSET:-20000}"; N=5; NO=3
BINSRC="${FABRIC_BIN_SRC:-$HOME/fab/fabric}"
[ "$OFF" -ge 5000 ] || die "port offset must be >= 5000"
case "$(realpath -m "$TW")" in "$(realpath -m "$HOME/fab")"|"$(realpath -m "$HOME/fab")"/*|"$PWD"|"$PWD"/*) die "test folder must not be your live network or the project folder";; esac
[ -n "$(ls -A "$TW/data" 2>/dev/null)" ] && echo "(re-using $TW; its own data will be replaced)"
ports(){ for i in $(seq 0 $((N-1))); do echo $((7051+OFF+1000*i)) $((7052+OFF+1000*i)) $((9999+OFF-i)) $((9444+OFF+i)); done; for j in $(seq 0 $((NO-1))); do echo $((7050+OFF+10*j)) $((7053+OFF+10*j)) $((9460+OFF+j)); done; }
AVAIL=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo); MIN="${FABRIC_TEST_MIN_MB:-2000}"
[ "$AVAIL" -ge "$MIN" ] || die "only ${AVAIL} MB RAM available, the throwaway network needs about ${MIN} MB. Starting it now could make Linux kill your live services. Free memory first (or give the VM more RAM)."
for p in $(ports); do ss -ltnH "sport = :$p" | grep -q . && die "port $p is busy (offset $OFF collides with something); set FABRIC_TEST_PORT_OFFSET=<other>"; done
snap(){ ss -ltnpH | awk '{print $4, $NF}' | grep -E ':(7050|7060|7070|17050|[0-9]+051|18545|18546|18547|8600|8001)\b' | sort; }
BEFORE=$(snap)

export WORK="$TW" NORGS=$N NORDERERS=$NO PORT_OFFSET=$OFF POLICY_K=$((N/2+1))
mkdir -p "$TW"
[ -x "$TW/fabric/bin/peer" ] || { [ -x "$BINSRC/bin/peer" ] && cp -a "$BINSRC" "$TW/fabric" && echo "reused Fabric binaries from $BINSRC"; }
teardown(){ echo "== stopping the throwaway network"; ( export WORK="$TW" NORGS=$N NORDERERS=$NO PORT_OFFSET=$OFF; "$NET/stop.sh" ) >/dev/null 2>&1; }
trap teardown EXIT
echo "== building throwaway network: $N hospitals, $NO orderers, ports +$OFF, folder $TW"
"$NET/01_setup.sh" >"$TW/setup.log" 2>&1 && "$NET/02_start.sh" >"$TW/start.log" 2>&1 && "$NET/03_deploy.sh" >"$TW/deploy.log" 2>&1 || die "network build failed, see $TW/{setup,start,deploy}.log"

echo "== running the 4 live tests against it"
for v in $(env | grep -o '^FABRIC_[A-Za-z0-9_]*\|^HARDHAT_MIRROR'); do unset "$v"; done
export HEALTHCARE_FABRIC_INTEGRATION=true FABRIC_ALL_PAIRS=1 FABRIC_WORK="$TW" FABRIC_NORGS=$N FABRIC_NORDERERS=$NO FABRIC_PORT_OFFSET=$OFF
python -m pytest backend/test_fabric_all_pairs.py backend/test_fabric_dataset.py -q -rs "$@"; RC=$?
teardown; trap - EXIT
AFTER=$(snap)
[ "$BEFORE" = "$AFTER" ] && echo "== your live listeners are unchanged (before == after)" || { echo "!! live listeners differ:"; diff <(echo "$BEFORE") <(echo "$AFTER"); }
exit $RC
