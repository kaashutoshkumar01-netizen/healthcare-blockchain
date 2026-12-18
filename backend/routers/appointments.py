"""Appointments: a patient asks a doctor for a 30-minute slot; the doctor confirms, declines or completes it.
Booking needs no consent (it opens no records). Ledger events hold ids only, never the reason text."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from access import my_patient, role_required
from database import get_db
from models import Appointment, Patient, User, UserEmail
from routers.authentication import get_current_user
import ledger_bridge
import mailer

router = APIRouter()
OPEN = ("REQUESTED", "CONFIRMED")
DAY_START, DAY_END = 9, 17          # clinic hours: first slot 09:00, last slot 16:30
MAX_OPEN_PER_PATIENT = 5
MAX_DAYS_AHEAD = 90


class AppointmentIn(BaseModel):
    doctor_id: int = Field(gt=0)
    slot: str = Field(min_length=16, max_length=19)      # 2026-11-02T10:30
    reason: str = Field(min_length=3, max_length=200)


class DecisionIn(BaseModel):
    action: str = Field(pattern="^(confirm|decline|complete)$")


def _iso(d):
    return d.isoformat(timespec="minutes") if d else None


def _slot(text: str) -> datetime:
    try:
        s = datetime.fromisoformat(text)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid appointment time")
    if s.minute not in (0, 30) or s.second or not (DAY_START <= s.hour < DAY_END):
        raise HTTPException(status_code=422, detail="Choose a half-hour slot between 09:00 and 17:00")
    now = datetime.utcnow()
    if s <= now or s > now + timedelta(days=MAX_DAYS_AHEAD):
        raise HTTPException(status_code=422, detail="Choose a time in the next 90 days")
    return s


def _taken(db, doctor_id, day_start, day_end):
    rows = db.query(Appointment.slot).filter(Appointment.doctor_id == doctor_id, Appointment.status.in_(OPEN),
                                             Appointment.slot >= day_start, Appointment.slot < day_end).all()
    return {r[0] for r in rows}


def _notify(db, patient_user_id, appt, text):
    """Email the patient a short notice, if they gave an email address. Date, time and status only."""
    row = db.query(UserEmail).filter(UserEmail.user_id == patient_user_id).first()
    if row and row.email:
        mailer.send_notice(row.email, "Appointment update", f"Your appointment on {_iso(appt.slot).replace('T', ' at ')} is now: {text}.\nOpen the app for details.")


def _dict(a, doctor_name=None):
    return {"id": a.id, "patient_id": a.patient_id, "doctor_id": a.doctor_id, "doctor": doctor_name, "slot": _iso(a.slot),
            "reason": a.reason, "status": a.status, "created_at": _iso(a.created_at)}


@router.get("/appointments/slots")
def free_slots(doctor_id: int, date: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Free half-hour slots for one doctor on one day (date = YYYY-MM-DD)."""
    try:
        day = datetime.fromisoformat(date).replace(hour=0, minute=0)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid appointment time")
    taken = _taken(db, doctor_id, day, day + timedelta(days=1))
    now = datetime.utcnow()
    out = []
    for h in range(DAY_START, DAY_END):
        for m in (0, 30):
            s = day.replace(hour=h, minute=m)
            if s > now and s not in taken and s <= now + timedelta(days=MAX_DAYS_AHEAD):
                out.append(_iso(s))
    return out


