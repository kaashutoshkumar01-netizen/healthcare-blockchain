"""Lab, pharmacy and insurance workflows. Each staff action needs the patient's current consent."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from access import my_patient, require_consent, role_required
from database import get_db
from models import Appointment, Consent, EmergencyAccessLog, InsuranceClaim, LabResult, Prescription, User
from routers.authentication import get_current_user
import integrity
import ledger_bridge

router = APIRouter()


def _iso(dt):
    return dt.isoformat() + "Z" if dt else None


# ---------------- LAB ----------------
class LabResultIn(BaseModel):
    patient_id: int = Field(gt=0)
    test_name: str = Field(min_length=2, max_length=100)
    result: str = Field(min_length=1, max_length=500)


def _lab_dict(r):
    return {"id": r.id, "patient_id": r.patient_id, "test_name": r.test_name, "result": r.result,
            "lab_user_id": r.lab_user_id, "at": _iso(r.created_at)}


@router.post("/lab/results")
def add_lab_result(body: LabResultIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "lab")
    require_consent(db, body.patient_id, user, "LAB_RESULT_ADD", scope="labs")
    r = LabResult(patient_id=body.patient_id, lab_user_id=user.id, test_name=body.test_name.strip(), result=body.result.strip())
    db.add(r); db.commit(); db.refresh(r)
    blk = ledger_bridge.record_event("LAB_RESULT_ADDED", patient_id=r.patient_id, doctor_id=user.id, result_id=r.id, data_hash=integrity.lab_fp(r))
    return {"message": "Lab result saved", "id": r.id, "ledger_block": blk[:12] if blk else None}


@router.get("/lab/results/{patient_id}")
def lab_results_for_staff(patient_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role not in ("lab", "doctor"):
        raise HTTPException(status_code=403, detail="Lab or doctor account required")
    require_consent(db, patient_id, user, "LAB_RESULT_READ", scope="labs")
    rows = db.query(LabResult).filter(LabResult.patient_id == patient_id).order_by(LabResult.id.desc()).all()
    return [_lab_dict(r) for r in rows]


@router.get("/my/lab-results")
def my_lab_results(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    rows = db.query(LabResult).filter(LabResult.patient_id == p.patient_id).order_by(LabResult.id.desc()).all()
    return [_lab_dict(r) for r in rows]


# ---------------- PRESCRIPTIONS / PHARMACY ----------------
class PrescriptionIn(BaseModel):
    patient_id: int = Field(gt=0)
    medication: str = Field(min_length=2, max_length=100)
    dosage: str = Field(min_length=1, max_length=100)


def _rx_dict(r):
    return {"id": r.id, "patient_id": r.patient_id, "doctor_id": r.doctor_id, "medication": r.medication,
            "dosage": r.dosage, "status": r.status, "pharmacy_id": r.pharmacy_id,
            "at": _iso(r.created_at), "dispensed_at": _iso(r.dispensed_at)}


@router.post("/doctor/prescriptions")
def prescribe(body: PrescriptionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "doctor")
    require_consent(db, body.patient_id, user, "PRESCRIBE", scope="prescriptions")
    r = Prescription(patient_id=body.patient_id, doctor_id=user.id, medication=body.medication.strip(), dosage=body.dosage.strip())
    db.add(r); db.commit(); db.refresh(r)
    blk = ledger_bridge.record_event("PRESCRIPTION_CREATED", patient_id=r.patient_id, doctor_id=user.id, prescription_id=r.id, data_hash=integrity.rx_fp(r))
    return {"message": "Prescription created", "id": r.id, "ledger_block": blk[:12] if blk else None}


@router.get("/doctor/prescriptions/{patient_id}")
def prescriptions_for_doctor(patient_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "doctor")
    require_consent(db, patient_id, user, "PRESCRIPTION_READ", scope="prescriptions")
    rows = db.query(Prescription).filter(Prescription.patient_id == patient_id).order_by(Prescription.id.desc()).all()
    return [_rx_dict(r) for r in rows]


@router.get("/pharmacy/prescriptions/{patient_id}")
def prescriptions_for_pharmacy(patient_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "pharmacy")
    require_consent(db, patient_id, user, "PRESCRIPTION_READ", scope="prescriptions")
    rows = db.query(Prescription).filter(Prescription.patient_id == patient_id).order_by(Prescription.id.desc()).all()
    return [_rx_dict(r) for r in rows]


@router.post("/pharmacy/dispense/{prescription_id}")
def dispense(prescription_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "pharmacy")
    r = db.query(Prescription).filter(Prescription.id == prescription_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Prescription not found")
    require_consent(db, r.patient_id, user, "DISPENSE", scope="prescriptions")
    if r.status == "DISPENSED":
        raise HTTPException(status_code=409, detail="Already dispensed")
    r.status, r.pharmacy_id, r.dispensed_at = "DISPENSED", user.id, datetime.utcnow()
    db.commit()
    blk = ledger_bridge.record_event("PRESCRIPTION_DISPENSED", patient_id=r.patient_id, doctor_id=user.id, prescription_id=r.id)
    return {"message": "Marked as dispensed", "id": r.id, "ledger_block": blk[:12] if blk else None}


@router.get("/my/prescriptions")
def my_prescriptions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    rows = db.query(Prescription).filter(Prescription.patient_id == p.patient_id).order_by(Prescription.id.desc()).all()
    return [_rx_dict(r) for r in rows]


# ---------------- INSURANCE ----------------
class ClaimIn(BaseModel):
    amount: float = Field(gt=0, le=10_000_000)
    description: str = Field(min_length=3, max_length=300)


class DecisionIn(BaseModel):
    decision: str   # APPROVED | REJECTED


def _claim_dict(c):
    return {"id": c.id, "patient_id": c.patient_id, "amount": c.amount, "description": c.description,
            "status": c.status, "decided_by": c.decided_by, "at": _iso(c.created_at), "decided_at": _iso(c.decided_at)}


@router.post("/claims")
def submit_claim(body: ClaimIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    c = InsuranceClaim(patient_id=p.patient_id, amount=body.amount, description=body.description.strip())
    db.add(c); db.commit(); db.refresh(c)
    blk = ledger_bridge.record_event("CLAIM_SUBMITTED", patient_id=p.patient_id, claim_id=c.id)
    return {"message": "Claim submitted", "id": c.id, "ledger_block": blk[:12] if blk else None}


@router.get("/my/claims")
def my_claims(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    rows = db.query(InsuranceClaim).filter(InsuranceClaim.patient_id == p.patient_id).order_by(InsuranceClaim.id.desc()).all()
    return [_claim_dict(c) for c in rows]


@router.get("/insurance/claims/{patient_id}")
def claims_for_insurer(patient_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "insurance")
    require_consent(db, patient_id, user, "CLAIMS_READ", scope="claims")
    rows = db.query(InsuranceClaim).filter(InsuranceClaim.patient_id == patient_id).order_by(InsuranceClaim.id.desc()).all()
    return [_claim_dict(c) for c in rows]


@router.post("/insurance/claims/{claim_id}/decision")
def decide_claim(claim_id: int, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "insurance")
    if body.decision not in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=422, detail="decision must be APPROVED or REJECTED")
    c = db.query(InsuranceClaim).filter(InsuranceClaim.id == claim_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Claim not found")
    require_consent(db, c.patient_id, user, "CLAIM_DECISION", scope="claims")
    if c.status != "SUBMITTED":
        raise HTTPException(status_code=409, detail="Claim already decided")
    c.status, c.decided_by, c.decided_at = body.decision, user.id, datetime.utcnow()
    db.commit()
    blk = ledger_bridge.record_event("CLAIM_" + body.decision, patient_id=c.patient_id, doctor_id=user.id, claim_id=c.id)
    return {"message": f"Claim {body.decision.lower()}", "id": c.id, "ledger_block": blk[:12] if blk else None}


# ---------------- PATIENT TRANSPARENCY ----------------
def _access_history(db, patient_id):
    """Ledger events for this patient. Emergency entries also show the doctor's written reason: that text lives in the
    database (the ledger holds ids only) and the patient has the right to see why their record was opened."""
    ev = ledger_bridge.events_for_patient(patient_id)
    ids = {e["user_id"] for e in ev if e["user_id"]}
    names = {u.id: u for u in db.query(User).filter(User.id.in_(ids or {0})).all()}
    req_ids = {e["request_id"] for e in ev if e.get("request_id")}
    emerg = {r.id: r for r in db.query(EmergencyAccessLog).filter(
        EmergencyAccessLog.id.in_(req_ids or {0}), EmergencyAccessLog.patient_id == patient_id).all()}
    out = []
    for e in ev:
         # Internal integrity anchors are not patient access-history events.
        if e.get("event") == "PATIENT_RECORD_FINGERPRINT":
            continue

        u = names.get(e["user_id"])
        em = emerg.get(e.get("request_id"))
        out.append({"block": e["block"], "at": datetime.utcfromtimestamp(e["timestamp"]).isoformat() + "Z" if e["timestamp"] else None,
                    "event": e["event"], "user_id": e["user_id"], "username": u.username if u else None,
                    "role": (u.role if u else e["role"]), "action": e["action"],
                    "reason": em.reason if em else e["reason"],
                    "hospital": e.get("hospital"),
                    "cross_hospital": e.get("cross_hospital", False),
                    "emergency_expires_at": em.expires_at.isoformat() + "Z" if em and em.expires_at else None})
    return out


@router.get("/my/access-history")
def my_access_history(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Who looked at (or was refused) my data, read back from the ledger. Newest first."""
    p = my_patient(db, user)
    return _access_history(db, p.patient_id)


