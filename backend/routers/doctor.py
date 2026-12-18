from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Patient, User
from routers.authentication import get_current_user
from patient_integrity_verification import verify_patient_integrity
from access import has_consent, hospital_tags, ROLE_PURPOSES
import ledger_bridge

router = APIRouter()


@router.get("/doctor/dashboard")
def dashboard(
    current_user: User = Depends(get_current_user)
):
    if current_user.role != "doctor":
        raise HTTPException(
            status_code=403,
            detail="Doctor account required"
        )

    return {
        "status": "active",
        "message": "Doctor Dashboard",
        "doctor_id": current_user.id
    }


@router.get("/doctor/patient/{patient_id}")
def get_patient_for_doctor(
    patient_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Only authenticated doctor accounts can access patient records.
    if current_user.role != "doctor":
        raise HTTPException(
            status_code=403,
            detail="Doctor account required"
        )

    # Use the authenticated account ID, never a caller-supplied ID.
    doctor_id = current_user.id

    patient = db.query(Patient).filter(
        Patient.patient_id == patient_id
    ).first()

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    # Check the latest consent and its expiry time.
    if not has_consent(db, patient_id, doctor_id, scope='demographics', purposes=ROLE_PURPOSES['doctor']):
        ledger_bridge.record_event(
            "ACCESS_DENIED",
            patient_id=patient_id,
            doctor_id=doctor_id,
            role=current_user.role,
            action="view_patient",
            reason="no valid consent",
            **hospital_tags(db, patient_id, doctor_id)
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied: valid patient consent is required"
        )

    # Preserve the original patient-record integrity verification.
    verification = verify_patient_integrity(db, patient)

    if verification["status"] != "VALID":
        ledger_bridge.record_event(
            "INTEGRITY_BLOCKED",
            patient_id=patient_id,
            doctor_id=doctor_id,
            reason=verification["status"],
            **hospital_tags(db, patient_id, doctor_id)
        )

        raise HTTPException(
            status_code=409,
            detail={
                "message": "Patient record integrity verification failed. Access blocked.",
                "integrity_status": verification["status"]
            }
        )

    # Record successful access only after consent and integrity checks pass.
    ledger_bridge.record_event(
        "ACCESS_GRANTED",
        patient_id=patient_id,
        doctor_id=doctor_id,
        role=current_user.role,
        action="view_patient",
        **hospital_tags(db, patient_id, doctor_id)
    )

    return {
        "patient_id": patient.patient_id,
        "name": patient.name,
        "age": patient.age,
        "gender": patient.gender,
        "phone": patient.phone,
        "integrity_status": verification["status"],
        "integrity_message": verification["message"]
    }
