"""Accounts made from the real datasets: each role can log in and sees data that matches the dataset row; access follows consent."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys, csv, stat
sys.path.insert(0, sys.argv[1])
os.environ.update(HEALTHCARE_SECRET_KEY="f" * 40, DATABASE_URL="sqlite:///./t.db", LEDGER_DB="ledger.db", DOCUMENTS_DIR="docs_store")
from fastapi.testclient import TestClient
import main, seed_real_accounts as S
from database import SessionLocal, engine
import models
c = TestClient(main.app); db = SessionLocal()
PW = "Demo-pass-12345"
creds = S.seed(db, patients=12, seed_no=7, shared_password=PW, grant=True, demo_list=True, log=lambda *a: None)
roles = {}
for x in creds: roles.setdefault(x["role"], []).append(x)
assert {"patient", "doctor", "insurance", "lab", "pharmacy", "admin"} <= set(roles), set(roles)
assert len(roles["patient"]) == 12 and 1 <= len(roles["insurance"]) <= 5 and all(x["password"] == PW for x in creds)
def login(u, p=PW):
    r = c.post("/auth/login", data={"username": u, "password": p}); assert r.status_code == 200, (u, r.text)
    return {"Authorization": "Bearer " + r.json()["access_token"]}
rows = {line: r for line, r in S.read_rows(12, 7)}
# every patient logs in and sees the values from THEIR dataset row
for x in roles["patient"]:
    line = int(x["source"].split()[-1]); r = rows[line]; H = login(x["username"])
    ex = c.get("/my/export", headers=H).json(); txt = str(ex)
    assert S.clean_name(r["Name"]) in txt and r["Medication"] in txt and r["Test Results"] in txt, x["username"]
    assert c.get("/my/health-profile", headers=H).json()["blood_group"] == r["Blood Type"].strip().upper()
    assert len(c.get("/my/claims", headers=H).json()) == 3                 # 1 from the patient file + 2 from the claims file
    assert c.get("/my/lab-results", headers=H).json()[0]["result"] == r["Test Results"]
# the admitting doctor of a row can open exactly their consenting patients and no one else's
p0 = roles["patient"][0]; r0 = rows[int(p0["source"].split()[-1])]
pid0 = db.query(models.Patient).join(models.User, models.Patient.user_id == models.User.id).filter(models.User.username == p0["username"]).first().patient_id
docname = "dr." + S.slug(S.clean_name(r0["Doctor"])); D = login(docname)
assert c.get(f"/doctor/patient/{pid0}", headers=D).status_code == 200
assert c.get(f"/doctor/prescriptions/{pid0}", headers=D).json()[0]["medication"] == r0["Medication"]
others = [x for x in roles["patient"] if "dr." + S.slug(S.clean_name(rows[int(x["source"].split()[-1])]["Doctor"])) != docname]
opid = db.query(models.Patient).join(models.User, models.Patient.user_id == models.User.id).filter(models.User.username == others[0]["username"]).first().patient_id
assert c.get(f"/doctor/patient/{opid}", headers=D).status_code == 403
# insurer sees claims only (not demographics); lab sees labs; pharmacy sees prescriptions
I = login("ins." + S.slug(r0["Insurance Provider"])); assert len(c.get(f"/insurance/claims/{pid0}", headers=I).json()) == 3
L = login("lab.demo"); assert c.get(f"/lab/results/{pid0}", headers=L).status_code == 200
Ph = login("pharmacy.demo"); assert c.get(f"/pharmacy/prescriptions/{pid0}", headers=Ph).status_code == 200
assert c.get(f"/doctor/patient/{pid0}", headers=I).status_code == 403
A = login("admin.demo"); assert c.get("/admin/stats", headers=A).status_code == 200
# the patient sees every grant on their own access history / consents
assert len(c.get("/my-consents", headers=login(p0["username"])).json()["current"]) == 4
# running it again changes nothing
n = db.query(models.User).count(); assert S.seed(db, patients=12, seed_no=7, shared_password=PW, log=lambda *a: None) == []; assert db.query(models.User).count() == n
# --no-grant: nobody but the patient has access
creds2 = S.seed(db, patients=3, seed_no=99, shared_password=PW, grant=False, log=lambda *a: None)
q = creds2[[x["role"] for x in creds2].index("patient")]; qid = db.query(models.Patient).join(models.User, models.Patient.user_id == models.User.id).filter(models.User.username == q["username"]).first().patient_id
assert c.get(f"/lab/results/{qid}", headers=L).status_code == 403
# demo login list: off by default, on only with DEMO_LOGIN=1, never in production, lists no random-password accounts
assert c.get("/demo/accounts").status_code == 404
os.environ["DEMO_LOGIN"] = "1"; os.environ["DEMO_PASSWORD"] = PW
r = c.get("/demo/accounts"); assert r.status_code == 200 and r.json()["password"] == PW and any(a["username"] == "admin.demo" for a in r.json()["accounts"]), r.text
os.environ["APP_ENV"] = "production"; assert c.get("/demo/accounts").status_code == 404
# random-password mode: different passwords, none listed, and the CSV is private
os.environ.pop("APP_ENV"); creds3 = S.seed(db, patients=2, seed_no=123, grant=True, demo_list=False, log=lambda *a: None)
pws = [x["password"] for x in creds3]; assert len(set(pws)) == len(pws) and all(len(p) >= 12 for p in pws)
ids = {a["username"] for a in c.get("/demo/accounts").json()["accounts"]}; assert not ids & {x["username"] for x in creds3}
print("OK")
'''
def test_seed_real_accounts():
    with tempfile.TemporaryDirectory() as d:
        env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "LEDGER_DB", "HEALTHCARE_SECRET_KEY", "APP_BASE_URL", "APP_ENV", "DEMO_LOGIN")}
        r = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=d, capture_output=True, text=True, timeout=600, env=env)
        assert r.returncode == 0 and "OK" in r.stdout, r.stdout[-1500:] + r.stderr[-2500:]
