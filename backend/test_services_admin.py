"""Admin, rate limit, token revocation, lab / pharmacy / insurance flows."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))

CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main, ratelimit
from database import SessionLocal
from models import User
from auth import hash_password
c = TestClient(main.app)
PW = "Passw0rd-long-1"
def login(u, p=PW):
    r = c.post("/auth/login", data={"username": u, "password": p}); return r
def H(u): return {"Authorization": "Bearer " + login(u).json()["access_token"]}
db = SessionLocal(); db.add(User(username="boss", password=hash_password(PW), role="admin")); db.commit(); db.close()
A = H("boss")
# public registration still cannot make staff
assert c.post("/auth/register", json={"username": "x1x", "password": PW, "role": "admin"}).status_code == 403
# admin creates staff (no SQL)
ids = {}
for name, role in [("drx", "doctor"), ("lab1", "lab"), ("ph1", "pharmacy"), ("ins1", "insurance")]:
    r = c.post("/admin/users", json={"username": name, "password": PW, "role": role}, headers=A); assert r.status_code == 200, r.text; ids[name] = r.json()["id"]
assert c.post("/admin/users", json={"username": "drx", "password": PW, "role": "doctor"}, headers=A).status_code == 409
assert c.post("/admin/users", json={"username": "zz9", "password": PW, "role": "patient"}, headers=A).status_code == 422
c.post("/auth/register", json={"username": "pat", "password": PW, "role": "patient"})
c.post("/auth/register", json={"username": "pat2", "password": PW, "role": "patient"})
P, P2, D, L, PH, I = H("pat"), H("pat2"), H("drx"), H("lab1"), H("ph1"), H("ins1")
pid = c.post("/patients", json={"name": "A", "age": 5, "gender": "F", "phone": "1"}, headers=P).json()["patient_id"]
# non-admin cannot use admin; admin cannot read patient data
assert c.get("/admin/users", headers=P).status_code == 403 and c.get("/admin/users", headers=D).status_code == 403
assert c.get(f"/doctor/patient/{pid}", headers=A).status_code == 403
# staff list for consent dropdown
assert {s["role"] for s in c.get("/staff", headers=P).json()} == {"doctor", "lab", "pharmacy", "insurance"}
# no consent -> every service denied
assert c.post("/lab/results", json={"patient_id": pid, "test_name": "CBC", "result": "normal"}, headers=L).status_code == 403
assert c.post("/doctor/prescriptions", json={"patient_id": pid, "medication": "Amoxicillin", "dosage": "500mg"}, headers=D).status_code == 403
assert c.get(f"/insurance/claims/{pid}", headers=I).status_code == 403
# grant to each
for n in ("drx", "lab1", "ph1", "ins1"):
    assert c.post("/grant-consent", json={"patient_id": pid, "doctor_id": ids[n]}, headers=P).status_code == 200
assert c.post("/lab/results", json={"patient_id": pid, "test_name": "CBC", "result": "normal"}, headers=L).status_code == 200
assert len(c.get(f"/lab/results/{pid}", headers=D).json()) == 1
assert c.get("/my/lab-results", headers=P).json()[0]["test_name"] == "CBC"
assert c.get("/my/lab-results", headers=P2).status_code == 404          # other patient has no record
rx = c.post("/doctor/prescriptions", json={"patient_id": pid, "medication": "Amoxicillin", "dosage": "500mg"}, headers=D).json()["id"]
assert c.get(f"/pharmacy/prescriptions/{pid}", headers=PH).json()[0]["status"] == "PRESCRIBED"
assert c.post(f"/pharmacy/dispense/{rx}", headers=PH).status_code == 200
assert c.post(f"/pharmacy/dispense/{rx}", headers=PH).status_code == 409
assert c.get("/my/prescriptions", headers=P).json()[0]["status"] == "DISPENSED"
cl = c.post("/claims", json={"amount": 1200.5, "description": "Hospital stay"}, headers=P).json()["id"]
assert c.get(f"/insurance/claims/{pid}", headers=I).json()[0]["status"] == "SUBMITTED"
assert c.post(f"/insurance/claims/{cl}/decision", json={"decision": "MAYBE"}, headers=I).status_code == 422
assert c.post(f"/insurance/claims/{cl}/decision", json={"decision": "APPROVED"}, headers=I).status_code == 200
assert c.get("/my/claims", headers=P).json()[0]["status"] == "APPROVED"
# wrong role
assert c.post("/lab/results", json={"patient_id": pid, "test_name": "CBC", "result": "x"}, headers=D).status_code == 403
# revoke lab consent -> lab denied again
c.post("/revoke-consent", json={"patient_id": pid, "doctor_id": ids["lab1"]}, headers=P)
assert c.post("/lab/results", json={"patient_id": pid, "test_name": "CBC", "result": "x"}, headers=L).status_code == 403
# emergency: admin enables from the API, no SQL
assert c.post("/emergency-access", json={"patient_id": pid, "reason": "cardiac arrest in ER"}, headers=D).status_code == 403
assert c.post(f"/admin/users/{ids['drx']}/emergency", json={"value": True}, headers=A).status_code == 200
assert c.post("/emergency-access", json={"patient_id": pid, "reason": "cardiac arrest in ER"}, headers=D).status_code == 200
assert len(c.get("/admin/emergency-log", headers=A).json()) >= 2
assert c.post(f"/admin/users/{ids['lab1']}/emergency", json={"value": True}, headers=A).status_code == 404
# token revocation
T = login("pat").json()["access_token"]; HT = {"Authorization": "Bearer " + T}
assert c.get("/patients", headers=HT).status_code == 200
assert c.post("/auth/logout", headers=HT).status_code == 200
assert c.get("/patients", headers=HT).status_code == 401
# disable account
assert c.post(f"/admin/users/{ids['ph1']}/disabled", json={"value": True}, headers=A).status_code == 200
assert c.get(f"/pharmacy/prescriptions/{pid}", headers=PH).status_code == 401     # old token dead
assert login("ph1").status_code == 403
assert c.post(f"/admin/users/{ids['ph1']}/disabled", json={"value": False}, headers=A).status_code == 200
assert login("ph1").status_code == 200
# rate limit
ratelimit.reset()
codes = [login("pat2", "wrong-password-1").status_code for _ in range(6)]
assert codes[:5] == [401] * 5 and codes[5] == 429, codes
assert login("pat2").status_code == 429            # correct password is also blocked while locked
assert login("someone_else", "x").status_code == 401   # other usernames are unaffected
ratelimit.reset()
assert login("pat2").status_code == 200
# ledger has the new events, still valid, no personal data
st = c.get("/ledger/status").json(); assert st["valid"] and st["pending_events"] == 0
ev = {b["event"] for b in c.get("/ledger/blocks?limit=100").json()}
for e in ("USER_CREATED", "LAB_RESULT_ADDED", "PRESCRIPTION_CREATED", "PRESCRIPTION_DISPENSED", "CLAIM_SUBMITTED", "CLAIM_APPROVED", "EMERGENCY_PERMISSION_ENABLED", "LOGOUT", "USER_DISABLED"):
    assert e in ev, e
print("OK")
'''

def test_services_admin_ratelimit_revocation():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=300)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
