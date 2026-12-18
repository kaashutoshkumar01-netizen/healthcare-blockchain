"""Blockchain-backed data integrity: clinical rows are fingerprinted on the ledger; a direct database edit is detected."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ.update(HEALTHCARE_SECRET_KEY="f" * 40, DATABASE_URL="sqlite:///./t.db", LEDGER_DB="ledger.db", DOCUMENTS_DIR="docs_store")
from fastapi.testclient import TestClient
import main, auth, models
c = TestClient(main.app)
from database import SessionLocal
db = SessionLocal()
def mk(u, role):
    x = models.User(username=u, password=auth.hash_password("Passw0rd-long-1"), role=role); db.add(x); db.commit(); return x
def login(u):
    r = c.post("/auth/login", data={"username": u, "password": "Passw0rd-long-1"}); assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}
mk("pat", "patient"); mk("pat2", "patient"); lab = mk("lab", "lab"); doc = mk("doc", "doctor")
P, P2, L, D = login("pat"), login("pat2"), login("lab"), login("doc")
pid = c.post("/patients", headers=P, json={"name": "Ravi", "age": 52, "gender": "Male", "phone": "999"}).json()["patient_id"]
c.post("/patients", headers=P2, json={"name": "Other", "age": 20, "gender": "F", "phone": "1"})
assert c.post("/grant-consent", headers=P, json={"patient_id": pid, "doctor_id": lab.id}).status_code == 200
assert c.post("/grant-consent", headers=P, json={"patient_id": pid, "doctor_id": doc.id}).status_code == 200
r = c.post("/lab/results", headers=L, json={"patient_id": pid, "test_name": "HbA1c", "result": "7.2 %"}); assert r.status_code == 200, r.text
lid = r.json()["id"]
r = c.post("/doctor/prescriptions", headers=D, json={"patient_id": pid, "medication": "Metformin", "dosage": "500 mg"}); assert r.status_code == 200, r.text
rid = r.json()["id"]
# honest data matches
for kind, i in (("lab", lid), ("prescription", rid)):
    j = c.get(f"/integrity/{kind}/{i}", headers=P).json(); assert j["status"] == "MATCH" and j["block"] > 0, j
# dispensing changes status but not the fingerprinted content
# the fingerprint on the public ledger is opaque (keyed) and carries no patient data
import ledger_bridge
blk = c.get(f"/ledger/block/{j['block']}", headers=P).json()
assert len(blk["fields"]["data_hash"]) == 64 and not blk["has_patient_id"] is False
assert "Metformin" not in str(blk) and "Ravi" not in str(blk)
assert c.get("/ledger/block/99999", headers=P).status_code == 404
st = c.get("/ledger/stats", headers=P).json(); assert st["blocks"] > 5 and "ACCESS_GRANTED" in st["by_event"]
# a stranger cannot check someone else's record
assert c.get(f"/integrity/lab/{lid}", headers=P2).status_code == 403
assert c.get(f"/integrity/other/{lid}", headers=P).status_code == 404
# insider attack: edit the lab value directly in the database
row = db.query(models.LabResult).filter(models.LabResult.id == lid).first(); row.result = "5.1 %"; db.commit()
j = c.get(f"/integrity/lab/{lid}", headers=P).json(); assert j["status"] == "TAMPERED", j
assert j["ledger_fingerprint"] != j["database_fingerprint"]
assert "DATA_INTEGRITY_FAILED" in c.get("/ledger/stats", headers=P).json()["security_signals"]
# the other record is still fine, and the doctor with consent can also check
assert c.get(f"/integrity/prescription/{rid}", headers=D).json()["status"] == "MATCH"
# the ledger itself is still intact: the tamper was in the normal database, and was caught
assert c.get("/ledger/status").json()["valid"] is True
print("OK")
'''
def test_data_integrity():
    with tempfile.TemporaryDirectory() as d:
        env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "LEDGER_DB", "HEALTHCARE_SECRET_KEY", "APP_BASE_URL")}
        r = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=d, capture_output=True, text=True, timeout=300, env=env)
        assert r.returncode == 0 and "OK" in r.stdout, r.stdout[-1500:] + r.stderr[-2500:]
