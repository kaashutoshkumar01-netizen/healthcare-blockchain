#!/bin/bash
# N-hospital checks: majority endorsement, minority rejected, every peer holds the same ledger,
# peers and orderer nodes can fail without stopping the network, and a restarted node catches up.
set -uo pipefail
source "$(dirname "$0")/env.sh"
PATID="P$(date +%s)"
"$HERE/identities.sh" $PATID >/dev/null
PAT1="$WORK/identities/patient-$PATID/msp"
PASS=0; FAIL=0; LAST=""; ORD_J=0       # ORD_J = the orderer node the client talks to
peer_args() { local a=(); for o in "$@"; do a+=(--peerAddresses "$(PEER_ADDR "$o")" --tlsRootCertFiles "$(PEER_TLS_CA "$o")"); done; echo "${a[@]}"; }
MAJ=("${ORGS[@]:0:$POLICY_K}")
inv() {   # inv <home org letter> <msp dir> <json> [endorsing org letters...]  (default: the first POLICY_K hospitals)
  local org=$1 msp=$2 json=$3; shift 3; local who=("$@"); [ ${#who[@]} -eq 0 ] && who=("${MAJ[@]}")
  as_org "$org" "$msp"
  local out; out=$(peer chaincode invoke -o "$(ORD_ADDR $ORD_J)" --tls --cafile "$ORDERER_CA" -C $CHANNEL -n $CC_NAME $(peer_args "${who[@]}") --waitForEvent --waitForEventTimeout 25s -c "$json" 2>&1)
  if echo "$out" | grep -q "Chaincode invoke successful"; then LAST=$(echo "$out" | python3 -c 'import sys,re;t=sys.stdin.read();m=re.search(r"payload:\"(.*)\"\s*$",t,re.S|re.M);print(m.group(1).encode().decode("unicode_escape") if m else "")'); return 0; fi
  LAST=$(echo "$out" | grep -o 'message:"[^"]*"\|Error:.*\|ENDORSEMENT_POLICY_FAILURE\|timed out[^"]*' | head -1); return 1
}
qry() { as_org "$1" "$(USER1 "$1")"; LAST=$(peer chaincode query -C $CHANNEL -n $CC_NAME -c "$2" 2>&1); }
height() { as_org "$1" "$(ADMIN "$1")"; peer channel getinfo -c $CHANNEL 2>&1 | grep -o '"height":[0-9]*' | head -1 | cut -d: -f2; }
ok() { if eval "$2"; then PASS=$((PASS+1)); echo "  PASS  $1"; else FAIL=$((FAIL+1)); echo "  FAIL  $1   -> $LAST"; fi; }
same_height() {  # all given orgs report the same block height
  local h="" x; for o in "$@"; do x=$(height "$o"); [ -z "$x" ] && { LAST="no height from $o"; return 1; }; [ -z "$h" ] && h=$x; [ "$x" != "$h" ] && { LAST="$o=$x vs $h"; return 1; }; done; H=$h; return 0; }
J() { printf '{"function":"%s","Args":%s}' "$1" "$2"; }
LAST_ORG=${ORGS[$((NORGS-1))]}; FIRST=a; LASTU=$(up "$LAST_ORG")

echo "== $NORGS real peers (one per hospital) + $NORDERERS Raft orderers; a write needs $POLICY_K hospitals: $(peer version | grep Version | head -1)"
inv a "$(USER1 a)" "$(J RegisterPatient "[\"$PATID\",\"[]\"]")";  ok "write endorsed by $POLICY_K hospitals is committed" '[ $? -eq 0 ]'
MIN=("${ORGS[@]:0:$((POLICY_K-1))}")
inv a "$(USER1 a)" "$(J RecordEvent '["TEST_MINORITY","{}"]')" "${MIN[@]}"; ok "write endorsed by only $((POLICY_K-1)) hospital(s) is REJECTED" '[ $? -ne 0 ]'
qry "$LAST_ORG" "$(J GetConsent "[\"$PATID\"]")"; ok "Hospital$LASTU's own peer returns what HospitalA's client wrote" 'echo "$LAST" | grep -q "\"homeHospital\":\"HospitalAMSP\""'
qry a "$(J GetEvents '["TEST_MINORITY"]')"; ok "the rejected write left no trace" '[ "$(echo "$LAST" | tr -d " \n")" = "[]" ]'
inv a "$(USER1 a)" "$(J CreateMedicalRecord "[\"$PATID\",\"R1\",\"QmCID123\",\"sha256:abc\"]")"; ok "HospitalA writes a record" '[ $? -eq 0 ]'
REQ="$(J RequestCrossBorderAccess "[\"$PATID\",\"Hospital$LASTU\",\"R1\"]")"
inv "$LAST_ORG" "$(USER1 "$LAST_ORG")" "$REQ"; ok "Hospital$LASTU before consent: allowed=false" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":false"'
inv a "$PAT1" "$(J GrantConsent "[\"$PATID\",\"Hospital$LASTU\"]")"; ok "patient grants Hospital$LASTU" '[ $? -eq 0 ]'
inv "$LAST_ORG" "$(USER1 "$LAST_ORG")" "$REQ"; ok "Hospital$LASTU after consent: allowed=true, sees cid and hash" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":true" && echo "$LAST" | grep -q QmCID123'
inv a "$PAT1" "$(J RevokeConsent "[\"$PATID\",\"Hospital$LASTU\"]")"; ok "patient revokes Hospital$LASTU" '[ $? -eq 0 ]'
inv "$LAST_ORG" "$(USER1 "$LAST_ORG")" "$REQ"; ok "Hospital$LASTU denied again after revoke" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":false"'
sleep 3; same_height "${ORGS[@]}"; ok "all $NORGS peers hold the same number of blocks (${H:-?})" '[ $? -eq 0 ]'

# ---- peer failures: with a majority policy the network survives the loss of a minority of hospitals
NDOWN=$((NORGS - POLICY_K)); DOWN=("${ORGS[@]:$POLICY_K}"); UPS=("${ORGS[@]:0:$POLICY_K}")
for o in "${DOWN[@]}"; do "$HERE/peer_ctl.sh" stop "$o"; done; sleep 2
inv a "$(USER1 a)" "$(J RecordEvent '["PEERS_DOWN_STILL_OK","{}"]')" "${UPS[@]}"; ok "with $NDOWN hospital peer(s) DOWN the remaining $POLICY_K still commit writes" '[ $? -eq 0 ]'
"$HERE/peer_ctl.sh" stop "${UPS[$((POLICY_K-1))]}"; sleep 2
inv a "$(USER1 a)" "$(J RecordEvent '["TOO_MANY_DOWN","{}"]')" "${UPS[@]:0:$((POLICY_K-1))}"; ok "with one more hospital down (fewer than $POLICY_K up) writes are refused" '[ $? -ne 0 ]'
for o in "${DOWN[@]}" "${UPS[$((POLICY_K-1))]}"; do "$HERE/peer_ctl.sh" start "$o"; done; sleep 10
inv a "$(USER1 a)" "$(J RecordEvent '["PEERS_BACK","{}"]')"; ok "after the peers restart, writes work again" '[ $? -eq 0 ]'
sleep 8; same_height "${ORGS[@]}"; ok "restarted peers caught up to the same height (${H:-?})" '[ $? -eq 0 ]'

# ---- orderer failures (Raft needs a majority of orderer nodes)
if [ "$NORDERERS" -ge 3 ]; then
  "$HERE/orderer_ctl.sh" stop 0; sleep 6; ORD_J=1
  inv a "$(USER1 a)" "$(J RecordEvent '["ORDERER0_DOWN","{}"]')"; ok "orderer node 1 DOWN: the other $((NORDERERS-1)) elect a leader and writes still commit" '[ $? -eq 0 ]'
  "$HERE/orderer_ctl.sh" stop 1; sleep 5; ORD_J=2
  inv a "$(USER1 a)" "$(J RecordEvent '["ORDERERS_MINORITY","{}"]')"; ok "only 1 of $NORDERERS orderer nodes left (no Raft majority): writes are refused" '[ $? -ne 0 ]'
  "$HERE/orderer_ctl.sh" start 0; "$HERE/orderer_ctl.sh" start 1; sleep 12; ORD_J=0
  inv a "$(USER1 a)" "$(J RecordEvent '["ORDERERS_BACK","{}"]')"; ok "orderer nodes restarted: writes work again" '[ $? -eq 0 ]'
  sleep 4; same_height "${ORGS[@]}"; ok "all peers still agree on the height (${H:-?})" '[ $? -eq 0 ]'
fi
echo; echo "RESULT: $PASS passed, $FAIL failed"; [ "$FAIL" -eq 0 ]
