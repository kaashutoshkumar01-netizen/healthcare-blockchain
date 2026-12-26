"""Hospital-to-hospital transfer in the MAIN app (own database and ledger; Fabric is not touched).

Real end-to-end through the HTTP API in a throw-away directory: 6 hospitals, one doctor each, one patient who consents to all of them.
Every ordered pair (30) sends a document and the receiver gets back the same bytes (SHA-256 verified). Then: no consent at the
receiving hospital -> DENIED and not receivable; consent revoked after sending -> receive refused; a doctor from the wrong hospital
cannot receive; the ledger holds the events and contains no patient data.
"""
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
def tok(u, p):
    return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": p}).json()["access_token"]}
H = ["Hospital A", "Hospital B", "Hospital C", "Hospital D", "Hospital E", "Hospital F"]
db = SessionLocal()
db.add(User(username="adm", password=hash_password("a" * 12), role="admin"))
for i in range(len(H)):
    db.add(User(username="doc%d" % i, password=hash_password("d" * 12), role="doctor"))
db.commit()
ids = [db.query(User).filter_by(username="doc%d" % i).first().id for i in range(len(H))]
db.close()
A = tok("adm", "a" * 12)
D = [tok("doc%d" % i, "d" * 12) for i in range(len(H))]
for i, h in enumerate(H):
    assert c.put("/transfers/staff-hospital", json={"user_id": ids[i], "hospital": h}, headers=A).status_code == 200
_r = c.put("/transfers/staff-hospital", json={"user_id": ids[0], "hospital": "Hospital X"}, headers=D[0]); assert _r.status_code == 403, (_r.status_code, _r.text)
assert c.get("/transfers/hospitals", headers=D[0]).json() == {"hospitals": H, "mine": "Hospital A"}
c.post("/auth/register", json={"username": "pat1", "password": "p" * 12, "role": "patient"})
P = tok("pat1", "p" * 12)
_p = c.post("/patients", json={"name": "Synthetic Test", "age": 40, "gender": "F", "phone": "1"}, headers=P); assert _p.status_code == 200, (_p.status_code, _p.text); pid = _p.json()["patient_id"]
for i in ids:
    assert c.post("/grant-consent", json={"patient_id": pid, "doctor_id": i}, headers=P).status_code == 200
ok = 0
for x in range(len(H)):
    body = ("record of the patient from %s " % H[x]).encode() * 30
    up = c.post("/documents/patient/%d" % pid, files={"file": ("note%d.txt" % x, body, "text/plain")}, headers=D[x])
    assert up.status_code == 200, up.text
    did = up.json()["id"]
    for y in range(len(H)):
        if x == y: continue
        t = c.post("/transfers", json={"patient_id": pid, "document_id": did, "to_hospital": H[y]}, headers=D[x])
        assert t.status_code == 200 and t.json()["status"] == "DELIVERED", t.text
        assert t.json()["from_hospital"] == H[x] and t.json()["to_hospital"] == H[y]
        r = c.get("/transfers/%d/receive" % t.json()["id"], headers=D[y])
        assert r.status_code == 200 and r.content == body and r.headers["x-sha256-verified"] == "true", r.text
        assert r.headers["x-transfer-from"] == H[x]
        ok += 1
        print("PASS  %s -> %s" % (H[x], H[y]))
assert ok == len(H) * (len(H) - 1)
# wrong hospital cannot receive someone else's transfer
t = c.post("/transfers", json={"patient_id": pid, "document_id": did, "to_hospital": H[1]}, headers=D[5]).json()
assert c.get("/transfers/%d/receive" % t["id"], headers=D[2]).status_code == 404
# same hospital and unknown hospital are refused
assert c.post("/transfers", json={"patient_id": pid, "document_id": did, "to_hospital": H[5]}, headers=D[5]).status_code == 400
assert c.post("/transfers", json={"patient_id": pid, "document_id": did, "to_hospital": "Nowhere"}, headers=D[5]).status_code == 404
# patient 2 consents only to hospital A's doctor: A -> B is DENIED and not receivable
c.post("/auth/register", json={"username": "pat2", "password": "p" * 12, "role": "patient"})
P2 = tok("pat2", "p" * 12)
pid2 = c.post("/patients", json={"name": "Second", "age": 30, "gender": "M", "phone": "2"}, headers=P2).json()["patient_id"]
c.post("/grant-consent", json={"patient_id": pid2, "doctor_id": ids[0]}, headers=P2)
d2 = c.post("/documents/patient/%d" % pid2, files={"file": ("p2.txt", b"second patient note", "text/plain")}, headers=D[0]).json()["id"]
t = c.post("/transfers", json={"patient_id": pid2, "document_id": d2, "to_hospital": H[1]}, headers=D[0]).json()
assert t["status"] == "DENIED", t
assert c.get("/transfers/%d/receive" % t["id"], headers=D[1]).status_code == 404
# a sender without consent cannot send at all
assert c.post("/transfers", json={"patient_id": pid2, "document_id": d2, "to_hospital": H[0]}, headers=D[1]).status_code == 403
# consent revoked after sending: receive is refused
t = c.post("/transfers", json={"patient_id": pid, "document_id": did, "to_hospital": H[2]}, headers=D[5]).json()
assert t["status"] == "DELIVERED"
c.post("/revoke-consent", json={"patient_id": pid, "doctor_id": ids[2]}, headers=P)
assert c.get("/transfers/%d/receive" % t["id"], headers=D[2]).status_code == 403
# inbox / outbox / admin list
assert len(c.get("/transfers/outbox", headers=D[0]).json()) >= 6
assert all(r["to_hospital"] == "Hospital B" for r in c.get("/transfers/inbox", headers=D[1]).json())
allr = c.get("/transfers/all", headers=A).json()
assert len(allr) >= 33 and c.get("/transfers/all", headers=D[0]).status_code == 403
# ledger events exist and carry ids/hashes only
ev = [b["event"] for b in c.get("/ledger/blocks?limit=500").json()]
assert "HOSPITAL_TRANSFER_DELIVERED" in ev and "HOSPITAL_TRANSFER_DENIED" in ev and "HOSPITAL_TRANSFER_RECEIVED" in ev, set(ev)
import json
raw = json.dumps(c.get("/ledger/blocks?limit=500").json())
assert "Synthetic Test" not in raw and "record of the patient" not in raw
print("OK pairs=%d" % ok)
'''

def test_hospital_transfer_all_pairs():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=300)
        assert "OK pairs=30" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
        print(p.stdout)
