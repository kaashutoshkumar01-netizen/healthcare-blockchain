"""Replay protection, idempotency and write rate limit (guards.py)."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))

CODE = r'''
import os, sys, time, uuid
sys.path.insert(0, sys.argv[1])
os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main, guards
from database import SessionLocal
from models import User
from auth import hash_password
c = TestClient(main.app)
def tok(u, p):
    return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": p}).json()["access_token"]}
c.post("/auth/register", json={"username": "pat1", "password": "p" * 12, "role": "patient"})
db = SessionLocal(); db.add(User(username="doc1", password=hash_password("d" * 12), role="doctor")); db.commit()
did = db.query(User).filter(User.username == "doc1").first().id; db.close()
P = tok("pat1", "p" * 12)
pid = c.post("/patients", json={"name": "A", "age": 3, "gender": "F", "phone": "1"}, headers=P).json()["patient_id"]
body = {"patient_id": pid, "doctor_id": did}
def blocks(): return len(c.get("/ledger/blocks").json())
def h(**x): return {**P, **x}
def fresh(): return {"X-Request-Nonce": uuid.uuid4().hex, "X-Timestamp": str(int(time.time()))}

# 1. replay: same nonce twice -> second refused, only one block written
n = fresh(); b0 = blocks()
assert c.post("/grant-consent", json=body, headers=h(**n)).status_code == 200
r = c.post("/grant-consent", json=body, headers=h(**n)); assert r.status_code == 409, r.text
assert blocks() == b0 + 1
# 2. stale timestamp and malformed headers
old = {"X-Request-Nonce": uuid.uuid4().hex, "X-Timestamp": str(int(time.time()) - 3600)}
assert c.post("/grant-consent", json=body, headers=h(**old)).status_code == 400
assert c.post("/grant-consent", json=body, headers=h(**{"X-Request-Nonce": "short"})).status_code == 400
assert c.post("/grant-consent", json=body, headers=h(**{"X-Request-Nonce": uuid.uuid4().hex, "X-Timestamp": "abc"})).status_code == 400
# 3. strict mode: headers required on sensitive paths only
os.environ["REPLAY_STRICT"] = "1"
assert c.post("/grant-consent", json=body, headers=P).status_code == 400
assert c.get("/my-consents", headers=P).status_code == 200
os.environ.pop("REPLAY_STRICT")
# 4. idempotency: same key -> same answer, no second block; other body with same key -> 422
k = uuid.uuid4().hex; b0 = blocks()
r1 = c.post("/revoke-consent", json=body, headers=h(**{"Idempotency-Key": k}))
r2 = c.post("/revoke-consent", json=body, headers=h(**{"Idempotency-Key": k}))
assert r1.status_code == r2.status_code == 200 and r1.json() == r2.json(), (r1.text, r2.text)
assert r2.headers.get("Idempotent-Replay") == "true" and "Idempotent-Replay" not in r1.headers
assert blocks() == b0 + 1
r3 = c.post("/revoke-consent", json={**body, "doctor_id": did + 99}, headers=h(**{"Idempotency-Key": k}))
assert r3.status_code == 422, r3.text
assert c.post("/revoke-consent", json=body, headers=h(**{"Idempotency-Key": "x"})).status_code == 400
# 5. one user's key is not visible to another user
c.post("/auth/register", json={"username": "pat2", "password": "q" * 12, "role": "patient"})
P2 = tok("pat2", "q" * 12)
r = c.post("/revoke-consent", json=body, headers={**P2, "Idempotency-Key": k})
assert r.status_code == 403 and "Idempotent-Replay" not in r.headers, r.text
# 6. unauthenticated write is not touched by the guards (endpoint answers 401)
assert c.post("/grant-consent", json=body).status_code == 401
# 7. rate limit
guards.reset_rate_limits(); os.environ["WRITE_LIMIT_PER_MINUTE"] = "5"
codes = [c.post("/revoke-consent", json=body, headers=h(**fresh())).status_code for _ in range(7)]
assert codes[:5] == [200] * 5 and codes[5:] == [429, 429], codes
r = c.post("/revoke-consent", json=body, headers=h(**fresh())); assert int(r.headers["Retry-After"]) >= 1
print("OK")
'''

def test_guards():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=180)
        assert "OK" in p.stdout, p.stdout + p.stderr
