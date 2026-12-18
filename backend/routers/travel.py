"""Travel care: a patient who falls ill away from home (another city, state or country) gives a doctor there a time-limited code.

- The patient fills a small health profile (blood group, allergies, conditions, medicines, emergency contact) and makes a code
  that covers that profile plus, if chosen, labs, prescriptions and documents. It expires, has a use limit, and can be cancelled.
- The visiting clinician needs NO account here. They enter the code and say who and where they are. This is self-declared:
  nobody checks the licence number. The code is the key, so the patient should give it only to the person treating them.
- The clinician can write a visit note back; the patient sees it in their own record. It is a note, not an official prescription.
- The ledger gets ids, the event name, categories and the COUNTRY only. City, hospital and names stay in the database.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Literal
from sqlalchemy import update

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import documents
import ledger_bridge
import ratelimit
from access import my_patient
from database import get_db
from models import HealthProfile, LabResult, Patient, PatientDocument, Prescription, TravelShare, TravelVisit, User
from routers.authentication import get_current_user

router = APIRouter(tags=["Travel care"])

EXTRA_SCOPES = ("labs", "prescriptions", "documents")
BLOOD = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"       # no 0/O/1/I, so a code read out loud or by hand is not confused
MAX_HOURS = 24 * 7


def _hash(code: str) -> str:
    return hashlib.sha256(code.strip().upper().replace("-", "").replace(" ", "").encode()).hexdigest()


def _new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(12))     # 60 bits
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def _txt(v, n):
    v = (v or "").strip()
    return v[:n] or None


class ProfileIn(BaseModel):
    blood_group: str | None = Field(default=None, max_length=5)
    allergies: str | None = Field(default=None, max_length=300)
    conditions: str | None = Field(default=None, max_length=300)
    medications: str | None = Field(default=None, max_length=300)
    emergency_name: str | None = Field(default=None, max_length=80)
    emergency_phone: str | None = Field(default=None, max_length=30)


class ShareIn(BaseModel):
    hours: int = Field(default=24, ge=6, le=MAX_HOURS)
    scopes: list[str] = Field(default_factory=list)
    max_uses: Literal[1, 3, 10] = 3
    label: str | None = Field(default=None, max_length=60)


class OpenIn(BaseModel):
    code: str = Field(min_length=8, max_length=24)
    clinician_name: str = Field(min_length=2, max_length=80)
    licence_no: str = Field(min_length=2, max_length=40)
    hospital: str = Field(min_length=2, max_length=80)
    city: str = Field(min_length=2, max_length=60)
    state: str | None = Field(default=None, max_length=60)
    country: str = Field(min_length=2, max_length=60)
    reason: str = Field(min_length=3, max_length=200)


class NoteIn(BaseModel):
    note: str = Field(min_length=3, max_length=1500)
    medicines: str | None = Field(default=None, max_length=500)


def _profile_dict(p: HealthProfile | None):
    if not p:
        return {"blood_group": None, "allergies": None, "conditions": None, "medications": None, "emergency_name": None, "emergency_phone": None, "updated_at": None}
    return {"blood_group": p.blood_group, "allergies": p.allergies, "conditions": p.conditions, "medications": p.medications,
            "emergency_name": p.emergency_name, "emergency_phone": p.emergency_phone, "updated_at": p.updated_at.isoformat() + "Z"}


def _state(s: TravelShare) -> str:
    if s.revoked_at:
        return "REVOKED"
    if s.expires_at <= datetime.utcnow():
        return "EXPIRED"
    if s.uses >= s.max_uses:
        return "USED_UP"
    return "ACTIVE"


# ---------- patient side ----------
@router.get("/my/health-profile")
def get_profile(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    return _profile_dict(db.query(HealthProfile).filter(HealthProfile.patient_id == p.patient_id).first())


@router.put("/my/health-profile")
def put_profile(body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    bg = (body.blood_group or "").strip().upper()
    if bg and bg not in BLOOD:
        raise HTTPException(status_code=422, detail="Blood group must be one of A+, A-, B+, B-, AB+, AB-, O+, O-")
    row = db.query(HealthProfile).filter(HealthProfile.patient_id == p.patient_id).first() or HealthProfile(patient_id=p.patient_id)
    row.blood_group = bg or None
    for f, n in (("allergies", 300), ("conditions", 300), ("medications", 300), ("emergency_name", 80), ("emergency_phone", 30)):
        setattr(row, f, _txt(getattr(body, f), n))
    row.updated_at = datetime.utcnow()
    db.add(row); db.commit(); db.refresh(row)
    ledger_bridge.record_event("HEALTH_PROFILE_UPDATED", patient_id=p.patient_id, role="patient")
    return {"message": "Health profile saved", **_profile_dict(row)}


@router.post("/my/travel-shares")
def create_share(body: ShareIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    bad = [s for s in body.scopes if s not in EXTRA_SCOPES]
    if bad:
        raise HTTPException(status_code=422, detail="Unknown data category")
    scopes = ",".join(s for s in EXTRA_SCOPES if s in body.scopes)
    code = _new_code()
    s = TravelShare(patient_id=p.patient_id, code_hash=_hash(code), label=_txt(body.label, 60), scopes=scopes,
                    expires_at=datetime.utcnow() + timedelta(hours=body.hours), max_uses=body.max_uses)
    db.add(s); db.commit(); db.refresh(s)
    blk = ledger_bridge.record_event("TRAVEL_SHARE_CREATED", patient_id=p.patient_id, role="patient", share_id=s.id,
                                     scopes=scopes or "summary", expires_at=s.expires_at.isoformat() + "Z", max_uses=s.max_uses)
    # The code is shown ONCE. Only its hash is stored, so it cannot be shown again.
    return {"message": "Travel code created. Copy it now; it cannot be shown again", "id": s.id, "code": code,
            "expires_at": s.expires_at.isoformat() + "Z", "max_uses": s.max_uses, "scopes": ["summary"] + scopes.split(",") if scopes else ["summary"],
            "ledger_block": blk[:12] if blk else None}


@router.get("/my/travel-shares")
def list_shares(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    return [{"id": s.id, "label": s.label, "state": _state(s), "scopes": ["summary"] + [x for x in s.scopes.split(",") if x],
             "uses": s.uses, "max_uses": s.max_uses, "created_at": s.created_at.isoformat() + "Z", "expires_at": s.expires_at.isoformat() + "Z"}
            for s in db.query(TravelShare).filter(TravelShare.patient_id == p.patient_id).order_by(TravelShare.id.desc())]


@router.delete("/my/travel-shares/{share_id}")
def revoke_share(share_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    s = db.query(TravelShare).filter(TravelShare.id == share_id, TravelShare.patient_id == p.patient_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Travel code not found")
    if not s.revoked_at:
        s.revoked_at = datetime.utcnow(); db.commit()
        ledger_bridge.record_event("TRAVEL_SHARE_REVOKED", patient_id=p.patient_id, role="patient", share_id=s.id)
    return {"message": "Travel code cancelled. It stops working now"}


@router.get("/my/travel-visits")
def my_visits(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    return [{"id": v.id, "share_id": v.share_id, "clinician_name": v.clinician_name, "licence_no": v.licence_no, "hospital": v.hospital,
             "city": v.city, "state": v.state, "country": v.country, "reason": v.reason, "note": v.note, "medicines": v.medicines,
             "opened_at": v.opened_at.isoformat() + "Z", "note_at": v.note_at.isoformat() + "Z" if v.note_at else None}
            for v in db.query(TravelVisit).filter(TravelVisit.patient_id == p.patient_id).order_by(TravelVisit.id.desc())]


# ---------- visiting clinician (no account; the code is the key) ----------
def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _share_by_code(db, request, code):
    ip = _ip(request)
    wait = ratelimit.check("travel-code", ip)
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many wrong codes. Try again in {wait} seconds")
    s = db.query(TravelShare).filter(TravelShare.code_hash == _hash(code)).first()
    if not s or not hmac.compare_digest(s.code_hash, _hash(code)):
        ratelimit.fail("travel-code", ip, max_fails=8)
        raise HTTPException(status_code=403, detail="This travel code is not valid")
    return s


def _live(s: TravelShare):
    if _state(s) in ("REVOKED", "EXPIRED"):
        raise HTTPException(status_code=403, detail="This travel code is not valid")


def _bundle(db, s: TravelShare, v: TravelVisit):
    pat = db.query(Patient).filter(Patient.patient_id == s.patient_id).first()
    scopes = [x for x in s.scopes.split(",") if x]
    out = {"visit_id": v.id, "patient": {"name": pat.name, "age": pat.age, "gender": pat.gender},
           "profile": _profile_dict(db.query(HealthProfile).filter(HealthProfile.patient_id == s.patient_id).first()),
           "shares": ["summary"] + scopes, "expires_at": s.expires_at.isoformat() + "Z",
           "note": v.note, "medicines": v.medicines,
           "notice": "Self-reported health profile. Check anything important. The patient chose what to share; labs, prescriptions and documents appear only if they allowed them."}
    if "labs" in scopes:
        out["labs"] = [{"test_name": r.test_name, "result": r.result, "at": r.created_at.isoformat() + "Z"}
                       for r in db.query(LabResult).filter(LabResult.patient_id == s.patient_id).order_by(LabResult.id.desc()).limit(50)]
    if "prescriptions" in scopes:
        out["prescriptions"] = [{"medication": r.medication, "dosage": r.dosage, "status": r.status, "at": r.created_at.isoformat() + "Z"}
                                for r in db.query(Prescription).filter(Prescription.patient_id == s.patient_id).order_by(Prescription.id.desc()).limit(50)]
    if "documents" in scopes:
        out["documents"] = [{"id": d.id, "filename": d.filename, "content_type": d.content_type, "size": d.size, "sha256": d.sha256}
                            for d in db.query(PatientDocument).filter(PatientDocument.patient_id == s.patient_id).order_by(PatientDocument.id.desc())]
    return out


@router.post("/travel/open")
def open_share(body: OpenIn, request: Request, db: Session = Depends(get_db)):
    s = _share_by_code(db, request, body.code)
    st = _state(s)
    if st in ("REVOKED", "EXPIRED", "USED_UP"):
        raise HTTPException(status_code=403, detail="This travel code is not valid")
    # Atomically consume one use. Concurrent requests cannot exceed max_uses.
    now = datetime.utcnow()
    result = db.execute(
        update(TravelShare)
        .where(
            TravelShare.id == s.id,
            TravelShare.revoked_at.is_(None),
            TravelShare.expires_at > now,
            TravelShare.uses < TravelShare.max_uses,
        )
        .values(uses=TravelShare.uses + 1)
    )

    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=403, detail="This travel code is not valid")

    db.refresh(s)

    v = TravelVisit(share_id=s.id, patient_id=s.patient_id, clinician_name=body.clinician_name.strip(), licence_no=body.licence_no.strip(),
                    hospital=body.hospital.strip(), city=body.city.strip(), state=_txt(body.state, 60), country=body.country.strip(), reason=body.reason.strip())
    db.add(v)
    try:
        db.commit()
        db.refresh(v)
    except Exception:
        db.rollback()
        raise
    ledger_bridge.record_event("TRAVEL_SHARE_OPENED", patient_id=s.patient_id, role="visiting_clinician", share_id=s.id, visit_id=v.id,
                               country=v.country, scopes=s.scopes or "summary")
    return {"message": "Opened", **_bundle(db, s, v)}


def _visit(db, request, visit_id, code):
    if not code:
        raise HTTPException(status_code=403, detail="This travel code is not valid")
    s = _share_by_code(db, request, code)
    v = db.query(TravelVisit).filter(TravelVisit.id == visit_id, TravelVisit.share_id == s.id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Visit not found")
    _live(s)
    return s, v


@router.get("/travel/visits/{visit_id}")
def read_visit(visit_id: int, request: Request, x_travel_code: str | None = Header(default=None), db: Session = Depends(get_db)):
    s, v = _visit(db, request, visit_id, x_travel_code)
    return _bundle(db, s, v)


@router.post("/travel/visits/{visit_id}/note")
def write_note(visit_id: int, body: NoteIn, request: Request, x_travel_code: str | None = Header(default=None), db: Session = Depends(get_db)):
    s, v = _visit(db, request, visit_id, x_travel_code)
    v.note, v.medicines, v.note_at = body.note.strip(), _txt(body.medicines, 500), datetime.utcnow()
    db.commit()
    blk = ledger_bridge.record_event("TRAVEL_VISIT_NOTE", patient_id=s.patient_id, role="visiting_clinician", share_id=s.id, visit_id=v.id, country=v.country)
    return {"message": "Note saved to the patient's record", "ledger_block": blk[:12] if blk else None}


@router.get("/travel/visits/{visit_id}/documents/{doc_id}")
def read_document(visit_id: int, doc_id: int, request: Request, x_travel_code: str | None = Header(default=None), db: Session = Depends(get_db)):
    s, v = _visit(db, request, visit_id, x_travel_code)
    if "documents" not in s.scopes.split(","):
        raise HTTPException(status_code=403, detail="The patient has not shared this")
    d = db.query(PatientDocument).filter(PatientDocument.id == doc_id, PatientDocument.patient_id == s.patient_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Document not found")
    try:
        data = documents.load(d.stored_name, d.sha256)
    except documents.DocumentError as e:
        ledger_bridge.record_event("DOCUMENT_INTEGRITY_FAILED", patient_id=d.patient_id, document_id=d.id)
        raise HTTPException(status_code=500, detail=str(e))
    ledger_bridge.record_event("TRAVEL_DOCUMENT_READ", patient_id=s.patient_id, role="visiting_clinician", share_id=s.id, visit_id=v.id, document_id=d.id, country=v.country)
    ext = documents.TYPES[d.content_type][0]
    name = d.filename if d.filename.lower().endswith(ext) else d.filename + ext
    return Response(content=data, media_type=d.content_type,
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
