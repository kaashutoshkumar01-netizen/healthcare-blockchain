"""Refresh tokens, logout-everywhere on password change, email password reset."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys, time
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40; os.environ["MAIL_DEV_OUTBOX"] = "1"
from fastapi.testclient import TestClient
import main, ratelimit, mailer
from datetime import datetime, timedelta
from database import SessionLocal
from models import User, RefreshToken, PasswordResetToken
from auth import hash_password
c = TestClient(main.app)
PW = "OldPassword123"
def login(u, p=PW): return c.post("/auth/login", data={"username": u, "password": p})
def me(tok): return c.get("/patients", headers={"Authorization": "Bearer " + tok}).status_code
# register with email; duplicate email refused; bad email refused
assert c.post("/auth/register", json={"username": "pat", "password": PW, "role": "patient", "email": "Pat@Example.com"}).status_code == 200
assert c.post("/auth/register", json={"username": "pat2", "password": PW, "role": "patient", "email": "pat@example.com"}).status_code == 409
assert c.post("/auth/register", json={"username": "pat3", "password": PW, "role": "patient", "email": "nope"}).status_code == 422
# login gives both tokens
r = login("pat").json(); a1, r1 = r["access_token"], r["refresh_token"]
assert r["expires_in"] == 900 and r["refresh_expires_in"] == 8 * 3600 and me(a1) in (200, 404)
# refresh rotates
n = c.post("/auth/refresh", json={"refresh_token": r1}).json(); a2, r2 = n["access_token"], n["refresh_token"]
assert r2 != r1 and me(a2) in (200, 404)
# reusing the OLD refresh token = theft signal: everything for this user dies
assert c.post("/auth/refresh", json={"refresh_token": r1}).status_code == 401
assert c.post("/auth/refresh", json={"refresh_token": r2}).status_code == 401
assert me(a2) == 401
assert c.post("/auth/refresh", json={"refresh_token": "garbage"}).status_code == 401
# logout revokes refresh token too
r = login("pat").json(); H = {"Authorization": "Bearer " + r["access_token"]}
assert c.post("/auth/logout", json={"refresh_token": r["refresh_token"]}, headers=H).status_code == 200
assert c.post("/auth/refresh", json={"refresh_token": r["refresh_token"]}).status_code == 401
# expired refresh token
r = login("pat").json()
db = SessionLocal(); db.query(RefreshToken).filter(RefreshToken.revoked == 0).update({"expires_at": datetime.utcnow() - timedelta(seconds=1)}); db.commit(); db.close()
assert c.post("/auth/refresh", json={"refresh_token": r["refresh_token"]}).status_code == 401
# change password = logged out on EVERY device
d1, d2 = login("pat").json(), login("pat").json()
H1 = {"Authorization": "Bearer " + d1["access_token"]}
time.sleep(0.01)
assert c.post("/auth/change-password", json={"old_password": PW, "new_password": "NewPassword1234"}, headers=H1).status_code == 200
assert me(d1["access_token"]) == 401 and me(d2["access_token"]) == 401          # both devices
assert c.post("/auth/refresh", json={"refresh_token": d2["refresh_token"]}).status_code == 401
assert login("pat", "NewPassword1234").status_code == 200
# forgot password: same answer for known and unknown email, nothing leaks
ratelimit.reset(); mailer.outbox.clear()
k = c.post("/auth/forgot-password", json={"email": "pat@example.com"}); u = c.post("/auth/forgot-password", json={"email": "nobody@example.com"})
assert k.status_code == u.status_code == 200 and k.json() == u.json()
assert len(mailer.outbox) == 1 and mailer.outbox[0]["to"] == "pat@example.com" and "#reset=" in mailer.outbox[0]["link"]
tok = mailer.outbox[0]["token"]
sess = login("pat", "NewPassword1234").json()                       # a session that exists before the reset
assert c.post("/auth/reset-password", json={"token": "wrong", "new_password": "ResetPassword123"}).status_code == 400
assert c.post("/auth/reset-password", json={"token": tok, "new_password": "short"}).status_code == 422
assert c.post("/auth/reset-password", json={"token": tok, "new_password": "ResetPassword123"}).status_code == 200
assert c.post("/auth/reset-password", json={"token": tok, "new_password": "AnotherPass1234"}).status_code == 400   # single use
assert login("pat", "NewPassword1234").status_code == 401 and login("pat", "ResetPassword123").status_code == 200
assert me(sess["access_token"]) == 401                                # old sessions ended by the reset
# a newer request cancels the older link; expired link refused
mailer.outbox.clear(); c.post("/auth/forgot-password", json={"email": "pat@example.com"}); c.post("/auth/forgot-password", json={"email": "pat@example.com"})
assert c.post("/auth/reset-password", json={"token": mailer.outbox[0]["token"], "new_password": "ResetPassword999"}).status_code == 400
db = SessionLocal(); db.query(PasswordResetToken).update({"expires_at": datetime.utcnow() - timedelta(minutes=1)}); db.commit(); db.close()
assert c.post("/auth/reset-password", json={"token": mailer.outbox[1]["token"], "new_password": "ResetPassword999"}).status_code == 400
# forgot-password is rate limited (5 per 5 minutes per address)
ratelimit.reset()
codes = [c.post("/auth/forgot-password", json={"email": "x@y.zz"}).status_code for _ in range(6)]
assert codes[:5] == [200] * 5 and codes[5] == 429, codes
# set / read email
ratelimit.reset(); H = {"Authorization": "Bearer " + login("pat", "ResetPassword123").json()["access_token"]}
assert c.put("/auth/email", json={"email": "new@example.com"}, headers=H).status_code == 200
assert c.get("/auth/email", headers=H).json()["email"] == "new@example.com"
assert c.put("/auth/email", json={"email": "bad"}, headers=H).status_code == 422
print("OK")
'''
def test_sessions_refresh_reset():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=300)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