@router.get("/my/export")
def my_export(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Everything the system holds about me, as one JSON document (data portability).
    Includes insurance claims (with who decided them), prescriptions (doctor and pharmacy), lab results (which lab),
    every consent change (with the staff member's name), emergency accesses with the written reason, and the access history."""
    p = my_patient(db, user)
    pid = p.patient_id
    consents = db.query(Consent).filter(Consent.patient_id == pid).order_by(Consent.id).all()
    labs = db.query(LabResult).filter(LabResult.patient_id == pid).order_by(LabResult.id).all()
    rxs = db.query(Prescription).filter(Prescription.patient_id == pid).order_by(Prescription.id).all()
    claims = db.query(InsuranceClaim).filter(InsuranceClaim.patient_id == pid).order_by(InsuranceClaim.id).all()
    emerg = db.query(EmergencyAccessLog).filter(EmergencyAccessLog.patient_id == pid).order_by(EmergencyAccessLog.id).all()
    appts = db.query(Appointment).filter(Appointment.patient_id == pid).order_by(Appointment.id).all()
    ids = ({c.doctor_id for c in consents} | {r.lab_user_id for r in labs} | {r.doctor_id for r in rxs}
           | {r.pharmacy_id for r in rxs if r.pharmacy_id} | {c.decided_by for c in claims if c.decided_by}
           | {r.doctor_id for r in emerg} | {a.doctor_id for a in appts})
    who = {u.id: {"username": u.username, "role": u.role} for u in db.query(User).filter(User.id.in_(ids or {0})).all()}
    nm = lambda i: who.get(i, {}).get("username") if i else None
    iso = lambda d: d.isoformat() + "Z" if d else None
    return {
        "exported_at": datetime.utcnow().isoformat() + "Z",
        "patient": {"patient_id": pid, "name": p.name, "age": p.age, "gender": p.gender, "phone": p.phone},
        "summary": {"consent_changes": len(consents), "lab_results": len(labs), "prescriptions": len(rxs),
                    "insurance_claims": len(claims), "emergency_accesses": len(emerg), "appointments": len(appts)},
        "consent_history": [{"id": c.id, "staff_user_id": c.doctor_id, "staff_username": nm(c.doctor_id),
                             "staff_role": who.get(c.doctor_id, {}).get("role"), "status": c.status, "at": iso(c.created_at)} for c in consents],
        "lab_results": [dict(_lab_dict(r), lab_username=nm(r.lab_user_id)) for r in labs],
        "prescriptions": [dict(_rx_dict(r), doctor_username=nm(r.doctor_id), pharmacy_username=nm(r.pharmacy_id)) for r in rxs],
        "insurance_claims": [dict(_claim_dict(c), decided_by_username=nm(c.decided_by)) for c in claims],
        "emergency_accesses": [{"id": r.id, "doctor_user_id": r.doctor_id, "doctor_username": nm(r.doctor_id), "reason": r.reason,
                                "status": r.status, "at": iso(r.created_at), "expires_at": iso(r.expires_at), "reviewed_at": iso(r.reviewed_at)} for r in emerg],
        "appointments": [{"id": a.id, "doctor_user_id": a.doctor_id, "doctor_username": nm(a.doctor_id), "slot": a.slot.isoformat(timespec="minutes"), "reason": a.reason, "status": a.status} for a in appts],
        "access_history": _access_history(db, pid),
    }


@router.get("/integrity/{kind}/{row_id}")
def integrity_check(kind: str, row_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Re-hash the stored row and compare with the fingerprint written on the ledger when it was created."""
    if kind == "lab":
        r = db.query(LabResult).filter(LabResult.id == row_id).first()
        ev, key, fp = "LAB_RESULT_ADDED", "result_id", (integrity.lab_fp(r) if r else None)
    elif kind == "prescription":
        r = db.query(Prescription).filter(Prescription.id == row_id).first()
        ev, key, fp = "PRESCRIPTION_CREATED", "prescription_id", (integrity.rx_fp(r) if r else None)
    else:
        raise HTTPException(status_code=404, detail="Unknown record kind")
    if not r:
        raise HTTPException(status_code=404, detail="Record not found")
    if user.role == "patient":
        if my_patient(db, user).patient_id != r.patient_id:
            raise HTTPException(status_code=403, detail="Not your record")
    elif user.role == "admin":
        pass
    else:
        require_consent(db, r.patient_id, user, "LAB_RESULT_READ")
    return {"kind": kind, "id": row_id, **integrity.verify(ev, key, row_id, fp)}
