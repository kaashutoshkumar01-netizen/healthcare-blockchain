import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40; os.environ["MAIL_DEV_OUTBOX"] = "1"
from datetime import datetime, timedelta
from fastapi.testclient import TestClient
import main
from database import SessionLocal
from models import User
from auth import hash_password
c = TestClient(main.app); PW = "Passw0rd-long-1"
db = SessionLocal()
for n, r in (("docA", "doctor"), ("docB", "doctor"), ("admx", "admin"), ("labx", "lab")): db.add(User(username=n, password=hash_password(PW), role=r))
db.commit(); ids = {u.username: u.id for u in db.query(User).all()}; db.close()
def H(u): return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": PW}).json()["access_token"]}
for u in ("pata", "patb"): c.post("/auth/register", json={"username": u, "password": PW, "role": "patient"})
PA, PB, DA, DB, AD, LB = H("pata"), H("patb"), H("docA"), H("docB"), H("admx"), H("labx")
pa = c.post("/patients", json={"name": "Asha", "age": 30, "gender": "F", "phone": "111"}, headers=PA).json()["patient_id"]
pb = c.post("/patients", json={"name": "Ben", "age": 41, "gender": "M", "phone": "222"}, headers=PB).json()["patient_id"]
day = (datetime.utcnow() + timedelta(days=3)).strftime("%Y-%m-%d")
def book(h, doc, t, why="follow-up visit"): return c.post("/appointments", json={"doctor_id": ids[doc], "slot": f"{day}T{t}", "reason": why}, headers=h)
# slots
free = c.get(f"/appointments/slots?doctor_id={ids['docA']}&date={day}", headers=PA).json()
assert free[0].endswith("09:00") and free[-1].endswith("16:30") and len(free) == 16, free
r = book(PA, "docA", "10:00"); assert r.status_code == 200 and r.json()["status"] == "REQUESTED", r.text
aid = r.json()["id"]
assert f"{day}T10:00" not in c.get(f"/appointments/slots?doctor_id={ids['docA']}&date={day}", headers=PA).json()
# rules
assert book(PB, "docA", "10:00").status_code == 409                       # slot taken
assert book(PB, "docB", "10:00").status_code == 200                       # another doctor, same time: fine
assert book(PA, "docB", "10:00").status_code == 409                       # patient already booked at that time
assert book(PA, "docA", "10:15").status_code == 422 and book(PA, "docA", "08:00").status_code == 422 and book(PA, "docA", "17:00").status_code == 422
assert c.post("/appointments", json={"doctor_id": ids["docA"], "slot": "2020-01-01T10:00", "reason": "past time"}, headers=PA).status_code == 422
assert c.post("/appointments", json={"doctor_id": ids["labx"], "slot": f"{day}T11:00", "reason": "not a doctor"}, headers=PA).status_code == 404
assert c.post("/appointments", json={"doctor_id": ids["docA"], "slot": f"{day}T11:00", "reason": "x"}, headers=PA).status_code == 422
assert book(DA, "docB", "11:00").status_code == 403 and book(AD, "docB", "11:00").status_code == 403    # only patients book
assert c.post("/appointments", json={}).status_code == 401
# visibility: each side sees only its own
mine = c.get("/my/appointments", headers=PA).json(); assert [x["id"] for x in mine] == [aid] and mine[0]["doctor"] == "docA"
d = c.get("/doctor/appointments", headers=DA).json(); assert [x["id"] for x in d] == [aid] and d[0]["patient_id"] == pa and "Asha" not in str(d)
assert c.get("/doctor/appointments", headers=DB).json()[0]["patient_id"] == pb
assert c.get("/doctor/appointments", headers=PA).status_code == 403 and c.get("/my/appointments", headers=DA).status_code == 403
# booking does NOT open the record
assert c.get(f"/doctor/patient/{pa}", headers=DA).status_code == 403
# decisions: only the booked doctor, only valid transitions
assert c.post(f"/doctor/appointments/{aid}/decision", json={"action": "confirm"}, headers=DB).status_code == 404
assert c.post(f"/doctor/appointments/{aid}/decision", json={"action": "complete"}, headers=DA).status_code == 409
assert c.post(f"/doctor/appointments/{aid}/decision", json={"action": "nonsense"}, headers=DA).status_code == 422
assert c.post(f"/doctor/appointments/{aid}/decision", json={"action": "confirm"}, headers=PA).status_code == 403
assert c.post(f"/doctor/appointments/{aid}/decision", json={"action": "confirm"}, headers=DA).json()["status"] == "CONFIRMED"
assert c.post(f"/doctor/appointments/{aid}/decision", json={"action": "confirm"}, headers=DA).status_code == 409
assert c.post(f"/doctor/appointments/{aid}/decision", json={"action": "complete"}, headers=DA).json()["status"] == "COMPLETED"
assert c.post(f"/my/appointments/{aid}/cancel", headers=PA).status_code == 409                         # finished: cannot cancel
# cancel + another patient cannot touch it
r2 = book(PA, "docA", "14:00").json()["id"]
assert c.post(f"/my/appointments/{r2}/cancel", headers=PB).status_code == 404
assert c.post(f"/my/appointments/{r2}/cancel", headers=PA).json()["status"] == "CANCELLED"
assert f"{day}T14:00" in c.get(f"/appointments/slots?doctor_id={ids['docA']}&date={day}", headers=PA).json()   # slot is free again
r3 = book(PA, "docA", "15:00").json()["id"]
assert c.post(f"/doctor/appointments/{r3}/decision", json={"action": "decline"}, headers=DA).json()["status"] == "DECLINED"
# max open
for t in ("09:00", "09:30", "10:30", "11:00", "11:30"): assert book(PA, "docA", t).status_code == 200, t
assert book(PA, "docA", "12:00").status_code == 409
# ledger holds ids, never the reason text; patient sees the events
h = c.get("/my/access-history", headers=PA).json(); ev = {x["event"] for x in h}
assert {"APPOINTMENT_REQUESTED", "APPOINTMENT_CONFIRMED", "APPOINTMENT_COMPLETED", "APPOINTMENT_CANCELLED", "APPOINTMENT_DECLINED"} <= ev, ev
import ledger_bridge
assert "follow-up" not in str([b.patient_record for b in ledger_bridge.get_ledger().chain])
assert ledger_bridge.get_ledger().is_chain_valid() if hasattr(ledger_bridge.get_ledger(), "is_chain_valid") else True
# export and stats
x = c.get("/my/export", headers=PA).json(); assert x["summary"]["appointments"] == 8 and x["appointments"][0]["doctor_username"] in ("docA", "docB"), x["summary"]
assert "Ben" not in str(x)
assert c.get("/admin/stats", headers=AD).json()["appointments"] == 9
# charts: role-guarded, counts only
ch = c.get("/admin/charts", headers=AD).json()
assert ch["users_by_role"]["patient"] == 2 and ch["appointments_by_status"]["COMPLETED"] == 1 and len(ch["appointments_per_day"]) == 14, ch
assert "Asha" not in str(ch) and c.get("/admin/charts", headers=DA).status_code == 403 and c.get("/admin/charts").status_code == 401
rc = c.get("/research/charts", headers=DA); assert rc.status_code == 200 and rc.json()["admissions_total"] == 0
assert c.get("/research/charts", headers=PA).status_code == 403 and c.get("/research/charts", headers=AD).status_code == 403
# reschedule
ra = book(PB, "docA", "13:00").json()["id"]
assert c.post(f"/my/appointments/{ra}/reschedule", json={"slot": f"{day}T10:00"}, headers=PB).status_code == 409      # taken by pata
assert c.post(f"/my/appointments/{ra}/reschedule", json={"slot": f"{day}T13:30"}, headers=PA).status_code == 404      # not yours
assert c.post(f"/my/appointments/{ra}/reschedule", json={"slot": f"{day}T13:45"}, headers=PB).status_code == 422
c.post(f"/doctor/appointments/{ra}/decision", json={"action": "confirm"}, headers=DA)
mv = c.post(f"/my/appointments/{ra}/reschedule", json={"slot": f"{day}T13:30"}, headers=PB).json(); assert mv["status"] == "REQUESTED", mv
assert f"{day}T13:00" in c.get(f"/appointments/slots?doctor_id={ids['docA']}&date={day}", headers=PB).json()
assert c.post(f"/my/appointments/{aid}/reschedule", json={"slot": f"{day}T16:00"}, headers=PA).status_code == 409    # completed
# email notice: only when an address is on file; only date, time, status
import mailer; mailer.outbox.clear()
c.put("/auth/email", json={"email": "pat.b@example.com"}, headers=PB)
c.post(f"/doctor/appointments/{ra}/decision", json={"action": "confirm"}, headers=DA)
assert len(mailer.outbox) == 1 and mailer.outbox[0]["to"] == "pat.b@example.com" and "confirmed" in mailer.outbox[0]["body"], mailer.outbox
assert "Ben" not in mailer.outbox[0]["body"] and "follow-up" not in mailer.outbox[0]["body"]
# deletion cancels open appointments and wipes the reason text
c.post("/my/deletion-request", headers=PA)
dr = c.get("/admin/deletion-requests", headers=AD).json()[0]["id"]; c.post(f"/admin/deletion-requests/{dr}/complete", headers=AD)
from models import Appointment
db = SessionLocal(); rows = db.query(Appointment).filter(Appointment.patient_id == pa).all()
assert rows and all(a.reason == "(deleted)" for a in rows) and not any(a.status in ("REQUESTED", "CONFIRMED") for a in rows); db.close()
print("OK")
'''
def test_appointments_and_charts():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=200)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
