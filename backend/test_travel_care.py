"""Travel care: patient makes a code, a clinician elsewhere (no account) uses it, writes a note; limits, expiry, revoke, wrong codes, scopes."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ.update(HEALTHCARE_SECRET_KEY="f" * 40, DATABASE_URL="sqlite:///./t.db", LEDGER_DB="ledger.db", DOCUMENTS_DIR="docs_store")
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
import main, auth, models, ratelimit
c = TestClient(main.app)
from database import SessionLocal
db = SessionLocal()
def mk(u, role):
    x = models.User(username=u, password=auth.hash_password("Passw0rd-long-1"), role=role); db.add(x); db.commit(); return x
def login(u):
    r = c.post("/auth/login", data={"username": u, "password": "Passw0rd-long-1"}); assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}
mk("pat", "patient"); mk("pat2", "patient"); mk("lab", "lab")
P, P2, L = login("pat"), login("pat2"), login("lab")
pid = c.post("/patients", headers=P, json={"name": "Ravi Menon", "age": 52, "gender": "Male", "phone": "9990001111"}).json()["patient_id"]
c.post("/patients", headers=P2, json={"name": "Other", "age": 20, "gender": "F", "phone": "1"})
OPEN = dict(clinician_name="Dr Sara Ali", licence_no="DHA-12345", hospital="City Care Dubai", city="Dubai", state="Dubai", country="UAE", reason="fever and chest pain")

# --- health profile: validated, saved, only the patient can write it
assert c.put("/my/health-profile", headers=P, json={"blood_group": "Z+"}).status_code == 422
r = c.put("/my/health-profile", headers=P, json={"blood_group": "b+", "allergies": "Penicillin", "conditions": "Type 2 diabetes", "medications": "Metformin 500 mg", "emergency_name": "Anita", "emergency_phone": "+91 99999"})
assert r.status_code == 200 and r.json()["blood_group"] == "B+", r.text
assert c.put("/my/health-profile", headers=L, json={}).status_code == 403
# --- some data the patient may or may not share
c.post("/grant-consent", headers=P, json={"patient_id": pid, "doctor_id": 1}) if False else None
db.add(models.LabResult(patient_id=pid, lab_user_id=3, test_name="HbA1c", result="7.2 %")); db.add(models.Prescription(patient_id=pid, doctor_id=3, medication="Metformin", dosage="500 mg")); db.commit()
up = c.post("/my/documents", headers=P, files={"file": ("scan.txt", b"chest note", "text/plain")}); assert up.status_code == 200, up.text
doc_id = up.json()["id"]

# --- code creation: unknown category refused; code shown once, stored only as a hash
assert c.post("/my/travel-shares", headers=P, json={"scopes": ["everything"]}).status_code == 422
assert c.post("/my/travel-shares", headers=P, json={"hours": 5}).status_code == 422
assert c.post("/my/travel-shares", headers=P, json={"hours": 169}).status_code == 422
assert c.post("/my/travel-shares", headers=P, json={"hours": 99999}).status_code == 422
for invalid_uses in (0, 2, 5, 20):
    assert c.post("/my/travel-shares", headers=P, json={"max_uses": invalid_uses}).status_code == 422
r = c.post("/my/travel-shares", headers=P, json={"hours": 24, "max_uses": 3, "label": "Trip to Dubai"}); assert r.status_code == 200, r.text
code, sid = r.json()["code"], r.json()["id"]
assert len(code) == 14 and code.count("-") == 2
row = db.query(models.TravelShare).filter(models.TravelShare.id == sid).first(); assert code.replace("-", "") not in str(row.__dict__)
assert c.post("/travel/open", json={**OPEN, "code": "AAAA-BBBB-CCCC"}).status_code == 403          # wrong code
# --- the clinician opens it with no login: gets the summary only (not labs / prescriptions / documents)
r = c.post("/travel/open", json={**OPEN, "code": code.lower()}); assert r.status_code == 200, r.text
b = r.json(); vid = b["visit_id"]
assert b["patient"]["name"] == "Ravi Menon" and b["profile"]["allergies"] == "Penicillin" and b["profile"]["blood_group"] == "B+"
assert "labs" not in b and "prescriptions" not in b and "documents" not in b and "phone" not in b["patient"]
assert c.get(f"/travel/visits/{vid}/documents/{doc_id}", headers={"X-Travel-Code": code}).status_code == 403
assert c.get(f"/travel/visits/{vid}").status_code == 403                                           # no code header
assert c.get(f"/travel/visits/{vid}", headers={"X-Travel-Code": code}).status_code == 200
# --- the clinician writes a note back; the patient sees it with place and licence
n = c.post(f"/travel/visits/{vid}/note", headers={"X-Travel-Code": code}, json={"note": "Viral fever. Rest, fluids, review in 3 days.", "medicines": "Paracetamol 500 mg"}); assert n.status_code == 200, n.text
mine = c.get("/my/travel-visits", headers=P).json(); assert mine[0]["city"] == "Dubai" and mine[0]["country"] == "UAE" and "Viral fever" in mine[0]["note"] and mine[0]["licence_no"] == "DHA-12345"
assert not db.query(models.Prescription).filter(models.Prescription.medication == "Paracetamol").first()   # a note, not an official prescription
# --- use limit: 3 uses work; the 4th is refused
assert c.post("/travel/open", json={**OPEN, "code": code}).status_code == 200
assert c.post("/travel/open", json={**OPEN, "code": code}).status_code == 200
assert c.post("/travel/open", json={**OPEN, "code": code}).status_code == 403

# --- concurrency: two simultaneous requests cannot consume a one-use code twice
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

r = c.post("/my/travel-shares", headers=P, json={"max_uses": 1})
assert r.status_code == 200, r.text
concurrent_code, concurrent_sid = r.json()["code"], r.json()["id"]

barrier = Barrier(2)

def simultaneous_open():
    client = TestClient(main.app)
    barrier.wait(timeout=10)
    try:
        return client.post(
            "/travel/open",
            json={**OPEN, "code": concurrent_code}
        ).status_code
    finally:
        client.close()

with ThreadPoolExecutor(max_workers=2) as pool:
    futures = [pool.submit(simultaneous_open) for _ in range(2)]
    concurrent_statuses = sorted(f.result(timeout=30) for f in futures)

assert concurrent_statuses == [200, 403], concurrent_statuses

db.expire_all()
concurrent_share = db.query(models.TravelShare).filter(
    models.TravelShare.id == concurrent_sid
).first()
assert concurrent_share.uses == 1, concurrent_share.uses

# --- wider share: labs, prescriptions and documents; document downloads and is logged
r = c.post("/my/travel-shares", headers=P, json={"scopes": ["labs", "prescriptions", "documents"], "max_uses": 10}); code2, sid2 = r.json()["code"], r.json()["id"]
b2 = c.post("/travel/open", json={**OPEN, "code": code2}).json(); v2 = b2["visit_id"]
assert b2["labs"][0]["test_name"] == "HbA1c" and b2["prescriptions"][0]["medication"] == "Metformin" and b2["documents"][0]["id"] == doc_id
d = c.get(f"/travel/visits/{v2}/documents/{doc_id}", headers={"X-Travel-Code": code2}); assert d.status_code == 200 and d.content == b"chest note"
# a code cannot be used on another visit's id, or another patient's document
assert c.get(f"/travel/visits/{vid}", headers={"X-Travel-Code": code2}).status_code == 404
# --- revoke: stops at once; only the owner can revoke
assert c.delete(f"/my/travel-shares/{sid2}", headers=P2).status_code == 404
assert c.delete(f"/my/travel-shares/{sid2}", headers=P).status_code == 200
assert c.get(f"/travel/visits/{v2}", headers={"X-Travel-Code": code2}).status_code == 403
assert c.post("/travel/open", json={**OPEN, "code": code2}).status_code == 403
# --- expiry
r = c.post("/my/travel-shares", headers=P, json={}); code3, sid3 = r.json()["code"], r.json()["id"]
s = db.query(models.TravelShare).filter(models.TravelShare.id == sid3).first(); s.expires_at = datetime.utcnow() - timedelta(minutes=1); db.commit()
assert c.post("/travel/open", json={**OPEN, "code": code3}).status_code == 403
states = {x["id"]: x["state"] for x in c.get("/my/travel-shares", headers=P).json()}
assert states[sid] == "USED_UP" and states[sid2] == "REVOKED" and states[sid3] == "EXPIRED", states
# --- guessing is slowed down: 8 wrong codes lock that address
ratelimit.reset()
for i in range(8): c.post("/travel/open", json={**OPEN, "code": f"WRNG-{i:04d}-ZZZZ"})
assert c.post("/travel/open", json={**OPEN, "code": code}).status_code == 429
# --- the ledger has events with ids and country only, and the patient's access history shows them
ev = c.get("/my/access-history", headers=P).json(); names = {e["event"] for e in ev}
assert {"TRAVEL_SHARE_CREATED", "TRAVEL_SHARE_OPENED", "TRAVEL_VISIT_NOTE", "TRAVEL_SHARE_REVOKED", "TRAVEL_DOCUMENT_READ", "HEALTH_PROFILE_UPDATED"} <= names, names
import json; dump = json.dumps(ev)
for secret in ("Dubai", "DHA-12345", "Penicillin", "Viral fever", "Dr Sara Ali", code, code2): assert secret not in dump, secret
print("OK")
'''
def test_travel_care():
    with tempfile.TemporaryDirectory() as d:
        env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "LEDGER_DB", "HEALTHCARE_SECRET_KEY", "APP_BASE_URL")}
        r = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=d, capture_output=True, text=True, timeout=300, env=env)
        assert r.returncode == 0 and "OK" in r.stdout, r.stdout[-1500:] + r.stderr[-2500:]
