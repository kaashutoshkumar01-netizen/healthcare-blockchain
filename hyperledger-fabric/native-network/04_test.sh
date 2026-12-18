#!/bin/bash
# End-to-end checks of the chaincode on the running Fabric network.
set -uo pipefail
source "$(dirname "$0")/env.sh"
"$HERE/identities.sh" P001 >/dev/null; "$HERE/identities.sh" P002 >/dev/null
HOSP_A="$ORG_A/users/User1@hospitala.example.com/msp"; HOSP_B="$ORG_B/users/User1@hospitalb.example.com/msp"
PAT1="$WORK/identities/patient-P001/msp"; PAT2="$WORK/identities/patient-P002/msp"
PASS=0; FAIL=0; LAST=""

inv() {   # inv <MSPID> <mspdir> <json>  -> sets LAST (payload or error text), returns 0 on success
  as_id "$1" "$2"
  local out; out=$(peer chaincode invoke -o localhost:7050 --tls --cafile "$ORDERER_CA" -C $CHANNEL -n $CC_NAME \
      --peerAddresses 127.0.0.1:7051 --tlsRootCertFiles "$PEER_TLS_CA" --waitForEvent --waitForEventTimeout 30s -c "$3" 2>&1)
  if echo "$out" | grep -q "status:200"; then
    LAST=$(echo "$out" | python3 -c 'import sys,re;t=sys.stdin.read();m=re.search(r"payload:\"(.*)\"\s*$",t,re.S|re.M);print(m.group(1).encode().decode("unicode_escape") if m else "")'); return 0
  fi
  LAST=$(echo "$out" | grep -o 'message:"[^"]*"\|Error:.*' | head -1); return 1
}
qry() { as_id "$1" "$2"; LAST=$(peer chaincode query -C $CHANNEL -n $CC_NAME -c "$3" 2>&1); }
ok()   { if eval "$2"; then PASS=$((PASS+1)); echo "  PASS  $1"; else FAIL=$((FAIL+1)); echo "  FAIL  $1   -> $LAST"; fi; }

echo "== real Fabric network: $(peer version | grep Version | head -1)"
inv HospitalAMSP "$HOSP_A" '{"function":"RegisterPatient","Args":["P001","[]"]}';              ok "HospitalA registers patient P001" '[ $? -eq 0 ]'
inv HospitalAMSP "$HOSP_A" '{"function":"RegisterPatient","Args":["P001","[]"]}';              ok "registering P001 twice is refused" '[ $? -ne 0 ] && echo "$LAST" | grep -q "already registered"'
qry HospitalAMSP "$HOSP_A" '{"function":"GetConsent","Args":["P001"]}';                        ok "consent v1, home hospital is HospitalAMSP" 'echo "$LAST" | grep -q "\"version\":1" && echo "$LAST" | grep -q "\"homeHospital\":\"HospitalAMSP\""'
inv HospitalAMSP "$HOSP_A" '{"function":"CreateMedicalRecord","Args":["P001","R1","QmCID123","sha256:abc"]}'; ok "HospitalA writes a record (home hospital)" '[ $? -eq 0 ]'
inv HospitalBMSP "$HOSP_B" '{"function":"CreateMedicalRecord","Args":["P001","R2","QmX","sha256:x"]}';       ok "HospitalB cannot write a record without consent" '[ $? -ne 0 ] && echo "$LAST" | grep -q "not approved"'
inv HospitalBMSP "$HOSP_B" '{"function":"RequestCrossBorderAccess","Args":["P001","HospitalB","R1"]}';       ok "HospitalB access before consent: allowed=false (returned, not thrown)" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":false"'
inv HospitalAMSP "$HOSP_A" '{"function":"GrantConsent","Args":["P001","HospitalB"]}';          ok "a hospital cannot grant consent for a patient" '[ $? -ne 0 ] && echo "$LAST" | grep -q "not patient P001"'
inv HospitalAMSP "$PAT2" '{"function":"GrantConsent","Args":["P001","HospitalB"]}';            ok "patient P002 cannot change P001's consent" '[ $? -ne 0 ] && echo "$LAST" | grep -q "not patient P001"'
inv HospitalAMSP "$PAT1" '{"function":"GrantConsent","Args":["P001","HospitalB"]}';            ok "patient P001 (certificate attribute patient.id) grants HospitalB" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"version\":2"'
inv HospitalBMSP "$HOSP_B" '{"function":"RequestCrossBorderAccess","Args":["P001","HospitalB","R1"]}';       ok "HospitalB access after consent: allowed=true with cid+hash" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":true" && echo "$LAST" | grep -q QmCID123'
inv HospitalBMSP "$HOSP_B" '{"function":"RequestCrossBorderAccess","Args":["P001","HospitalA","R1"]}';       ok "HospitalB cannot pretend to be HospitalA" '[ $? -ne 0 ] && echo "$LAST" | grep -q "cannot request access on behalf"'
inv HospitalAMSP "$PAT1" '{"function":"RevokeConsent","Args":["P001","HospitalB"]}';           ok "patient revokes HospitalB (version bumps to 3)" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"version\":3"'
inv HospitalBMSP "$HOSP_B" '{"function":"RequestCrossBorderAccess","Args":["P001","HospitalB","R1"]}';       ok "HospitalB denied again after revoke" '[ $? -eq 0 ] && echo "$LAST" | grep -q "\"allowed\":false"'
qry HospitalAMSP "$HOSP_A" '{"function":"GetAuditLog","Args":["P001"]}'
ACTIONS=$(echo "$LAST" | python3 -c 'import sys,json;print(",".join(sorted(e["action"] for e in json.load(sys.stdin))))' 2>/dev/null)
ok "audit log keeps every action incl. both denials: $ACTIONS" 'echo "$ACTIONS" | grep -q "ACCESS_DENIED,ACCESS_DENIED" && echo "$ACTIONS" | grep -q "GRANT_CONSENT" && echo "$ACTIONS" | grep -q "REVOKE_CONSENT" && echo "$ACTIONS" | grep -q "ACCESS_GRANTED"'
as_id HospitalAMSP "$HOSP_A"; H=$(peer channel getinfo -c $CHANNEL 2>&1 | grep -o '"height":[0-9]*' | head -1); echo "  ledger: $H blocks on the peer"
echo; echo "RESULT: $PASS passed, $FAIL failed"; [ "$FAIL" -eq 0 ]
