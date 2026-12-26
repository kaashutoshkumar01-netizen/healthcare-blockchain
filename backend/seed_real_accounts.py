"""Create login accounts for patients, doctors, insurers, a lab, a pharmacy and an admin FROM THE PUBLIC DATASETS in datasets/real_data/ (admissions and claims data are synthetic).

  python seed_real_accounts.py --patients 40                       # random password per account, written to a private file
  python seed_real_accounts.py --patients 40 --shared-password 'Demo-pass-12345' --demo-list   # one password, shown on a DEMO login page

What comes from the data (healthcare_patients_dataset.csv, 55,500 admissions):
  patient name, age, gender, blood type, medical condition, medication, test result, hospital, admitting doctor, insurance provider, billing amount.
  Each patient gets an account, a health summary (blood type, condition, medication), one lab result, one prescription by the admitting doctor, and one claim.
  The admitting DOCTOR of that row gets a doctor account; the row's INSURANCE PROVIDER gets an insurer account (5 exist in the data).
From healthcare_claims_transactions.xlsx (1,000 claims): 2 claims per patient. The two files share no patient key, so they are paired in order; that pairing is arbitrary.
NOT from the data: the lab, pharmacy and admin accounts, and the phone number (the data has none).
With --grant (default on) each seeded staff account gets the patient's consent for only what it needs (doctor: demographics, labs, prescriptions; insurer: claims;
lab: labs; pharmacy: prescriptions), recorded on the ledger like a real grant. Use --no-grant to start with nobody having access.
The datasets say their own people are synthetic (Faker); names are cleaned to normal capitals. Do not treat these as real patients.
"""
import argparse, csv, os, random, re, secrets, stat, sys
from datetime import datetime
from pathlib import Path

import openpyxl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from auth import hash_password
from database import SessionLocal, engine
import ledger_bridge
from models import (Base, Consent, ConsentScope, DemoAccount, HealthProfile, InsuranceClaim, LabResult, Patient, Prescription, User, UserHospital)
from patient_integrity_service import (
    enqueue_patient_fingerprint,
    process_pending_events,
)


DATA = Path(__file__).resolve().parent / "datasets" / "real_data"
BLOOD = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")


def clean_name(s):
    return " ".join(w.capitalize() for w in re.sub(r"[^A-Za-z' .-]", "", s or "").split())[:80]


def slug(s):
    return re.sub(r"[^a-z0-9]+", ".", s.lower()).strip(".")


