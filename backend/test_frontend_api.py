"""The endpoints and static page the frontend depends on."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))

CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main
from database import SessionLocal
from models import User
from auth import hash_password
c = TestClient(main.app)
assert "Healthcare Blockchain" in c.get("/app/").text
assert c.get("/app/js/app.js").status_code == 200
def tok(u, p):
    return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": p}).json()["access_token"]}
c.post("/auth/register", json={"username": "pat1", "password": "p" * 12, "role": "patient"})
db = SessionLocal(); db.add(User(username="doc1", password=hash_password("d" * 12), role="doctor")); db.commit(); did = db.query(User).filter_by(username="doc1").first().id; db.close()
P, D = tok("pat1", "p" * 12), tok("doc1", "d" * 12)
assert c.get("/my-consents").status_code == 401
assert c.get("/my-consents", headers=D).status_code == 403
assert c.get("/doctors", headers=P).json() == [{"doctor_id": did, "username": "doc1", "hospital": "", "clinic_name": "", "city": "", "latitude": None, "longitude": None}]
pid = c.post("/patients", json={"name": "A", "age": 3, "gender": "F", "phone": "1"}, headers=P).json()["patient_id"]
c.post("/grant-consent", json={"patient_id": pid, "doctor_id": did}, headers=P)
c.post("/revoke-consent", json={"patient_id": pid, "doctor_id": did}, headers=P)
r = c.get("/my-consents", headers=P).json()
assert len(r["current"]) == 1
assert r["current"][0]["doctor_id"] == did
assert r["current"][0]["status"] == "REVOKED"
assert len(r["history"]) == 2
assert c.get("/ledger/blocks").json()[0]["event"] == "CONSENT_REVOKED"
print("OK")
'''

def test_frontend_api():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=120)
        assert "OK" in p.stdout, p.stdout + p.stderr
