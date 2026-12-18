"""Helper run by test_review_fixes.py in a temp directory (fresh DB each time)."""
import json, os, sys
os.environ["HEALTHCARE_SECRET_KEY"] = "test-secret-for-tests-only-32-bytes!!"
sys.path.insert(0, sys.argv[1])
from fastapi.testclient import TestClient
import main, ledger_bridge
from database import SessionLocal
from models import User, EmergencyClinician
from auth import hash_password

c = TestClient(main.app, raise_server_exceptions=False)
PW = "Passw0rd!xyz9"
out = {}
for u in ("patient_a", "patient_b"):
    assert c.post("/auth/register", json={"username": u, "password": PW, "role": "patient"}).status_code == 200
db = SessionLocal()
d1 = User(username="doctor_one", password=hash_password(PW), role="doctor")
d2 = User(username="doctor_two", password=hash_password(PW), role="doctor")
db.add_all([d1, d2]); db.commit(); d1id, d2id = d1.id, d2.id
db.add(EmergencyClinician(user_id=d2id, enabled=1)); db.commit(); db.close()

def hdr(u):
    r = c.post("/auth/login", data={"username": u, "password": PW})
    return {"Authorization": "Bearer " + r.json()["access_token"]}
ha, hb, h1, h2 = hdr("patient_a"), hdr("patient_b"), hdr("doctor_one"), hdr("doctor_two")
c.post("/patients", json={"name": "A", "age": 30, "gender": "F", "phone": "1"}, headers=ha)
c.post("/patients", json={"name": "B", "age": 40, "gender": "M", "phone": "2"}, headers=hb)

out["no_consent"] = c.get("/doctor/patient/1", headers=h1).status_code
out["grant_without_status_field"] = c.post("/grant-consent", json={"patient_id": 1, "doctor_id": d1id}, headers=ha).status_code
out["allowed"] = c.get("/doctor/patient/1", headers=h1).status_code
out["other_patient_cannot_grant"] = c.post("/grant-consent", json={"patient_id": 1, "doctor_id": d1id}, headers=hb).status_code
out["revoke"] = c.post("/revoke-consent", json={"patient_id": 1, "doctor_id": d1id}, headers=ha).status_code
out["after_revoke"] = c.get("/doctor/patient/1", headers=h1).status_code
out["emergency_not_enabled"] = c.post("/emergency-access", json={"patient_id": 1, "reason": "unconscious patient in ER"}, headers=h1).status_code
out["emergency_enabled"] = c.post("/emergency-access", json={"patient_id": 1, "reason": "unconscious patient in ER"}, headers=h2).status_code
st = c.get("/ledger/status").json()
out["ledger"] = st
types = [b.patient_record.get("type") for b in ledger_bridge.get_ledger().chain[1:]]
out["event_types"] = types
raw = json.dumps([b.patient_record for b in ledger_bridge.get_ledger().chain])
out["no_personal_data_on_chain"] = not any(x in raw for x in ("phone", '"name"', "unconscious"))
# tamper with the stored ledger and reload: must be refused
# Tamper with the actual ACCESS_DENIED block and verify reload rejects it.
import sqlite3

con = sqlite3.connect("ledger.db")

rows = con.execute(
    """
    SELECT block_index
    FROM blockchain_blocks
    WHERE patient_record LIKE '%ACCESS_DENIED%'
    """
).fetchall()

if not rows:
    con.close()
    raise AssertionError("No ACCESS_DENIED block found to test tampering")

# Modify one matching block; multiple denied events are expected.
target_index = rows[0][0]

cur = con.execute(
    """
    UPDATE blockchain_blocks
    SET patient_record = replace(
        patient_record,
        'ACCESS_DENIED',
        'ACCESS_GRANTED'
    )
    WHERE block_index = ?
    """,
    (target_index,)
)

if cur.rowcount != 1:
    con.close()
    raise AssertionError("Failed to modify the intended ledger block")

con.commit()
con.close()

ledger_bridge.reset_for_tests()

try:
    ledger_bridge.get_ledger()
    out["tamper_refused_on_reload"] = False
except ValueError:
    out["tamper_refused_on_reload"] = True
print("RESULT=" + json.dumps(out))
