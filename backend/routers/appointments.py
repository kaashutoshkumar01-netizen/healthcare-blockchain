"""Appointments API: a patient asks a doctor for a 30-minute slot; the doctor confirms, declines or completes it.
Thin layer: request models, who may call, and mapping DomainError to HTTP. The rules are in domain/appointments.py."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from access import my_patient, role_required
from database import get_db
from domain import DomainError
from domain import appointments as rules
from models import User
from routers.authentication import get_current_user

router = APIRouter()


class AppointmentIn(BaseModel):
    doctor_id: int = Field(gt=0)
    slot: str = Field(min_length=16, max_length=19)      # 2026-11-02T10:30
    reason: str = Field(min_length=3, max_length=200)


class DecisionIn(BaseModel):
    action: str = Field(pattern="^(confirm|decline|complete)$")


class RescheduleIn(BaseModel):
    slot: str = Field(min_length=16, max_length=19)


def _http(fn, *args):
    try:
        return fn(*args)
    except DomainError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)


@router.get("/appointments/slots")
def free_slots(doctor_id: int, date: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Free half-hour slots for one doctor on one day (date = YYYY-MM-DD)."""
    return _http(rules.free_slots, db, doctor_id, date)


@router.post("/appointments")
def book(body: AppointmentIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = _http(rules.book, db, my_patient(db, user), body.doctor_id, body.slot, body.reason)
    return {"message": "Appointment requested", "id": a.id, "status": a.status}


@router.get("/my/appointments")
def my_appointments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return rules.list_for_patient(db, my_patient(db, user))


@router.post("/my/appointments/{appt_id}/cancel")
def cancel(appt_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = _http(rules.cancel, db, my_patient(db, user), appt_id)
    return {"message": "Appointment cancelled", "id": a.id, "status": a.status}


@router.post("/my/appointments/{appt_id}/reschedule")
def reschedule(appt_id: int, body: RescheduleIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    a = _http(rules.reschedule, db, my_patient(db, user), appt_id, body.slot)
    return {"message": "Appointment moved", "id": a.id, "status": a.status}


@router.get("/doctor/appointments")
def doctor_appointments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """The doctor's own appointments: patient id, time, reason, status. No name or record: that still needs consent."""
    role_required(user, "doctor")
    return rules.list_for_doctor(db, user)


@router.post("/doctor/appointments/{appt_id}/decision")
def decide(appt_id: int, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    role_required(user, "doctor")
    a = _http(rules.decide, db, user, appt_id, body.action)
    return {"message": rules.MESSAGES[a.status], "id": a.id, "status": a.status}
