"""Security audit as tests: every route needs a login (except a short allow-list), roles are enforced, and one patient's
data can never be reached with another patient's id (IDOR). Uses fresh databases in a subprocess."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys, re
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main
from database import SessionLocal
from models import User, EmergencyClinician
from auth import hash_password
c = TestClient(main.app); PW = "Passw0rd-long-1"
db = SessionLocal()
for u, r in [("boss", "admin"), ("doc1", "doctor"), ("doc2", "doctor"), ("lab1", "lab"), ("ph1", "pharmacy"), ("ins1", "insurance")]:
    db.add(User(username=u, password=hash_password(PW), role=r))
db.commit(); db.close()
def H(u): return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": PW}).json()["access_token"]}
for u in ("patA", "patB"): c.post("/auth/register", json={"username": u, "password": PW, "role": "patient"})
A, B, D1, D2, L, P, I, AD = H("patA"), H("patB"), H("doc1"), H("doc2"), H("lab1"), H("ph1"), H("ins1"), H("boss")
pa = c.post("/patients", json={"name": "Alice", "age": 30, "gender": "F", "phone": "111"}, headers=A).json()["patient_id"]
pb = c.post("/patients", json={"name": "Bob", "age": 40, "gender": "M", "phone": "222"}, headers=B).json()["patient_id"]
docs = {d["username"]: d["doctor_id"] for d in c.get("/doctors", headers=A).json()}
staff = {s["username"]: s["id"] if "id" in s else s.get("user_id") for s in c.get("/staff", headers=A).json()}

# 1. Route audit: the only routes without a login
sp = main.app.openapi()
open_routes = sorted(f"{m.upper()} {p}" for p, ms in sp["paths"].items() for m, op in ms.items() if not op.get("security"))
expected_open = ["GET /healthz", "GET /ledger/onchain/anchors", "GET /ledger/onchain/verify/{index}", "GET /ledger/blocks", "GET /ledger/status", "GET /ledger/merkle", "GET /ledger/proof/{index}", "POST /ledger/verify-proof", "GET /ledger/public-key", "GET /ledger/anchor", "GET /ledger/anchor-at/{height}", "POST /ledger/verify-anchor", "POST /auth/forgot-password", "POST /auth/login", "POST /auth/refresh", "POST /auth/register", "POST /auth/reset-password", "POST /auth/verify-code", "POST /contact", "GET /demo/accounts", "POST /travel/open", "GET /travel/visits/{visit_id}", "POST /travel/visits/{visit_id}/note", "GET /travel/visits/{visit_id}/documents/{doc_id}"]
assert sorted(set(open_routes)) == sorted(set(expected_open)), sorted(set(open_routes) ^ set(expected_open))
# (the four /travel routes are open on purpose: a doctor in another place uses a patient's time-limited code instead of an account; see test_travel_care.py)
# 2. every protected route answers 401 without a token and never 200
for p, ms in sp["paths"].items():
    for m, op in ms.items():
        if not op.get("security"): continue
        url = re.sub(r"\{[^}]+\}", "1", p)
        r = c.request(m.upper(), url, json={} if m != "get" else None)
        assert r.status_code == 401, (m, p, r.status_code)
# 3. role checks: a patient token is refused on every staff/admin route
for p, ms in sp["paths"].items():
    for m, op in ms.items():
        if not op.get("security") or not re.match(r"^/(admin|lab|pharmacy|insurance|doctor/|research)", p) or p == "/research/my-optin": continue   # my-optin is the patient's own switch
        r = c.request(m.upper(), re.sub(r"\{[^}]+\}", "1", p), json={} if m != "get" else None, headers=A)
        assert r.status_code in (403, 422), ("patient allowed", m, p, r.status_code)   # 422 = empty body rejected before the role check; valid bodies are tested next
# 3b. same, with valid bodies, so the role check itself is proven
_r = c.post("/lab/results", json={"patient_id": 1, "test_name": "Xx", "result": "y"}, headers=A); assert _r.status_code == 403, (_r.status_code, _r.text)
assert c.post("/doctor/prescriptions", json={"patient_id": 1, "medication": "Med", "dosage": "1"}, headers=A).status_code == 403
assert c.post("/insurance/claims/1/decision", json={"decision": "APPROVED"}, headers=A).status_code == 403
assert c.post("/pharmacy/dispense/1", headers=A).status_code == 403
assert c.post("/admin/users", json={"username": "evil1", "password": PW, "role": "admin"}, headers=A).status_code == 403
assert c.post("/admin/users", json={"username": "evil2", "password": PW, "role": "admin"}, headers=D1).status_code == 403
assert c.post("/auth/register", json={"username": "evil3", "password": PW, "role": "admin"}).status_code == 403          # no self-made admin
# 4. IDOR: nobody has consent from Bob; Alice has granted only doc1
c.post("/grant-consent", json={"patient_id": pa, "doctor_id": docs["doc1"]}, headers=A)
assert c.get(f"/doctor/patient/{pa}", headers=D1).status_code == 200
for hdr, who in ((D1, "doc1"), (D2, "doc2")):
    assert c.get(f"/doctor/patient/{pb}", headers=hdr).status_code == 403, who             # Bob's record: no consent
assert c.get(f"/doctor/patient/{pa}", headers=D2).status_code == 403                       # Alice: doc2 has no consent
for url, hdr in ((f"/lab/results/{pb}", L), (f"/pharmacy/prescriptions/{pb}", P), (f"/insurance/claims/{pb}", I), (f"/doctor/prescriptions/{pb}", D1),
                 (f"/lab/results/{pa}", L), (f"/pharmacy/prescriptions/{pa}", P), (f"/insurance/claims/{pa}", I)):
    assert c.get(url, headers=hdr).status_code == 403, url
assert c.post("/lab/results", json={"patient_id": pb, "test_name": "Xx", "result": "yy"}, headers=L).status_code == 403
assert c.post("/doctor/prescriptions", json={"patient_id": pb, "medication": "Med", "dosage": "1"}, headers=D1).status_code == 403
# objects reached by id: a claim and a prescription of Alice must not be actionable without her consent
cl = c.post("/claims", json={"amount": 10, "description": "Check-up"}, headers=A).json()
cid = cl.get("claim_id") or cl.get("id")
assert c.post(f"/insurance/claims/{cid}/decision", json={"decision": "APPROVED"}, headers=I).status_code == 403
rx = c.post("/doctor/prescriptions", json={"patient_id": pa, "medication": "Med", "dosage": "1 a day"}, headers=D1).json()
rid = rx.get("prescription_id") or rx.get("id")
assert c.post(f"/pharmacy/dispense/{rid}", headers=P).status_code == 403
# patient endpoints are scoped to the token: Bob never sees Alice's data
assert "Alice" not in str(c.get("/my/export", headers=B).json()) and "Alice" not in str(c.get("/my/access-history", headers=B).json())
assert c.get("/my/claims", headers=B).json() == [] and c.get("/my/prescriptions", headers=B).json() == []
# emergency request of doc1 cannot be opened by doc2
db = SessionLocal(); db.add(EmergencyClinician(user_id=docs["doc1"], enabled=1)); db.commit(); db.close()
er = c.post("/emergency-access", json={"patient_id": pb, "reason": "unconscious in the ER, no ID"}, headers=D1).json()
rq = er.get("request_id") or er.get("id")
assert c.get(f"/emergency-access/{rq}/patient-record", headers=D2).status_code in (403, 404)
# 5. forged / tampered token and wrong-signature token are refused
tok = A["Authorization"].split()[1]
assert c.get("/my/export", headers={"Authorization": "Bearer " + tok[:-3] + "abc"}).status_code == 401
assert c.get("/my/export", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
# 6. oversize body, honeypot, no CORS by default, docs on in dev
assert c.post("/contact", content=b"x" * 1_200_000, headers={"content-type": "application/json"}).status_code == 413
r = c.post("/contact", json={"name": "Bot", "email": "b@x.io", "message": "buy cheap pills now", "website": "http://spam"}); assert r.status_code == 200
assert all("buy cheap" not in m["message"] for m in c.get("/admin/contact-messages", headers=AD).json())
r = c.post("/auth/register", json={"username": "botuser", "password": PW, "role": "patient", "website": "x"}); assert r.status_code == 200
assert c.post("/auth/login", data={"username": "botuser", "password": PW}).status_code == 401      # honeypot sign-up created nothing
assert "access-control-allow-origin" not in c.get("/ledger/status", headers={"Origin": "http://evil.example"}).headers
assert "<script" not in c.get("/ledger/status").text
print("OK")
'''
def test_security_audit():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=300)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-3000:]

def test_production_mode_hides_docs_and_forces_https():
    code = r'''
import os, sys
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40; os.environ["APP_ENV"] = "production"; os.environ["FORCE_HTTPS"] = "1"
from fastapi.testclient import TestClient
import main
c = TestClient(main.app, base_url="https://testserver")
assert c.get("/docs").status_code == 404 and c.get("/openapi.json").status_code == 404 and c.get("/redoc").status_code == 404
r = c.get("/ledger/status"); assert "max-age" in r.headers["strict-transport-security"], r.headers
r = c.get("/ledger/status", headers={"x-forwarded-proto": "http"}, follow_redirects=False); assert r.status_code == 301 and r.headers["location"].startswith("https://"), r.status_code
print("OK")
'''
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", code, HERE], cwd=tmp, capture_output=True, text=True, timeout=120)
        assert "OK" in p.stdout, p.stdout[-800:] + p.stderr[-2000:]


def test_sql_injection_login_is_rejected():
    """The classic ' OR 1=1 -- login bypass must not work: queries are parameterized (SQLAlchemy)."""
    import subprocess, sys, tempfile, os
    code = r'''
import os, sys
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main
c = TestClient(main.app); PW = "Passw0rd-long-1"
c.post("/auth/register", json={"username": "victim1", "password": PW, "role": "patient"})
for u, p in (("' OR 1=1 --", "x"), ("victim1' --", "x"), ("victim1", "' OR '1'='1"), ("admin'--", ""), ("x'; DROP TABLE users; --", "x")):
    r = c.post("/auth/login", data={"username": u, "password": p})
    assert r.status_code in (400, 401, 422, 429) and "access_token" not in r.text, (u, r.status_code, r.text[:80])
assert c.post("/auth/login", data={"username": "victim1", "password": PW}).status_code == 200      # the users table is intact
r = c.post("/auth/register", json={"username": "bob' OR 1=1 --", "password": PW, "role": "patient"})
assert r.status_code in (200, 400, 422)
print("OK")
'''
    here = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", code, here], cwd=tmp, capture_output=True, text=True, timeout=120)
    assert "OK" in p.stdout, p.stdout[-800:] + p.stderr[-1500:]
