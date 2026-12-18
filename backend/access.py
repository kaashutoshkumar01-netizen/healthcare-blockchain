"""Shared consent and scope checks used by staff workflows."""
from datetime import datetime

from fastapi import HTTPException

from models import Consent, ConsentExpiry, ConsentScope, Patient, UserHospital
import ledger_bridge


SCOPES = {
    "demographics",
    "labs",
    "prescriptions",
    "claims",
    "documents",
}

PURPOSES = {
    "treatment",
    "second_opinion",
    "billing",
    "lab_testing",
    "other",
}

ROLE_PURPOSES = {
    "doctor": {"treatment", "second_opinion", "other"},
    "lab": {"lab_testing", "other"},
    "pharmacy": {"treatment", "other"},
    "insurance": {"billing", "other"},
}


def consent_record(db, patient_id: int, user_id: int):
    return (
        db.query(Consent)
        .filter(
            Consent.patient_id == patient_id,
            Consent.doctor_id == user_id,
        )
        .order_by(Consent.created_at.desc(), Consent.id.desc())
        .first()
    )


def has_consent(
    db,
    patient_id: int,
    user_id: int,
    scope: str | None = None,
    purposes=None,
) -> bool:
    last = consent_record(db, patient_id, user_id)

    if not (last and last.status == "GRANTED"):
        return False

    expiry = (
        db.query(ConsentExpiry)
        .filter(ConsentExpiry.consent_id == last.id)
        .first()
    )
    if expiry and expiry.expires_at <= datetime.utcnow():
        return False

    saved = (
        db.query(ConsentScope)
        .filter(ConsentScope.consent_id == last.id)
        .first()
    )

    # Backward compatibility: older grants without a scope row cover all data.
    if saved:
        granted_scopes = {
            value.strip()
            for value in (saved.scopes or "").split(",")
            if value.strip()
        }
        if scope and scope not in granted_scopes:
            return False

        # A missing purpose means the patient explicitly left it unstated.
        if saved.purpose and purposes:
            if saved.purpose not in purposes:
                return False

    return True


def hospital_tags(db, patient_id: int, staff_id: int) -> dict:
    """Organisation names only; no patient medical details."""
    patient = (
        db.query(Patient)
        .filter(Patient.patient_id == patient_id)
        .first()
    )
    ids = [staff_id] + (
        [patient.user_id] if patient and patient.user_id else []
    )
    hospitals = {
        row.user_id: row.hospital
        for row in db.query(UserHospital).filter(
            UserHospital.user_id.in_(ids)
        ).all()
    }

    staff_hospital = hospitals.get(staff_id)
    patient_hospital = (
        hospitals.get(patient.user_id)
        if patient and patient.user_id else None
    )

    result = {}
    if staff_hospital:
        result["hospital"] = staff_hospital
    if patient_hospital:
        result["patient_hospital"] = patient_hospital
    if (
        staff_hospital
        and patient_hospital
        and staff_hospital.strip().lower()
        != patient_hospital.strip().lower()
    ):
        result["cross_hospital"] = True
    return result


def require_consent(
    db,
    patient_id: int,
    user,
    action: str,
    scope: str | None = None,
):
    """Require current consent for a specific data category."""
    patient = (
        db.query(Patient)
        .filter(Patient.patient_id == patient_id)
        .first()
    )
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    allowed_purposes = ROLE_PURPOSES.get(user.role, set())

    if not has_consent(
        db,
        patient_id,
        user.id,
        scope=scope,
        purposes=allowed_purposes,
    ):
        ledger_bridge.record_event(
            "ACCESS_DENIED",
            patient_id=patient_id,
            doctor_id=user.id,
            role=user.role,
            action=action,
            reason="no valid consent, scope or compatible purpose",
            **hospital_tags(db, patient_id, user.id),
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied: valid consent for this data category and purpose is required",
        )

    ledger_bridge.record_event(
        "ACCESS_GRANTED",
        patient_id=patient_id,
        doctor_id=user.id,
        role=user.role,
        action=action,
        **hospital_tags(db, patient_id, user.id),
    )


def role_required(user, role: str):
    if user.role != role:
        raise HTTPException(
            status_code=403,
            detail=f"{role.capitalize()} account required",
        )


def my_patient(db, user):
    if user.role != "patient":
        raise HTTPException(
            status_code=403,
            detail="Only patient accounts can use this endpoint",
        )
    patient = (
        db.query(Patient)
        .filter(Patient.user_id == user.id)
        .first()
    )
    if not patient:
        raise HTTPException(
            status_code=404,
            detail="No patient record is linked to this account",
        )
    return patient
