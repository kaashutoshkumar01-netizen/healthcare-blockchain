import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys, re
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40; os.environ["MAIL_DEV_OUTBOX"] = "1"
from fastapi.testclient import TestClient
import main, mailer, ratelimit
from database import SessionLocal
from models import PasswordResetCode, DisabledUser
c = TestClient(main.app); PW = "Passw0rd-long-1"; EM = "otp.user@example.com"
c.post("/auth/register", json={"username": "otpuser", "password": PW, "role": "patient", "email": EM})
def ask(): ratelimit.reset(); mailer.outbox.clear(); r = c.post("/auth/forgot-password", json={"email": EM}); assert r.status_code == 200; return mailer.outbox[-1]
m = ask(); code = m["code"]
assert re.fullmatch(r"\d{6}", code), code                                   # exactly 6 digits (leading zeros allowed)
db = SessionLocal(); row = db.query(PasswordResetCode).order_by(PasswordResetCode.id.desc()).first()
assert code not in row.code_hash and len(row.code_hash) == 64; db.close()   # only a keyed hash is stored
V = lambda e, k: c.post("/auth/verify-code", json={"email": e, "code": k})
ratelimit.reset()
assert V(EM, "12345").status_code == 422 and V(EM, "1234567").status_code == 422 and V(EM, "abcdef").status_code == 422      # format
wrong = "000000" if code != "000000" else "000001"
assert V(EM, wrong).status_code == 400 and V("nobody@example.com", code).status_code == 400
assert V(EM, wrong).json()["detail"] == V("nobody@example.com", wrong).json()["detail"]                                       # same answer: no account enumeration
ok = V(EM, code); assert ok.status_code == 200 and "reset_token" in ok.json(), ok.text
assert V(EM, code).status_code == 400                                       # single use
r = c.post("/auth/reset-password", json={"token": ok.json()["reset_token"], "new_password": "BrandNewPass12345"}); assert r.status_code == 200, r.text
assert c.post("/auth/login", data={"username": "otpuser", "password": "BrandNewPass12345"}).status_code == 200            # the code really let the user in
# five wrong tries burn the code, even the right one then fails
m = ask(); code = m["code"]; wrong = "000000" if code != "000000" else "000001"
for _ in range(5): assert V(EM, wrong).status_code == 400; ratelimit.reset()
assert V(EM, code).status_code == 400
# a new request replaces the old code
m1 = ask(); m2 = ask() if False else None
ratelimit.reset(); mailer.outbox.clear(); c.post("/auth/forgot-password", json={"email": EM}); first = mailer.outbox[-1]["code"]
ratelimit.reset(); c.post("/auth/forgot-password", json={"email": EM}); second = mailer.outbox[-1]["code"]
ratelimit.reset()
if first != second: assert V(EM, first).status_code == 400
assert V(EM, second).status_code == 200
# expiry
from datetime import datetime, timedelta
m = ask(); code = m["code"]; db = SessionLocal(); r_ = db.query(PasswordResetCode).order_by(PasswordResetCode.id.desc()).first(); r_.expires_at = datetime.utcnow() - timedelta(seconds=1); db.commit(); db.close()
ratelimit.reset(); assert V(EM, code).status_code == 400
# disabled account cannot use a code
m = ask(); code = m["code"]; db = SessionLocal(); from models import UserEmail; uid = db.query(UserEmail).filter_by(email=EM).first().user_id; db.add(DisabledUser(user_id=uid)); db.commit(); db.close()
ratelimit.reset(); assert V(EM, code).status_code == 400
# rate limit: 10 tries per 5 minutes per address
ratelimit.reset(); codes = [V(EM, "999999").status_code for _ in range(12)]; assert 429 in codes, codes
print("OK")
'''
def test_otp_six_digit_code():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=200)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
