import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main, ratelimit
from database import SessionLocal
from models import User, Patient, UserEmail
from auth import hash_password
c = TestClient(main.app); PW = "Passw0rd-long-1"
db = SessionLocal(); db.add(User(username="boss", password=hash_password(PW), role="admin")); db.commit(); db.close()
def H(u): return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": PW}).json()["access_token"]}
# contact form: valid, invalid email, too short, rate limit; only admin reads
assert c.post("/contact", json={"name": "Ravi", "email": "ravi@example.com", "message": "Please delete my data"}).json()["message"] == "Message received"
assert c.post("/contact", json={"name": "Ravi", "email": "not-an-email", "message": "Please delete my data"}).status_code == 422
assert c.post("/contact", json={"name": "R", "email": "a@b.co", "message": "short"}).status_code == 422
A = H("boss")
msgs = c.get("/admin/contact-messages", headers=A).json(); assert len(msgs) == 1 and msgs[0]["name"] == "Ravi"
assert c.get("/admin/contact-messages").status_code == 401
c.post("/auth/register", json={"username": "pat1", "password": PW, "role": "patient", "email": "pat1@example.com"})
P = H("pat1"); assert c.get("/admin/contact-messages", headers=P).status_code == 403
for _ in range(6): last = c.post("/contact", json={"name": "Spam", "email": "s@x.io", "message": "hello hello hello"})
assert last.status_code == 429 and "Too many requests" in last.json()["detail"], last.text
# deletion request: patient asks, admin completes, data wiped, account closed, ledger keeps ids only
pid = c.post("/patients", json={"name": "Asha Rao", "age": 30, "gender": "F", "phone": "9998887776"}, headers=P).json()["patient_id"]
assert c.post("/my/deletion-request", headers=A).status_code == 403
r = c.post("/my/deletion-request", headers=P).json(); assert r["status"] == "PENDING"
assert c.post("/my/deletion-request", headers=P).json()["id"] == r["id"]            # no duplicates
assert c.get("/my/deletion-request", headers=P).json()["status"] == "PENDING"
assert c.get("/admin/deletion-requests", headers=P).status_code == 403
assert c.post(f"/admin/deletion-requests/{r['id']}/complete", headers=P).status_code == 403
done = c.post(f"/admin/deletion-requests/{r['id']}/complete", headers=A).json(); assert done["status"] == "COMPLETED"
db = SessionLocal(); p = db.query(Patient).filter_by(patient_id=pid).first()
assert p.name == "(deleted)" and p.age is None and p.phone is None and p.gender is None
assert db.query(UserEmail).filter_by(user_id=p.user_id).count() == 0; db.close()
assert c.get("/my/export", headers=P).status_code == 401                              # sessions ended
assert c.post("/auth/login", data={"username": "pat1", "password": PW}).status_code == 403   # account closed
import ledger_bridge
ev = [b for b in ledger_bridge.blocks(100)]
text = str(ev); assert "DELETION_REQUESTED" in text and "DELETION_COMPLETED" in text and "Asha" not in text and "9998887776" not in text
# 404 page for browsers, JSON for API; robots, sitemap, permanent redirect
r = c.get("/app/nope.html", headers={"accept": "text/html"}); assert r.status_code == 404 and "Page not found" in r.text
r = c.get("/nope", headers={"accept": "application/json"}); assert r.status_code == 404 and r.json() == {"detail": "Not Found"}
assert "Sitemap:" in c.get("/robots.txt").text and "<urlset" in c.get("/sitemap.xml").text
r = c.get("/welcome", follow_redirects=False); assert r.status_code == 301 and r.headers["location"] == "/app/welcome.html"
print("OK")
'''
def test_compliance():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=200)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
