#!/bin/bash
# End to end: real FastAPI server -> Fabric peer -> orderer -> ledger. Needs the network from run_all.sh (running).
set -uo pipefail
source "$(dirname "$0")/env.sh"
BACKEND="$HERE/../../backend"; T=$(mktemp -d); PORT=8021
export HEALTHCARE_SECRET_KEY=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
cd "$T"
printf 'Passw0rd-long-1\n' | PYTHONPATH="$BACKEND" python3 "$BACKEND/create_admin.py" boss | tail -1
eval "$("$HERE/backend_env.sh")"
PYTHONPATH="$BACKEND" setsid nohup python3 -m uvicorn main:app --app-dir "$BACKEND" --port $PORT > "$T/api.log" 2>&1 &
APIPID=$!; sleep 5
python3 "$HERE/api_driver.py" "http://127.0.0.1:$PORT"; RC=$?
kill -- -$APIPID 2>/dev/null
[ $RC -eq 0 ] || { echo "API FLOW FAILED"; tail -5 "$T/api.log"; exit 1; }

# read the events back FROM THE FABRIC LEDGER
as_id HospitalAMSP $ORG_A/users/User1@hospitala.example.com/msp
EV=$(peer chaincode query -C $CHANNEL -n $CC_NAME -c '{"function":"GetEvents","Args":[""]}' 2>&1)
python3 - "$EV" <<'PY'
import sys, json
ev = json.loads(sys.argv[1]); types = sorted(e["type"] for e in ev)
print("events on the Fabric ledger:", len(ev)); print(" ", ", ".join(types))
need = {"USER_CREATED", "CONSENT_GRANTED", "CONSENT_REVOKED", "ACCESS_GRANTED", "ACCESS_DENIED"}
assert need <= set(types), need - set(types)
blob = json.dumps(ev)
assert "Asha" not in blob and "9999" not in blob, "personal data leaked onto the ledger"
assert all(e["performedBy"] == "HospitalAMSP" for e in ev)
print("OK: consent/access events are on Fabric, signed by HospitalAMSP, no names or phone numbers on the ledger")
PY
