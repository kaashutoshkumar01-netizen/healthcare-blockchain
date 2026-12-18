"""Clinic location and doctor search data: only doctors publish; anyone signed in can read the list; bad values refused."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "p" * 40
from fastapi.testclient import TestClient
import main
from database import SessionLocal
from models import User
from auth import hash_password
c = TestClient(main.app)
db = SessionLocal(); db.add(User(username="docp", password=hash_password("Passw0rd-long-1"), role="doctor")); db.commit(); db.close()
def login(u): return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": "Passw0rd-long-1"}).json()["access_token"]}

assert c.post("/auth/register", json={"username": "patp", "password": "Passw0rd-long-1", "role": "patient", "agree": True}).status_code in (200, 201)
D, P = login("docp"), login("patp")
assert c.get("/my/clinic", headers=D).json()["latitude"] is None
r = c.put("/my/clinic", json={"clinic_name": "City Clinic", "city": "Bengaluru", "latitude": 12.9716, "longitude": 77.5946}, headers=D); assert r.status_code == 200, r.text
assert c.put("/my/clinic", json={"latitude": 91, "longitude": 0}, headers=D).status_code == 422
assert c.put("/my/clinic", json={"latitude": 10, "longitude": 181}, headers=D).status_code == 422
assert c.put("/my/clinic", json={"latitude": 10}, headers=D).status_code == 422          # both or neither
assert c.put("/my/clinic", json={"clinic_name": "x" * 81}, headers=D).status_code == 422
assert c.put("/my/clinic", json={"clinic_name": "A"}, headers=P).status_code == 403     # patients cannot publish
assert c.get("/my/clinic", headers=P).status_code == 403
assert c.get("/my/clinic").status_code == 401 and c.put("/my/clinic", json={}).status_code == 401
docs = c.get("/doctors", headers=P).json(); me = [x for x in docs if x["username"] == "docp"][0]
assert me["clinic_name"] == "City Clinic" and me["latitude"] == 12.9716
assert not any(k in str(docs) for k in ("password", "email"))

print("OK")
'''
def test_places():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=120)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
