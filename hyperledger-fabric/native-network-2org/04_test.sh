#!/bin/bash
# Two-organisation checks: both hospitals must endorse, both peers hold the same ledger, and a down peer is visible.
set -uo pipefail
source "$(dirname "$0")/env.sh"
PATID="P$(date +%s)"   # a new patient id each run, so the test can be repeated on the same ledger
"$HERE/identities.sh" $PATID >/dev/null
PAT1="$WORK/identities/patient-$PATID/msp"
PASS=0; FAIL=0; LAST=""
BOTH=(--peerAddresses $PEER_A_ADDR --tlsRootCertFiles "$PEER_A_TLS_CA" --peerAddresses $PEER_B_ADDR --tlsRootCertFiles "$PEER_B_TLS_CA")
ONLY_A=(--peerAddresses $PEER_A_ADDR --tlsRootCertFiles "$PEER_A_TLS_CA")
inv() {   # inv <a|b> <mspdir> <json> [peer args...]  (default: endorsed by both hospitals)
  local org=$1 msp=$2 json=$3; shift 3; local args=("$@"); [ ${#args[@]} -eq 0 ] && args=("${BOTH[@]}")
  if [ "$org" = a ]; then as_a "$msp"; else as_b "$msp"; fi
  local out; out=$(peer chaincode invoke -o localhost:7050 --tls --cafile "$ORDERER_CA" -C $CHANNEL -n $CC_NAME "${args[@]}" --waitForEvent --waitForEventTimeout 20s -c "$json" 2>&1)
  if echo "$out" | grep -q "status:200"; then LAST=$(echo "$out" | python3 -c 'import sys,re;t=sys.stdin.read();m=re.search(r"payload:\"(.*)\"\s*$",t,re.S|re.M);print(m.group(1).encode().decode("unicode_escape") if m else "")'); return 0; fi
  LAST=$(echo "$out" | grep -o 'message:"[^"]*"\|Error:.*\|ENDORSEMENT_POLICY_FAILURE\|timed out[^"]*' | head -1); return 1
}
qry() { if [ "$1" = a ]; then as_a "$USER_A"; else as_b "$USER_B"; fi; LAST=$(peer chaincode query -C $CHANNEL -n $CC_NAME -c "$2" 2>&1); }
height() { if [ "$1" = a ]; then as_a "$ADMIN_A"; else as_b "$ADMIN_B"; fi; peer channel getinfo -c $CHANNEL 2>&1 | grep -o '"height":[0-9]*' | head -1 | cut -d: -f2; }
ok() { if eval "$2"; then PASS=$((PASS+1)); echo "  PASS  $1"; else FAIL=$((FAIL+1)); echo "  FAIL  $1   -> $LAST"; fi; }

echo "== two real peers, one per hospital: $(peer version | grep Version | head -1)"
J() { printf '{"function":"%s","Args":%s}' "$1" "$2"; }   # J Function '["arg1","arg2"]'
inv a "$USER_A" "$(J RegisterPatient "[\"$PATID\",\"[]\"]")";   ok "write endorsed by BOTH hospitals is committed" '[ $? -eq 0 ]'
inv a "$USER_A" "$(J RecordEvent '["TEST_ONLY_A","{}"]')" "${ONLY_A[@]}"; ok "write endorsed by HospitalA alone is REJECTED (policy needs both)" '[ $? -ne 0 ]'
qry b "$(J GetConsent "[\"$PATID\"]")";   ok "HospitalB's own peer returns what HospitalA's client wrote" 'echo "$LAST" | grep -q "\"homeHospital\":\"HospitalAMSP\""'
qry a "$(J GetEvents '["TEST_ONLY_A"]')";   ok "the rejected write left no trace on HospitalA's ledger" '[ "$(echo "$LAST" | tr -d " \n")" = "[]" ]'
inv a "$USER_A" "$(J CreateMedicalRecord "[\"$PATID\",\"R1\",\"QmCID123\",\"sha256:abc\"]")"; ok "HospitalA writes a record" '[ $? -eq 0 ]'
REQ="$(J RequestCrossBorderAccess "[\"$PATID\",\"HospitalB\",\"R1\"]")"
inv b "$USER_B" "$REQ"; ok "HospitalB before consent: allowed=false" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":false"'
inv a "$PAT1" "$(J GrantConsent "[\"$PATID\",\"HospitalB\"]")"; ok "patient grants HospitalB" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"approvedHospitals\":\[\"HospitalB\"\]"'
inv b "$USER_B" "$REQ"; ok "HospitalB after consent: allowed=true, sees cid and hash" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":true" && echo "$LAST" | grep -q QmCID123'
inv a "$PAT1" "$(J RevokeConsent "[\"$PATID\",\"HospitalB\"]")"; ok "patient revokes HospitalB" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"approvedHospitals\":\[\]"'
inv b "$USER_B" "$REQ"; ok "HospitalB denied again after revoke" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":false"'
sleep 2; HA=$(height a); HB=$(height b)
LAST="A=$HA B=$HB"; ok "both peers hold the same number of blocks ($HA)" '[ -n "$HA" ] && [ "$HA" = "$HB" ]'
# availability cost of requiring both hospitals
"$HERE/peer_ctl.sh" stop b; sleep 2
inv a "$USER_A" "$(J RecordEvent '["DURING_B_DOWN","{}"]')";                    ok "with HospitalB's peer DOWN, a both-hospitals write cannot be made (availability cost)" '[ $? -ne 0 ]'
inv a "$USER_A" "$(J RecordEvent '["A_ONLY_WHILE_B_DOWN","{}"]')" "${ONLY_A[@]}"; ok "a HospitalA-only write is also refused by the policy while B is down" '[ $? -ne 0 ]'
"$HERE/peer_ctl.sh" start b; sleep 8
inv a "$USER_A" "$(J RecordEvent '["AFTER_B_BACK","{}"]')";                      ok "after HospitalB's peer restarts, writes work again" '[ $? -eq 0 ]'
sleep 3; HA=$(height a); HB=$(height b); LAST="A=$HA B=$HB"; ok "HospitalB's peer caught up to the same height ($HA)" '[ -n "$HA" ] && [ "$HA" = "$HB" ]'
echo; echo "RESULT: $PASS passed, $FAIL failed"; [ "$FAIL" -eq 0 ]