def read_rows(n, seed):
    with open(DATA / "healthcare_patients_dataset.csv", newline="", encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    idx = sorted(random.Random(seed).sample(range(len(rows)), min(n, len(rows))))
    return [(i + 2, rows[i]) for i in idx]           # i+2 = line number in the CSV file (header is line 1)


def read_claims():
    ws = openpyxl.load_workbook(DATA / "healthcare_claims_transactions.xlsx", read_only=True).active
    it = ws.iter_rows(values_only=True); head = next(it)
    return [dict(zip(head, r)) for r in it if r and r[0]]


def seed(db, patients=40, seed_no=1, shared_password=None, grant=True, demo_list=False, log=print):
    """Returns a list of dicts (role, username, password, name, hospital, source). Existing usernames are skipped (password unknown, so not listed)."""
    creds, users = [], {}

    def user(username, role, label, source, hospital=None):
        u = db.query(User).filter(User.username == username).first()
        if u:
            users[username] = u
            return u, False
        pw = shared_password or secrets.token_urlsafe(14)
        u = User(username=username, password=hash_password(pw), role=role); db.add(u); db.flush()
        if hospital:
            db.add(UserHospital(user_id=u.id, hospital=hospital[:80]))
        if demo_list and shared_password:
            db.add(DemoAccount(user_id=u.id, label=label[:120], source=source))
        creds.append({"role": role, "username": username, "password": pw, "name": label, "hospital": hospital or "", "source": source})
        users[username] = u
        return u, True

    def grant_consent(pat, staff, scopes, purpose):
        c = Consent(patient_id=pat.patient_id, doctor_id=staff.id, status="GRANTED", created_at=datetime.utcnow()); db.add(c); db.flush()
        db.add(ConsentScope(consent_id=c.id, scopes=",".join(scopes), purpose=purpose)); db.commit()
        ledger_bridge.record_event("CONSENT_GRANTED", patient_id=pat.patient_id, doctor_id=staff.id, consent_id=c.id, scopes=scopes, purpose=purpose)

    claims = read_claims(); ci = 0
    lab, _ = user("lab.demo", "lab", "Lab (demo account)", "not from the dataset")
    pharm, _ = user("pharmacy.demo", "pharmacy", "Pharmacy (demo account)", "not from the dataset")
    adm, _ = user("admin.demo", "admin", "Admin (demo account)", "not from the dataset")
    db.commit()
    for line, r in read_rows(patients, seed_no):
        name = clean_name(r["Name"]); dname = clean_name(r["Doctor"]); hosp = clean_name(r["Hospital"]) or r["Hospital"].strip()
        insurer_name = r["Insurance Provider"].strip()
        pu_name = f"{slug(name)}.{line}"
        if db.query(User).filter(User.username == pu_name).first():
            continue                                    # already seeded
        src = f"dataset row {line}"
        pu, _ = user(pu_name, "patient", f"Patient: {name} ({r['Medical Condition']}, {insurer_name})", src, hosp)
        pat = Patient(user_id=pu.id, name=name, age=int(float(r["Age"])), gender=r["Gender"].strip() or "Unknown", phone="not given"); db.add(pat); db.flush()

        # Create the patient fingerprint in the same SQL transaction.
        integrity_event = enqueue_patient_fingerprint(db, pat)

        bt = r["Blood Type"].strip().upper()
        db.add(HealthProfile(patient_id=pat.patient_id, blood_group=bt if bt in BLOOD else None, conditions=r["Medical Condition"][:300],
                             medications=r["Medication"][:300], updated_at=datetime.utcnow()))
        du, _ = user(f"dr.{slug(dname)}", "doctor", f"Doctor: {dname} ({hosp})", f"dataset row {line}", hosp)
        iu, _ = user(f"ins.{slug(insurer_name)}", "insurance", f"Insurer: {insurer_name}", "dataset insurance provider")
        lr = LabResult(patient_id=pat.patient_id, lab_user_id=lab.id, test_name="Admission test (from dataset)", result=r["Test Results"]); db.add(lr)
        rx = Prescription(patient_id=pat.patient_id, doctor_id=du.id, medication=r["Medication"], dosage="not recorded in the dataset"); db.add(rx)
        amt = abs(float(r["Billing Amount"] or 0)) or 1.0
        cl = InsuranceClaim(patient_id=pat.patient_id, amount=round(amt, 2), description=f"{r['Medical Condition']}: {r['Admission Type']} admission (dataset row {line})"[:300]); db.add(cl)
        extra = []
        for _i in range(2):
            c = claims[ci % len(claims)]; ci += 1
            status = {"Paid": "APPROVED", "Denied": "REJECTED"}.get(str(c.get("Claim Status")), "SUBMITTED")
            e = InsuranceClaim(patient_id=pat.patient_id, amount=float(c["Billed Amount"] or 1), status=status,
                               description=f"Claim {c['Claim ID']}: procedure {c['Procedure Code']}, diagnosis {c['Diagnosis Code']}, {c['Insurance Type']}"[:300])
            if status != "SUBMITTED":
                e.decided_by, e.decided_at = iu.id, c.get("Date of Service") or datetime.utcnow()
            db.add(e); extra.append(e)
        db.commit()

        # Anchor the fingerprint before reporting this seeded patient as ready.
        integrity_result = process_pending_events(
            db, event_id=integrity_event.event_id
        )
        db.refresh(integrity_event)

        if integrity_event.status != "ANCHORED":
            raise RuntimeError(
                f"Patient {pat.patient_id} fingerprint was not anchored: "
                f"{integrity_event.last_error or integrity_result}"
            )

        ledger_bridge.record_event("LAB_RESULT_ADDED", patient_id=pat.patient_id, doctor_id=lab.id, result_id=lr.id, source="dataset seed")
        ledger_bridge.record_event("PRESCRIPTION_CREATED", patient_id=pat.patient_id, doctor_id=du.id, prescription_id=rx.id, source="dataset seed")
        for x in [cl] + extra:
            ledger_bridge.record_event("CLAIM_SUBMITTED", patient_id=pat.patient_id, claim_id=x.id, source="dataset seed")
            if x.status != "SUBMITTED":
                ledger_bridge.record_event("CLAIM_" + x.status, patient_id=pat.patient_id, doctor_id=iu.id, claim_id=x.id, source="dataset seed")
        if grant:
            grant_consent(pat, du, ["demographics", "labs", "prescriptions"], "treatment")
            grant_consent(pat, iu, ["claims"], "billing")
            grant_consent(pat, lab, ["labs"], "lab_testing")
            grant_consent(pat, pharm, ["prescriptions"], "treatment")
    db.commit()
    log(f"created {len(creds)} accounts for {patients} dataset patients")
    return creds


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--patients", type=int, default=40); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--shared-password", help="one password for all accounts (12+ characters). DEMO servers only.")
    ap.add_argument("--demo-list", action="store_true", help="list the accounts on the login page when the server runs with DEMO_LOGIN=1 (needs --shared-password)")
    ap.add_argument("--no-grant", action="store_true"); ap.add_argument("--out", default="seeded_accounts.csv")
    a = ap.parse_args()
    if a.shared_password and len(a.shared_password) < 12:
        sys.exit("ERROR: password must have at least 12 characters.")
    if a.demo_list and not a.shared_password:
        sys.exit("ERROR: --demo-list needs --shared-password (a list of random passwords cannot be shown).")
    Base.metadata.create_all(bind=engine); db = SessionLocal()
    try:
        creds = seed(db, a.patients, a.seed, a.shared_password, not a.no_grant, a.demo_list)
    finally:
        db.close()
    fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=["role", "username", "password", "name", "hospital", "source"]); w.writeheader(); w.writerows(creds)
    print(f"wrote {a.out} (private file, mode 600). Delete it once the passwords are handed out.")
    for role in ("admin", "doctor", "insurance", "lab", "pharmacy", "patient"):
        first = next((c for c in creds if c["role"] == role), None)
        if first: print(f"  {role:10s} {first['username']}   ({first['name']})")


if __name__ == "__main__":
    main()
