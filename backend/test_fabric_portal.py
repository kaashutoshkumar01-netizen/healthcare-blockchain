"""Patient / doctor access rules of the Fabric dashboard (/fabric/portal/*), with a small in-memory stand-in for the Fabric
chaincode so it runs without a network. The same rules were also run against a live 5-hospital Fabric network (see docs/FABRIC_ROLES.md).
Checks: a patient sees only their own records; a doctor sees only records whose consent approves their hospital (or home hospital);
retrieve/transfer by a hospital the patient has not approved is refused or DENIED; admin and unassigned doctors are rejected here."""
import base64, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))

CODE = r'''
import os, sys, json, base64
sys.path.insert(0, sys.argv[1])
os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from fastapi.testclient import TestClient
import main
import fabric_client as fc, fabric_storage_flow as flow
from routers import fabric_portal as fp
from database import SessionLocal
from models import User, UserHospital, Patient
from auth import hash_password

CONS, STORE = {}, {}
fc.configured = lambda: True
fc._orgs_all = lambda: list("ABCDE")
fc.query = lambda org, fn, pid: CONS.get(pid, {}) if fn == "GetConsent" else []
fc.consent = lambda pid: {"consent": CONS.get(pid, {})}
fc.audit = lambda pid: {"audit": []}
def reg(pid, js, home): CONS[pid] = {"approvedHospitals": json.loads(js), "homeHospital": "Hospital%sMSP" % home}
fc.register_patient = reg
def retr(pid, rid, to):
    ok = fp._covers(CONS[pid], to)
    r = {"hospital": "Hospital%sMSP" % to, "fabric_authorization": "GRANTED" if ok else "DENIED", "success": ok, "integrity": "SHA256-VERIFIED" if ok else "NOT-FETCHED", "fabric_audit_verified": ok}
    if ok: r["data"] = STORE[pid + "|" + rid]
    return r
flow.retrieve = retr
flow.load = lambda: {k: {"filename": "f.txt", "size": len(v), "backend": "ipfs", "encrypted": True} for k, v in STORE.items()}
def upl(pid, rid, fn, data, backend, enc, frm): STORE[pid + "|" + rid] = data; return {"fabric_committed": True, "hospital": "Hospital" + frm + "MSP"}
flow.upload = upl

c = TestClient(main.app)
db = SessionLocal()
def mk(u, role, hosp=None, pat=False):
    x = User(username=u, password=hash_password(u * 12), role=role); db.add(x); db.commit(); db.refresh(x)
    if hosp: db.add(UserHospital(user_id=x.id, hospital=hosp))
    if pat: db.add(Patient(user_id=x.id, name=u, age=1, gender="F", phone="1"))
    db.commit()
mk("adm", "admin"); mk("p1", "patient", "Hospital B", True); mk("p2", "patient", None, True)
mk("dA", "doctor", "Hospital A"); mk("dC", "doctor", "Hospital C"); mk("dX", "doctor")
def H(u): return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": u * 12}).json()["access_token"]}
T = {u: H(u) for u in ["adm", "p1", "p2", "dA", "dC", "dX"]}
def P(u, p, j): return c.post("/fabric/portal" + p, headers=T[u], json=j)
def G(u, p): return c.get("/fabric/portal" + p, headers=T[u])
res = {}
res["admin_me"] = G("adm", "/me").status_code
res["unassigned_doctor"] = G("dX", "/me").status_code
res["p1_enable"] = P("p1", "/enable", {"approved_hospitals": ["C"]}).json()["approved"]
res["p1_again"] = P("p1", "/enable", {"approved_hospitals": []}).status_code
P("p2", "/enable", {"approved_hospitals": []})
b64 = lambda b: base64.b64encode(b).decode()
res["p1_upload"] = P("p1", "/upload", {"patient_id": "PT1", "record_id": "R1", "filename": "a.txt", "content_b64": b64(b"one")}).status_code
res["p1_upload_other"] = P("p1", "/upload", {"patient_id": "PT2", "record_id": "R2", "filename": "a.txt", "content_b64": b64(b"x")}).status_code
P("p2", "/upload", {"patient_id": "PT2", "record_id": "R2", "filename": "b.txt", "content_b64": b64(b"two")})
ids = lambda u: sorted(r["patient_id"] for r in G(u, "/records").json()["records"])
res["lists"] = [ids("p1"), ids("p2"), ids("dC"), ids("dA")]
res["dA_retrieve_PT1"] = P("dA", "/retrieve", {"patient_id": "PT1", "record_id": "R1"}).status_code
res["p1_retrieve_PT2"] = P("p1", "/retrieve", {"patient_id": "PT2", "record_id": "R2"}).status_code
r = P("dC", "/retrieve", {"patient_id": "PT1", "record_id": "R1"}).json()
res["dC_retrieve"] = base64.b64decode(r["content_b64"]) == b"one"
res["dC_to_B"] = P("dC", "/transfer", {"patient_id": "PT1", "record_id": "R1", "to_hospital": "B"}).json()["success"]
res["dC_to_D"] = P("dC", "/transfer", {"patient_id": "PT1", "record_id": "R1", "to_hospital": "D"}).json()["fabric_authorization"]
res["p1_to_E"] = P("p1", "/transfer", {"patient_id": "PT1", "record_id": "R1", "to_hospital": "E"}).json()["fabric_authorization"]
res["dA_transfer"] = P("dA", "/transfer", {"patient_id": "PT1", "record_id": "R1", "to_hospital": "B"}).status_code
res["p1_audit_PT2"] = G("p1", "/audit/PT2").status_code
res["admin_routes_for_patient"] = c.get("/fabric/status", headers=T["p1"]).status_code
print("RESULT" + json.dumps(res))
'''


def test_fabric_portal_roles():
    import json
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, DATABASE_URL="sqlite:///" + os.path.join(d, "t.db"), LEDGER_DB_PATH=os.path.join(d, "l.db"),
                   FABRIC_STORE_FILE=os.path.join(d, "s.json"))
        out = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=d, env=env, capture_output=True, text=True, timeout=180)
        line = [l for l in out.stdout.splitlines() if l.startswith("RESULT")]
        assert line, out.stdout[-800:] + out.stderr[-1500:]
        r = json.loads(line[0][6:])
    assert r["admin_me"] == 403 and r["unassigned_doctor"] == 400
    assert r["p1_enable"] == ["B", "C"] and r["p1_again"] == 409
    assert r["p1_upload"] == 200 and r["p1_upload_other"] == 403
    assert r["lists"] == [["PT1"], ["PT2"], ["PT1"], ["PT2"]]
    assert r["dA_retrieve_PT1"] == 403 and r["p1_retrieve_PT2"] == 403 and r["dC_retrieve"] is True
    assert r["dC_to_B"] is True and r["dC_to_D"] == "DENIED" and r["p1_to_E"] == "DENIED"
    assert r["dA_transfer"] == 403 and r["p1_audit_PT2"] == 403 and r["admin_routes_for_patient"] == 403
