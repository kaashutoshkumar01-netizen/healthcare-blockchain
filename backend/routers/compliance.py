"""Contact form, and data-deletion requests (right to erasure, as far as a hash-chained ledger allows).

Erasure here means: the patient's name, age, gender and phone are wiped from the database, the e-mail is removed,
lab results, prescriptions and claims text stay only if they hold no direct identifier (they hold ids). The ledger
keeps event types and numeric ids only, so nothing identifying has to be rewritten in it."""
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import ledger_bridge
import ratelimit
from database import get_db
from models import Appointment, ContactMessage, DeletionRequest, DisabledUser, Patient, User, UserEmail
from routers.admin import admin_only
from routers.authentication import get_current_user

router = APIRouter(tags=["Compliance"])


class Contact(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=120)
    message: str = Field(min_length=10, max_length=2000)
    website: str | None = Field(default=None, max_length=200)   # honeypot


@router.post("/contact")
def contact(body: Contact, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    wait = ratelimit.check("contact", ip)
    if wait:
        raise HTTPException(status_code=429, detail=f"Too many requests. Try again in {wait} seconds.")
    ratelimit.fail("contact", ip)               # 5 messages per 5 minutes per address
    if body.website:                            # honeypot filled in: a bot. Pretend it worked, store nothing.
        return {"message": "Message received"}
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", body.email):
        raise HTTPException(status_code=422, detail="That does not look like an email address")
    db.add(ContactMessage(name=body.name.strip(), email=body.email.strip(), message=body.message.strip()))
    db.commit()
    return {"message": "Message received"}


@router.get("/admin/contact-messages")
def contact_messages(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    rows = db.query(ContactMessage).order_by(ContactMessage.id.desc()).limit(100).all()
    return [{"id": r.id, "name": r.name, "email": r.email, "message": r.message, "created_at": str(r.created_at)} for r in rows]


@router.post("/my/deletion-request")
def request_deletion(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role != "patient":
        raise HTTPException(status_code=403, detail="Only patient accounts can access this endpoint")
    existing = db.query(DeletionRequest).filter(DeletionRequest.user_id == user.id, DeletionRequest.status == "PENDING").first()
    if existing:
        return {"id": existing.id, "status": existing.status, "message": "Deletion request received"}
    p = db.query(Patient).filter(Patient.user_id == user.id).first()
    r = DeletionRequest(user_id=user.id, patient_id=p.patient_id if p else None)
    db.add(r); db.commit(); db.refresh(r)
    ledger_bridge.record_event("DELETION_REQUESTED", patient_id=r.patient_id, user_id=user.id)
    return {"id": r.id, "status": r.status, "message": "Deletion request received"}


@router.get("/my/deletion-request")
def my_deletion(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = db.query(DeletionRequest).filter(DeletionRequest.user_id == user.id).order_by(DeletionRequest.id.desc()).first()
    return {"status": r.status if r else None, "created_at": str(r.created_at) if r else None}


@router.get("/admin/deletion-requests")
def deletion_requests(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    rows = db.query(DeletionRequest).order_by(DeletionRequest.id.desc()).limit(100).all()
    return [{"id": r.id, "user_id": r.user_id, "patient_id": r.patient_id, "status": r.status, "created_at": str(r.created_at)} for r in rows]


@router.post("/admin/deletion-requests/{req_id}/complete")
def complete_deletion(req_id: int, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    r = db.query(DeletionRequest).filter(DeletionRequest.id == req_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    if r.status == "COMPLETED":
        return {"id": r.id, "status": r.status, "message": "Deletion completed"}
    p = db.query(Patient).filter(Patient.user_id == r.user_id).first()
    if p:
        p.name = "(deleted)"; p.age = None; p.gender = None; p.phone = None
        for ap in db.query(Appointment).filter(Appointment.patient_id == p.patient_id, Appointment.status.in_(('REQUESTED', 'CONFIRMED'))).all():
            ap.status = 'CANCELLED'
        for ap in db.query(Appointment).filter(Appointment.patient_id == p.patient_id).all():
            ap.reason = '(deleted)'
    db.query(UserEmail).filter(UserEmail.user_id == r.user_id).delete()
    r.status = "COMPLETED"; r.completed_at = datetime.utcnow()
    db.commit()
    if not db.query(DisabledUser).filter(DisabledUser.user_id == r.user_id).first():
        db.add(DisabledUser(user_id=r.user_id)); db.commit()
    from routers.authentication import invalidate_sessions
    invalidate_sessions(db, r.user_id)
    ledger_bridge.record_event("DELETION_COMPLETED", patient_id=r.patient_id, user_id=r.user_id, by_admin=admin.id)
    return {"id": r.id, "status": r.status, "message": "Deletion completed"}