@router.post("/appointments")
def book(body: AppointmentIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    doc = db.query(User).filter(User.id == body.doctor_id, User.role == "doctor").first()
    if not doc:
        raise HTTPException(status_code=404, detail="Doctor not found")
    s = _slot(body.slot)
    if db.query(Appointment).filter(Appointment.patient_id == p.patient_id, Appointment.status.in_(OPEN)).count() >= MAX_OPEN_PER_PATIENT:
        raise HTTPException(status_code=409, detail="You already have 5 open appointments")
    if s in _taken(db, doc.id, s, s + timedelta(minutes=1)):
        raise HTTPException(status_code=409, detail="That slot is already taken")
    if db.query(Appointment).filter(Appointment.patient_id == p.patient_id, Appointment.slot == s, Appointment.status.in_(OPEN)).first():
        raise HTTPException(status_code=409, detail="You already have an appointment at that time")
    a = Appointment(patient_id=p.patient_id, doctor_id=doc.id, slot=s, reason=body.reason.strip())
    db.add(a); db.commit(); db.refresh(a)
    ledger_bridge.record_event("APPOINTMENT_REQUESTED", patient_id=a.patient_id, doctor_id=doc.id, appointment_id=a.id)
    return {"message": "Appointment requested", "id": a.id, "status": a.status}


@router.get("/my/appointments")
def my_appointments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    rows = db.query(Appointment).filter(Appointment.patient_id == p.patient_id).order_by(Appointment.slot.desc()).all()
    names = {u.id: u.username for u in db.query(User).filter(User.id.in_({r.doctor_id for r in rows} or {0})).all()}
    return [_dict(r, names.get(r.doctor_id)) for r in rows]


@router.post("/my/appointments/{appt_id}/cancel")
def cancel(appt_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = my_patient(db, user)
    a = db.query(Appointment).filter(Appointment.id == appt_id, Appointment.patient_id == p.patient_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if a.status not in OPEN:
        raise HTTPException(status_code=409, detail="This appointment can no longer be cancelled")
    a.status = "CANCELLED"; a.updated_at = datetime.utcnow(); db.commit()
    ledger_bridge.record_event("APPOINTMENT_CANCELLED", patient_id=a.patient_id, doctor_id=a.doctor_id, appointment_id=a.id)
    return {"message": "Appointment cancelled", "id": a.id, "status": a.status}


class RescheduleIn(BaseModel):
    slot: str = Field(min_length=16, max_length=19)


@router.post("/my/appointments/{appt_id}/reschedule")
def reschedule(appt_id: int, body: RescheduleIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Move an open appointment to another free slot with the same doctor. It goes back to REQUESTED for the doctor to confirm."""
    p = my_patient(db, user)
    a = db.query(Appointment).filter(Appointment.id == appt_id, Appointment.patient_id == p.patient_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if a.status not in OPEN:
        raise HTTPException(status_code=409, detail="This appointment can no longer be changed")
    s = _slot(body.slot)
    if s in _taken(db, a.doctor_id, s, s + timedelta(minutes=1)):
        raise HTTPException(status_code=409, detail="That slot is already taken")
    if db.query(Appointment).filter(Appointment.patient_id == p.patient_id, Appointment.slot == s, Appointment.status.in_(OPEN), Appointment.id != a.id).first():
        raise HTTPException(status_code=409, detail="You already have an appointment at that time")
    a.slot = s; a.status = "REQUESTED"; a.updated_at = datetime.utcnow(); db.commit()
    ledger_bridge.record_event("APPOINTMENT_RESCHEDULED", patient_id=a.patient_id, doctor_id=a.doctor_id, appointment_id=a.id)
    return {"message": "Appointment moved", "id": a.id, "status": a.status}


@router.get("/doctor/appointments")
def doctor_appointments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The doctor's own appointments: patient id, time, reason, status. No name or record: that still needs consent."""
    role_required(user, "doctor")
    rows = db.query(Appointment).filter(Appointment.doctor_id == user.id).order_by(Appointment.slot).all()
    return [_dict(r) for r in rows]


@router.post("/doctor/appointments/{appt_id}/decision")
def decide(appt_id: int, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "doctor")
    a = db.query(Appointment).filter(Appointment.id == appt_id, Appointment.doctor_id == user.id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Appointment not found")
    allowed = {"confirm": ("REQUESTED", "CONFIRMED"), "decline": ("REQUESTED", "DECLINED"), "complete": ("CONFIRMED", "COMPLETED")}
    need, new = allowed[body.action]
    if a.status != need:
        raise HTTPException(status_code=409, detail="This appointment cannot be changed that way")
    a.status = new; a.updated_at = datetime.utcnow(); db.commit()
    pat = db.query(Patient).filter(Patient.patient_id == a.patient_id).first()
    if pat and pat.user_id:
        _notify(db, pat.user_id, a, new.lower())
    ledger_bridge.record_event("APPOINTMENT_" + new, patient_id=a.patient_id, doctor_id=user.id, appointment_id=a.id)
    msg = {"CONFIRMED": "Appointment confirmed", "DECLINED": "Appointment declined", "COMPLETED": "Appointment completed"}[new]
    return {"message": msg, "id": a.id, "status": a.status}
