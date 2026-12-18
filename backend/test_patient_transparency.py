import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main
from database import SessionLocal
from models import User
from auth import hash_password
c = TestClient(main.app); PW = "Passw0rd-long-1"
db = SessionLocal(); db.add(User(username="docx", password=hash_password(PW), role="doctor")); db.commit(); did = db.query(User).filter_by(username="docx").first().id; db.close()
def H(u): return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": PW}).json()["access_token"]}
for u in ("pat1", "pat2"): c.post("/auth/register", json={"username": u, "password": PW, "role": "patient"})
P1, P2, D = H("pat1"), H("pat2"), H("docx")
p1 = c.post("/patients", json={"name": "Asha", "age": 30, "gender": "F", "phone": "111"}, headers=P1).json()["patient_id"]
p2 = c.post("/patients", json={"name": "Ben", "age": 40, "gender": "M", "phone": "222"}, headers=P2).json()["patient_id"]
c.get(f"/doctor/patient/{p1}", headers=D)                                       # denied (no consent)
c.post("/grant-consent", json={"patient_id": p1, "doctor_id": did}, headers=P1)
c.get(f"/doctor/patient/{p1}", headers=D)                                       # allowed
c.get(f"/doctor/patient/{p2}", headers=D)                                       # someone else's patient: denied, must not show for p1
h = c.get("/my/access-history", headers=P1).json()
ev = [(x["event"], x["username"]) for x in h]
assert ("ACCESS_DENIED", "docx") in ev and ("ACCESS_GRANTED", "docx") in ev and ("CONSENT_GRANTED", None) in [(e, None) for e, _ in ev], ev
assert len(h) == 3 and h[0]["event"] == "ACCESS_GRANTED" and h[0]["role"] == "doctor" and h[0]["at"], h       # newest first
h2 = c.get("/my/access-history", headers=P2).json()
assert [x["event"] for x in h2] == ["ACCESS_DENIED"], h2                                                       # only p2's own events
assert c.get("/my/access-history", headers=D).status_code == 403 and c.get("/my/access-history").status_code == 401
x = c.get("/my/export", headers=P1).json()
assert x["patient"]["name"] == "Asha" and len(x["consent_history"]) == 1 and len(x["access_history"]) == 3 and "exported_at" in x
assert "Ben" not in str(x) and "222" not in str(x)
# insurance, lab, prescription, emergency are all in the export
from models import EmergencyClinician
db = SessionLocal(); db.add(EmergencyClinician(user_id=did, enabled=1)); db.commit(); db.close()
c.post("/claims", json={"amount": 99.5, "description": "Check-up"}, headers=P1)
c.post("/emergency-access", json={"patient_id": p1, "reason": "unconscious patient in ER"}, headers=D)
x = c.get("/my/export", headers=P1).json()
assert x["summary"] == {"consent_changes": 1, "lab_results": 0, "prescriptions": 0, "insurance_claims": 1, "emergency_accesses": 1, "appointments": 0}, x["summary"]
assert x["insurance_claims"][0]["amount"] == 99.5 and x["insurance_claims"][0]["status"] == "SUBMITTED"
assert x["emergency_accesses"][0]["reason"] == "unconscious patient in ER" and x["emergency_accesses"][0]["doctor_username"] == "docx"
assert x["consent_history"][0]["staff_username"] == "docx" and x["consent_history"][0]["staff_role"] == "doctor"
h = c.get("/my/access-history", headers=P1).json()
em = [e for e in h if e["event"] == "EMERGENCY_APPROVED"]
assert em and em[0]["reason"] == "unconscious patient in ER" and em[0]["emergency_expires_at"], h
assert "unconscious" not in str(c.get("/my/access-history", headers=P2).json())      # p2 never sees p1's emergency
print("OK")
'''
def test_patient_transparency():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=200)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
