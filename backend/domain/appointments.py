"""Appointment rules: 30-minute slots, 09:00-17:00, at most 5 open per patient, 90 days ahead.
Ledger events hold ids only, never the reason text. No FastAPI imports here, so the rules can be reused and tested alone."""
from datetime import datetime, timedelta

from domain import DomainError
from models import Appointment, Patient, User, UserEmail
import ledger_bridge
import mailer

OPEN = ("REQUESTED", "CONFIRMED")
DAY_START, DAY_END = 9, 17          # first slot 09:00, last slot 16:30
MAX_OPEN_PER_PATIENT = 5
MAX_DAYS_AHEAD = 90
# action -> (status it needs, status it leads to)
TRANSITIONS = {"confirm": ("REQUESTED", "CONFIRMED"), "decline": ("REQUESTED", "DECLINED"), "complete": ("CONFIRMED", "COMPLETED")}
MESSAGES = {"CONFIRMED": "Appointment confirmed", "DECLINED": "Appointment declined", "COMPLETED": "Appointment completed"}


def iso(d):
    return d.isoformat(timespec="minutes") if d else None


def as_dict(a, doctor_name=None):
    return {"id": a.id, "patient_id": a.patient_id, "doctor_id": a.doctor_id, "doctor": doctor_name, "slot": iso(a.slot),
            "reason": a.reason, "status": a.status, "created_at": iso(a.created_at)}


def parse_slot(text: str) -> datetime:
    try:
        s = datetime.fromisoformat(text)
    except ValueError:
        raise DomainError(422, "Invalid appointment time")
    if s.minute not in (0, 30) or s.second or not (DAY_START <= s.hour < DAY_END):
        raise DomainError(422, "Choose a half-hour slot between 09:00 and 17:00")
    now = datetime.utcnow()
    if s <= now or s > now + timedelta(days=MAX_DAYS_AHEAD):
        raise DomainError(422, "Choose a time in the next 90 days")
    return s


def taken(db, doctor_id, day_start, day_end):
    rows = db.query(Appointment.slot).filter(Appointment.doctor_id == doctor_id, Appointment.status.in_(OPEN),
                                             Appointment.slot >= day_start, Appointment.slot < day_end).all()
    return {r[0] for r in rows}


def free_slots(db, doctor_id: int, date: str):
    try:
        day = datetime.fromisoformat(date).replace(hour=0, minute=0)
    except ValueError:
        raise DomainError(422, "Invalid appointment time")
    busy = taken(db, doctor_id, day, day + timedelta(days=1))
    now = datetime.utcnow()
    out = []
    for h in range(DAY_START, DAY_END):
        for m in (0, 30):
            s = day.replace(hour=h, minute=m)
            if s > now and s not in busy and s <= now + timedelta(days=MAX_DAYS_AHEAD):
                out.append(iso(s))
    return out


def _check_free(db, patient_id, doctor_id, s, ignore_id=None):
    if s in taken(db, doctor_id, s, s + timedelta(minutes=1)):
        raise DomainError(409, "That slot is already taken")
    q = db.query(Appointment).filter(Appointment.patient_id == patient_id, Appointment.slot == s, Appointment.status.in_(OPEN))
    if ignore_id is not None:
        q = q.filter(Appointment.id != ignore_id)
    if q.first():
        raise DomainError(409, "You already have an appointment at that time")


def _own(db, patient_id, appt_id):
    a = db.query(Appointment).filter(Appointment.id == appt_id, Appointment.patient_id == patient_id).first()
    if not a:
        raise DomainError(404, "Appointment not found")
    return a


def book(db, patient, doctor_id: int, slot: str, reason: str):
    doc = db.query(User).filter(User.id == doctor_id, User.role == "doctor").first()
    if not doc:
        raise DomainError(404, "Doctor not found")
    s = parse_slot(slot)
    if db.query(Appointment).filter(Appointment.patient_id == patient.patient_id, Appointment.status.in_(OPEN)).count() >= MAX_OPEN_PER_PATIENT:
        raise DomainError(409, "You already have 5 open appointments")
    _check_free(db, patient.patient_id, doc.id, s)
    a = Appointment(patient_id=patient.patient_id, doctor_id=doc.id, slot=s, reason=reason.strip())
    db.add(a); db.commit(); db.refresh(a)
    ledger_bridge.record_event("APPOINTMENT_REQUESTED", patient_id=a.patient_id, doctor_id=doc.id, appointment_id=a.id)
    return a


def list_for_patient(db, patient):
    rows = db.query(Appointment).filter(Appointment.patient_id == patient.patient_id).order_by(Appointment.slot.desc()).all()
    names = {u.id: u.username for u in db.query(User).filter(User.id.in_({r.doctor_id for r in rows} or {0})).all()}
    return [as_dict(r, names.get(r.doctor_id)) for r in rows]


def cancel(db, patient, appt_id: int):
    a = _own(db, patient.patient_id, appt_id)
    if a.status not in OPEN:
        raise DomainError(409, "This appointment can no longer be cancelled")
    a.status = "CANCELLED"; a.updated_at = datetime.utcnow(); db.commit()
    ledger_bridge.record_event("APPOINTMENT_CANCELLED", patient_id=a.patient_id, doctor_id=a.doctor_id, appointment_id=a.id)
    return a


def reschedule(db, patient, appt_id: int, slot: str):
    """Move an open appointment to another free slot with the same doctor; it goes back to REQUESTED for the doctor to confirm."""
    a = _own(db, patient.patient_id, appt_id)
    if a.status not in OPEN:
        raise DomainError(409, "This appointment can no longer be changed")
    s = parse_slot(slot)
    if s in taken(db, a.doctor_id, s, s + timedelta(minutes=1)):
        raise DomainError(409, "That slot is already taken")
    if db.query(Appointment).filter(Appointment.patient_id == patient.patient_id, Appointment.slot == s, Appointment.status.in_(OPEN), Appointment.id != a.id).first():
        raise DomainError(409, "You already have an appointment at that time")
    a.slot = s; a.status = "REQUESTED"; a.updated_at = datetime.utcnow(); db.commit()
    ledger_bridge.record_event("APPOINTMENT_RESCHEDULED", patient_id=a.patient_id, doctor_id=a.doctor_id, appointment_id=a.id)
    return a


def list_for_doctor(db, doctor):
    return [as_dict(r) for r in db.query(Appointment).filter(Appointment.doctor_id == doctor.id).order_by(Appointment.slot).all()]


def _notify(db, patient_user_id, appt, text):
    """Email the patient a short notice, if they gave an address. Date, time and status only."""
    row = db.query(UserEmail).filter(UserEmail.user_id == patient_user_id).first()
    if row and row.email:
        mailer.send_notice(row.email, "Appointment update", f"Your appointment on {iso(appt.slot).replace('T', ' at ')} is now: {text}.\nOpen the app for details.")


def decide(db, doctor, appt_id: int, action: str):
    a = db.query(Appointment).filter(Appointment.id == appt_id, Appointment.doctor_id == doctor.id).first()
    if not a:
        raise DomainError(404, "Appointment not found")
    need, new = TRANSITIONS[action]
    if a.status != need:
        raise DomainError(409, "This appointment cannot be changed that way")
    a.status = new; a.updated_at = datetime.utcnow(); db.commit()
    pat = db.query(Patient).filter(Patient.patient_id == a.patient_id).first()
    if pat and pat.user_id:
        _notify(db, pat.user_id, a, new.lower())
    ledger_bridge.record_event("APPOINTMENT_" + new, patient_id=a.patient_id, doctor_id=doctor.id, appointment_id=a.id)
    return a
