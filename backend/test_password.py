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
c = TestClient(main.app)
db = SessionLocal(); db.add(User(username="boss", password=hash_password("Adminpass12345"), role="admin")); db.commit(); db.close()
def login(u, p): return c.post("/auth/login", data={"username": u, "password": p})
A = {"Authorization": "Bearer " + login("boss", "Adminpass12345").json()["access_token"]}
c.post("/auth/register", json={"username": "pat", "password": "OldPassword123", "role": "patient"})
t = login("pat", "OldPassword123").json()["access_token"]; H = {"Authorization": "Bearer " + t}
assert c.post("/auth/change-password", json={"old_password": "nope", "new_password": "NewPassword1234"}, headers=H).status_code == 403
assert c.post("/auth/change-password", json={"old_password": "OldPassword123", "new_password": "short"}, headers=H).status_code == 422
assert c.post("/auth/change-password", json={"old_password": "OldPassword123", "new_password": "NewPassword1234"}, headers=H).status_code == 200
assert c.get("/patients", headers=H).status_code == 401              # old token revoked
assert login("pat", "OldPassword123").status_code == 401
assert login("pat", "NewPassword1234").status_code == 200
uid = [u for u in c.get("/admin/users", headers=A).json() if u["username"] == "pat"][0]["id"]
assert c.post(f"/admin/users/{uid}/password", json={"new_password": "ResetByAdmin123"}, headers={}).status_code == 401
assert c.post(f"/admin/users/{uid}/password", json={"new_password": "ResetByAdmin123"}, headers=A).status_code == 200
assert login("pat", "ResetByAdmin123").status_code == 200 and login("pat", "NewPassword1234").status_code == 401
print("OK")
'''
def test_password_change_and_admin_reset():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=200)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
