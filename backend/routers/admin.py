"""Admin: create staff accounts, switch accounts off, enable break-glass doctors, review emergencies, import datasets.
An admin can NOT read patient records."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from auth import hash_password
from database import get_db
from models import (Appointment, DisabledUser, EmergencyAccessLog, EmergencyClinician, InsuranceClaim, LabResult, Patient,
                    Prescription, ResearchAdmission, ResearchClaim, User)
from routers.authentication import get_current_user, invalidate_sessions
import ledger_bridge

router = APIRouter(prefix="/admin", tags=["Admin"])
CREATABLE = ("doctor", "lab", "pharmacy", "insurance", "admin")


def admin_only(user: User = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin account required")
    return user


class NewUser(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=12, max_length=128)
    role: str


class Flag(BaseModel):
    value: bool


@router.get("/users")
def users(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    disabled = {d.user_id for d in db.query(DisabledUser).all()}
    emerg = {e.user_id for e in db.query(EmergencyClinician).filter(EmergencyClinician.enabled == 1).all()}
    return [{"id": u.id, "username": u.username, "role": u.role, "disabled": u.id in disabled,
             "emergency_enabled": u.id in emerg} for u in db.query(User).order_by(User.id).all()]


@router.post("/users")
def create_user(body: NewUser, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    if body.role not in CREATABLE:
        raise HTTPException(status_code=422, detail="role must be one of: " + ", ".join(CREATABLE))
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")
    u = User(username=body.username, password=hash_password(body.password), role=body.role)
    db.add(u); db.commit(); db.refresh(u)
    ledger_bridge.record_event("USER_CREATED", user_id=u.id, role=u.role, by_admin=admin.id)
    return {"id": u.id, "username": u.username, "role": u.role}


@router.post("/users/{user_id}/disabled")
def set_disabled(user_id: int, body: Flag, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if u.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot disable your own account")
    row = db.query(DisabledUser).filter(DisabledUser.user_id == user_id).first()
    if body.value and not row:
        db.add(DisabledUser(user_id=user_id))
    if not body.value and row:
        db.delete(row)
    db.commit()
    if body.value:
        invalidate_sessions(db, user_id)
    ledger_bridge.record_event("USER_DISABLED" if body.value else "USER_ENABLED", user_id=user_id, by_admin=admin.id)
    return {"id": user_id, "disabled": body.value}


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=12, max_length=128)


@router.post("/users/{user_id}/password")
def reset_password(user_id: int, body: PasswordReset, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    """Admin sets a new password for a forgotten-password user (tell them to change it after login)."""
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    u.password = hash_password(body.new_password)
    db.commit()
    invalidate_sessions(db, user_id)
    ledger_bridge.record_event("PASSWORD_RESET_BY_ADMIN", user_id=user_id, by_admin=admin.id)
    return {"id": user_id, "message": "Password reset"}


@router.post("/users/{user_id}/emergency")
def set_emergency(user_id: int, body: Flag, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    u = db.query(User).filter(User.id == user_id, User.role == "doctor").first()
    if not u:
        raise HTTPException(status_code=404, detail="Doctor not found")
    row = db.query(EmergencyClinician).filter(EmergencyClinician.user_id == user_id).first()
    if row:
        row.enabled = 1 if body.value else 0
    else:
        db.add(EmergencyClinician(user_id=user_id, enabled=1 if body.value else 0))
    db.commit()
    ledger_bridge.record_event("EMERGENCY_PERMISSION_" + ("ENABLED" if body.value else "DISABLED"), user_id=user_id, by_admin=admin.id)
    return {"id": user_id, "emergency_enabled": body.value}


@router.get("/emergency-log")
def emergency_log(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    rows = db.query(EmergencyAccessLog).order_by(EmergencyAccessLog.id.desc()).limit(50).all()
    return [{"id": r.id, "patient_id": r.patient_id, "doctor_id": r.doctor_id, "reason": r.reason, "status": r.status,
             "at": r.created_at.isoformat() + "Z", "expires_at": r.expires_at.isoformat() + "Z" if r.expires_at else None}
            for r in rows]


@router.get("/stats")
def stats(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    return {"users": db.query(User).count(), "patients": db.query(Patient).count(),
            "lab_results": db.query(LabResult).count(), "prescriptions": db.query(Prescription).count(),
            "claims": db.query(InsuranceClaim).count(), "appointments": db.query(Appointment).count(),
            "research_admissions": db.query(ResearchAdmission).count(),
            "research_claims": db.query(ResearchClaim).count()}


@router.post("/import-research")
def import_research(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    """Load the real datasets (55,500 admissions + 1,000 claims) from backend/datasets/real_data/. Safe to repeat."""
    import import_research_data as imp
    if not imp.PATIENTS_CSV.exists() or not imp.CLAIMS_XLSX.exists():
        raise HTTPException(status_code=404, detail="Dataset files not found in backend/datasets/real_data/")
    imp.import_admissions(db)
    imp.import_claims(db)
    ledger_bridge.record_event("RESEARCH_DATA_IMPORTED", by_admin=admin.id)
    return {"research_admissions": db.query(ResearchAdmission).count(), "research_claims": db.query(ResearchClaim).count()}


@router.post("/ledger/anchor")
def save_anchor(admin: User = Depends(admin_only)):
    """Store a signed anchor of the current chain head (and send it to the Fabric mirror if that is on). Copy it somewhere
    the server cannot reach, for example email it to the auditor. If the chain is ever rebuilt, the old anchor will not match."""
    return ledger_bridge.anchor_now(store=True)


@router.get("/ledger/anchors")
def list_anchors(admin: User = Depends(admin_only)):
    return ledger_bridge.anchors()
