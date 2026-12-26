"""The appointment rules work without FastAPI (domain layer) - checks that need no HTTP."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
from datetime import datetime, timedelta
import main
from database import SessionLocal
from models import User, Patient
from domain import DomainError, appointments as ap
db = SessionLocal()
d = User(username="d", password="x", role="doctor"); p = User(username="p", password="x", role="patient"); db.add_all([d, p]); db.commit()
pt = Patient(name="A", age=3, gender="F", phone="1", user_id=p.id); db.add(pt); db.commit()
day = (datetime.utcnow() + timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0)
slot = day.isoformat(timespec="minutes")
a = ap.book(db, pt, d.id, slot, "checkup"); assert a.status == "REQUESTED"
for bad in ("2020-01-01T10:00", day.replace(minute=15).isoformat(timespec="minutes"), day.replace(hour=20).isoformat(timespec="minutes"), "nope"):
    try: ap.book(db, pt, d.id, bad, "x y z"); raise SystemExit("accepted " + bad)
    except DomainError as e: assert e.status == 422
try: ap.book(db, pt, d.id, slot, "again"); raise SystemExit("double booking")
except DomainError as e: assert e.status == 409
assert slot not in ap.free_slots(db, d.id, day.date().isoformat())
try: ap.decide(db, d, a.id, "complete"); raise SystemExit("complete before confirm")
except DomainError as e: assert e.status == 409
assert ap.decide(db, d, a.id, "confirm").status == "CONFIRMED" and ap.decide(db, d, a.id, "complete").status == "COMPLETED"
try: ap.cancel(db, pt, a.id); raise SystemExit("cancel completed")
except DomainError as e: assert e.status == 409
print("OK")
'''
def test_domain_rules():
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=d, capture_output=True, text=True, timeout=120)
        assert "OK" in r.stdout, r.stdout[-800:] + r.stderr[-2500:]
