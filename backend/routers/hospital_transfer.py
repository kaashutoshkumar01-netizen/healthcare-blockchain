"""Hospital-to-hospital transfer of a patient document inside the main app (own database, own ledger; no Fabric).

Rules (all enforced here, on the server):
- The sending doctor needs the patient's current consent for the `documents` scope, and the document must belong to that patient.
- The receiving hospital gets the document only if at least one doctor there also holds the patient's current consent. Otherwise
  the transfer is recorded as DENIED (and written to the ledger); nothing is delivered.
- On receipt the stored file is read back (its SHA-256 is checked by documents.load), compared with the hash recorded at transfer
  time, and the receipt is written to the ledger. Only ids, hospital names and hashes go on the ledger, never patient data.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import documents
import ledger_bridge
from access import ROLE_PURPOSES, has_consent
from database import get_db
from models import HospitalTransfer, PatientDocument, User, UserHospital
from routers.authentication import get_current_user

router = APIRouter(prefix="/transfers", tags=["Hospital transfers"])
P = ROLE_PURPOSES["doctor"]


def _hospital_of(db, user_id):
    row = db.query(UserHospital).filter_by(user_id=user_id).first()
    return row.hospital if row else None


def _doctors_at(db, hospital):
    ids = [r.user_id for r in db.query(UserHospital).filter_by(hospital=hospital).all()]
    return db.query(User).filter(User.id.in_(ids), User.role == "doctor").all() if ids else []


def _row(t):
    return {"id": t.id, "patient_id": t.patient_id, "document_id": t.document_id, "from_hospital": t.from_hospital,
            "to_hospital": t.to_hospital, "status": t.status, "reason": t.reason, "sha256": t.sha256,
            "created_at": t.created_at.isoformat() + "Z", "received": t.received_at is not None,
            "received_at": t.received_at.isoformat() + "Z" if t.received_at else None,
            "received_verified": None if t.received_verified is None else bool(t.received_verified)}


def _doctor(user):
    if user.role != "doctor":
        raise HTTPException(403, "Doctors only")


class StaffHospitalIn(BaseModel):
    user_id: int
    hospital: str = Field(min_length=2, max_length=80)


@router.put("/staff-hospital")
def set_staff_hospital(body: StaffHospitalIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Admin: put a doctor in a hospital (a name only). Changing it is recorded on the ledger."""
    if user.role != "admin":
        raise HTTPException(403, "Administrators only")
    target = db.query(User).filter_by(id=body.user_id, role="doctor").first()
    if not target:
        raise HTTPException(404, "Doctor not found")
    row = db.query(UserHospital).filter_by(user_id=target.id).first()
    if row:
        row.hospital = body.hospital.strip()
    else:
        db.add(UserHospital(user_id=target.id, hospital=body.hospital.strip()))
    db.commit()
    ledger_bridge.record_event("STAFF_HOSPITAL_SET", user_id=target.id, hospital=body.hospital.strip(), by=user.id)
    return {"success": True, "user_id": target.id, "hospital": body.hospital.strip()}


@router.get("/hospitals")
def hospitals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role not in ("doctor", "admin"):
        raise HTTPException(403, "Doctors and administrators only")
    names = sorted({r.hospital for r in db.query(UserHospital).all() if _doctors_at(db, r.hospital)})
    return {"hospitals": names, "mine": _hospital_of(db, user.id) if user.role == "doctor" else None}


class TransferIn(BaseModel):
    patient_id: int
    document_id: int
    to_hospital: str = Field(min_length=2, max_length=80)


@router.post("")
def send(body: TransferIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _doctor(user)
    mine = _hospital_of(db, user.id)
    if not mine:
        raise HTTPException(400, "Your account has no hospital yet. Ask an administrator to assign one.")
    to = body.to_hospital.strip()
    if to == mine:
        raise HTTPException(400, "Choose a different hospital")
    if not _doctors_at(db, to):
        raise HTTPException(404, "Unknown hospital")
    if not has_consent(db, body.patient_id, user.id, scope="documents", purposes=P):
        raise HTTPException(403, "You need the patient's consent to send their documents")
    doc = db.query(PatientDocument).filter_by(id=body.document_id, patient_id=body.patient_id).first()
    if not doc:
        raise HTTPException(404, "Document not found for this patient")
    ok = any(has_consent(db, body.patient_id, d.id, scope="documents", purposes=P) for d in _doctors_at(db, to))
    t = HospitalTransfer(patient_id=body.patient_id, document_id=doc.id, sender_id=user.id, from_hospital=mine, to_hospital=to,
                         status="DELIVERED" if ok else "DENIED", sha256=doc.sha256,
                         reason=None if ok else "The patient has not given consent to any doctor at the receiving hospital")
    db.add(t)
    db.commit()
    db.refresh(t)
    ledger_bridge.record_event("HOSPITAL_TRANSFER_" + t.status, transfer_id=t.id, patient_id=t.patient_id, document_id=doc.id,
                               from_hospital=mine, to_hospital=to, sha256=doc.sha256)
    return _row(t)


@router.get("/outbox")
def outbox(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _doctor(user)
    mine = _hospital_of(db, user.id)
    q = db.query(HospitalTransfer).filter(HospitalTransfer.from_hospital == mine).order_by(HospitalTransfer.id.desc()).limit(100)
    return [_row(t) for t in q.all()] if mine else []


@router.get("/inbox")
def inbox(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delivered transfers for my hospital, only those whose patient consent I hold myself."""
    _doctor(user)
    mine = _hospital_of(db, user.id)
    if not mine:
        return []
    q = db.query(HospitalTransfer).filter_by(to_hospital=mine, status="DELIVERED").order_by(HospitalTransfer.id.desc()).limit(100)
    return [_row(t) for t in q.all() if has_consent(db, t.patient_id, user.id, scope="documents", purposes=P)]


@router.get("/all")
def all_transfers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != "admin":
        raise HTTPException(403, "Administrators only")
    return [_row(t) for t in db.query(HospitalTransfer).order_by(HospitalTransfer.id.desc()).limit(200).all()]


@router.get("/{transfer_id}/receive")
def receive(transfer_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _doctor(user)
    t = db.query(HospitalTransfer).filter_by(id=transfer_id).first()
    if not t or t.status != "DELIVERED" or t.to_hospital != _hospital_of(db, user.id):
        raise HTTPException(404, "Transfer not found")
    if not has_consent(db, t.patient_id, user.id, scope="documents", purposes=P):
        raise HTTPException(403, "Valid patient consent required")
    doc = db.query(PatientDocument).filter_by(id=t.document_id).first()
    try:
        data = documents.load(doc.stored_name, doc.sha256)
    except Exception:
        raise HTTPException(500, "Document integrity/storage error")
    import hashlib
    ok = hashlib.sha256(data).hexdigest() == t.sha256
    t.received_by, t.received_at, t.received_verified = user.id, datetime.utcnow(), 1 if ok else 0
    db.commit()
    ledger_bridge.record_event("HOSPITAL_TRANSFER_RECEIVED", transfer_id=t.id, patient_id=t.patient_id, document_id=t.document_id,
                               to_hospital=t.to_hospital, by=user.id, sha256_verified=ok)
    if not ok:
        raise HTTPException(409, "Do NOT use this file: its hash differs from the one recorded at transfer time")
    return Response(data, media_type=doc.content_type, headers={
        "Content-Disposition": 'attachment; filename="%s"' % doc.filename.replace('"', ""),
        "X-SHA256-Verified": "true", "X-SHA256": t.sha256, "X-Transfer-From": t.from_hospital})
